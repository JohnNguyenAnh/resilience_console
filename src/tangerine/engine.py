"""The resilience engine: know the customer, take a shock, make a plan.

Pure Python, no UI, no database. It gets data only through a ProfileRepository
(tangerine.repository) that the caller builds and passes in, so the same engine runs on the DuckDB
warehouse, on Postgres or on an in-memory fake in tests. An API, a notebook or an AI agent can all call `run()`.

    from tangerine import config
    from tangerine.engine import run, Shock, PRESETS
    from tangerine.repositories.duckdb_repo import DuckDBRepository
    repo = DuckDBRepository(config.WAREHOUSE_PATH)
    result = run(20111, "job_loss_ei55", repo)                 # a preset twist card
    result = run(20111, Shock(income_factor=0.55, bills_increase_pct=0.15), repo)

Judge numbers (exact official definitions; see sql/20_marts/05_mart_customer_profile.sql):
    I typical_income · F typical_fixed_costs · S typical_spending · H typical_household_bills
    B buffer · P running_loan_payment
Our numbers sit beside them, clearly labelled, and never replace them.
"""
from __future__ import annotations

import math
import statistics
from dataclasses import asdict, dataclass, field
from typing import Any

import pandas as pd

from tangerine import config

# UnknownAccount is re-exported so `from tangerine.engine import UnknownAccount` keeps working.
from tangerine.repository import ProfileRepository, UnknownAccount, account_key
from tangerine.repository import python_value as _python_value

__all__ = ["PRESETS", "ProfileRepository", "Shock", "UnknownAccount", "as_shock", "context_notes", "judge_runway",
           "make_plan", "months_until_zero", "run", "runway_formula", "simulate", "stress_runway", "summary_text"]


# ── Shocks ───────────────────────────────────────────────────────────────────
@dataclass(frozen=True)
class Shock:
    """A twist card translated into numbers. The default Shock() is 'no shock'."""

    income_factor: float = 1.0
    """Share of typical income still coming in. 0.55 = job loss with EI at 55%."""
    duration_months: int | None = None
    """Months the income_factor lasts (e.g. 6 months of EI). None = forever, as in the judge formula.
    Only the month-by-month simulation uses this; the judge runway always assumes 'forever'."""
    income_after_months: float = 0.0
    """Share of typical income after duration_months ends (0 = no income once EI runs out)."""
    bills_increase_pct: float = 0.0
    """Household bills increase. 0.15 = +15%, applied to H: spending = S + 0.15 x H."""
    bills_increase_amount: float = 0.0
    """Household bills increase in dollars per month, added to spending (useful when H is 0 or a quote is known).
    Not part of the judges' examples; it stacks with bills_increase_pct."""
    one_off_cost: float = 0.0
    """A one-off cost in dollars (e.g. a $4,000 repair), taken out of the buffer up front."""
    one_off_months_of_spending: float = 0.0
    """A one-off cost sized in months of typical spending (1 = the furnace twist: cost = S)."""

    def describe(self) -> str:
        parts = []
        if self.income_factor != 1.0:
            dur = "" if self.duration_months is None else (
                f" for {self.duration_months} months, then {self.income_after_months:.0%}")
            parts.append(f"income at {self.income_factor:.0%} of typical{dur}")
        if self.bills_increase_pct:
            parts.append(f"household bills {self.bills_increase_pct:+.0%}")
        if self.bills_increase_amount:
            parts.append(f"bills +${self.bills_increase_amount:,.0f}/month")
        if self.one_off_months_of_spending:
            parts.append(f"one-off cost of {self.one_off_months_of_spending:g} month(s) of spending")
        if self.one_off_cost:
            parts.append(f"one-off cost of ${self.one_off_cost:,.0f}")
        return ", ".join(parts) or "no shock"


PRESETS: dict[str, Shock] = {
    "no_shock": Shock(),
    "job_loss_ei55": Shock(income_factor=0.55),
    "ei55_6_months": Shock(income_factor=0.55, duration_months=6),
    "bills_up_15": Shock(bills_increase_pct=0.15),
    "furnace_1_month": Shock(one_off_months_of_spending=1),
    "job_loss_plus_bills": Shock(income_factor=0.55, bills_increase_pct=0.15),
}
"""The judges' example twist cards."""


def as_shock(shock: Shock | str | None) -> Shock:
    if shock is None:
        return Shock()
    if isinstance(shock, Shock):
        return shock
    try:
        return PRESETS[shock]
    except KeyError:
        raise ValueError(f"Unknown preset {shock!r}. Choose one of: {', '.join(PRESETS)}") from None


# ── Runway (judge formula) ───────────────────────────────────────────────────
@dataclass
class RunwayResult:
    months: float | None
    """Months of runway, 1 decimal. None = no shortfall (120+)."""
    label: str
    income_after: float
    spending_after: float
    one_off_cost: float
    buffer_left: float
    gap: float
    """spending_after - income_after. Positive = losing this much each month."""
    method: str = "judge formula"


def runway_formula(buffer: float, income_after: float, spending_after: float, one_off: float = 0.0) -> float | None:
    """The judges' runway formula. Returns months (1 decimal), or None for 'no shortfall (120+)'."""
    buffer_left = buffer - one_off
    gap = spending_after - income_after
    if buffer_left <= 0:
        return 0.0
    if gap <= 0:
        return None
    return round(min(buffer_left / gap, config.RUNWAY_CAP_MONTHS), 1)


def runway_label(months: float | None, buffer_left: float) -> str:
    if buffer_left <= 0:
        return "0 months - buffer already gone"
    if months is None:
        return config.NO_SHORTFALL_LABEL
    if months >= config.RUNWAY_CAP_MONTHS:
        return "120 months (capped)"
    return f"{months:.1f} months"


def shocked_numbers(profile: dict, shock: Shock, income_base: float | None = None) -> tuple[float, float, float]:
    """(income_after, spending_after, one_off_cost) for a shock."""
    income = profile["typical_income"] if income_base is None else income_base
    income_after = income * shock.income_factor
    spending_after = (profile["typical_spending"] + shock.bills_increase_pct * profile["typical_household_bills"]
                      + shock.bills_increase_amount)
    one_off = shock.one_off_cost + shock.one_off_months_of_spending * profile["typical_spending"]
    return income_after, spending_after, one_off


def _runway_result(profile: dict, shock: Shock, income_base: float | None, method: str) -> RunwayResult:
    income_after, spending_after, one_off = shocked_numbers(profile, shock, income_base)
    buffer_left = profile["buffer"] - one_off
    months = runway_formula(profile["buffer"], income_after, spending_after, one_off)
    return RunwayResult(
        months=months,
        label=runway_label(months, buffer_left),
        income_after=income_after,
        spending_after=spending_after,
        one_off_cost=one_off,
        buffer_left=buffer_left,
        gap=spending_after - income_after,
        method=method,
    )


def judge_runway(profile: dict, shock: Shock | str | None = None) -> RunwayResult:
    """Runway exactly as the judges calculate it."""
    return _runway_result(profile, as_shock(shock), None, "judge formula")


def stress_runway(profile: dict, shock: Shock | str | None = None) -> RunwayResult:
    """OUR 'check-engine light': the same formula, but income = a lean month
    (the account's own 25th-percentile month) instead of a median month."""
    return _runway_result(profile, as_shock(shock), profile["lean_month_income_p25"],
                          "stress-adjusted (lean-month income)")


# ── Month-by-month simulation ────────────────────────────────────────────────
def simulate(profile: dict, shock: Shock | str | None = None, horizon: int = 24,
             discretionary_cut: float | None = None) -> pd.DataFrame:
    """Balance path for the baseline (no shock) and the shocked case.

    Month 0 is today's buffer (minus any one-off cost in the shocked case). Each later month adds
    income and subtracts spending. Handles time-limited shocks (e.g. EI for 6 months, then nothing).
    With `discretionary_cut`, adds a third scenario "with_plan": the shocked case with discretionary
    spending cut by that share (the backup plan), so the plan's effect can be drawn month by month.
    Columns: scenario, month, income, spending, balance.
    """
    shock = as_shock(shock)
    I, S, H, B = (profile[k] for k in ("typical_income", "typical_spending", "typical_household_bills", "buffer"))  # noqa: E741 (I = income, the brief's letter)
    scenarios = ["baseline", "shocked"] + (["with_plan"] if discretionary_cut is not None else [])
    rows = []
    for scenario in scenarios:
        is_shocked = scenario != "baseline"
        _, spending, one_off = shocked_numbers(profile, shock) if is_shocked else (I, S, 0.0)
        if scenario == "with_plan":
            spending -= discretionary_cut * profile["typical_discretionary_spending"]
        balance = B - one_off
        rows.append((scenario, 0, 0.0, 0.0, balance))
        for month in range(1, horizon + 1):
            if not is_shocked:
                factor = 1.0
            elif shock.duration_months is None or month <= shock.duration_months:
                factor = shock.income_factor
            else:
                factor = shock.income_after_months
            income = I * factor
            balance += income - spending
            rows.append((scenario, month, income, spending, balance))
    return pd.DataFrame(rows, columns=["scenario", "month", "income", "spending", "balance"])


def months_until_zero(path: pd.DataFrame, scenario: str = "shocked") -> int | None:
    """First month the balance is below zero, or None if it never is within the horizon."""
    p = path[(path["scenario"] == scenario) & (path["balance"] < 0)]
    return None if p.empty else int(p["month"].iloc[0])


# ── Plans ────────────────────────────────────────────────────────────────────
@dataclass
class Plan:
    target_buffer_months: int
    target_buffer: float
    goal_status: str
    """'goal_met' | 'saving' | 'needs_cuts' | 'not_realistic' (12-month cut above the cap; timeline at the
    backup cut) | 'not_reachable' (even the backup cut saves nothing)"""
    goal_summary: str
    monthly_saving: float | None = None
    months_to_goal: int | None = None
    goal_discretionary_cut_pct: float | None = None
    backup_discretionary_cut_pct: float = 0.0
    backup_spending: float = 0.0
    backup_runway_months: float | None = None
    backup_runway_label: str = ""
    backup_cut_needed_for_goal_runway_pct: float | None = None
    backup_summary: str = ""
    backup_steps: list[str] = field(default_factory=list)
    milestones: list[dict[str, Any]] = field(default_factory=list)
    """One per config.GOAL_MILESTONES_MONTHS: months, target_buffer, reached, months_to_reach, monthly_saving."""


def _round_to_10(x: float) -> float:
    return float(round(x / 10.0) * 10)


def _goal(profile: dict, target_months: int) -> dict[str, Any]:
    """The saving rule for one emergency-fund target (in months of typical spending)."""
    th = config.threshold
    I, S, B, D = (profile[k] for k in ("typical_income", "typical_spending", "buffer",  # noqa: E741
                                       "typical_discretionary_spending"))
    target = max(S, 0.0) * target_months
    still_needed = max(target - B, 0.0)
    surplus = I - S
    goal = {"months": target_months, "target_buffer": target, "still_needed": still_needed,
            "status": "goal_met", "monthly_saving": 0.0, "months_to_reach": 0, "cut_pct": None}
    if still_needed == 0:  # incl. S <= 0 with B >= 0: a $0 target that the buffer covers
        return goal
    if surplus > 0:
        saving = _round_to_10(min(surplus, th("savings_share_of_surplus") * surplus
                                  + th("savings_share_of_discretionary") * D))
        if saving <= 0:
            saving = round(surplus, 2)
        if saving > 0:  # a surplus under half a cent is no surplus: fall through to the cuts rule
            return {**goal, "status": "saving", "monthly_saving": saving,
                    "months_to_reach": math.ceil(still_needed / saving)}
    deadline = th("goal_plan_deadline_months")
    needed_per_month = still_needed / deadline + (S - I)  # stop the bleed + build the fund
    pct = needed_per_month / D if D > 0 else math.inf
    if pct <= th("goal_max_discretionary_cut"):
        return {**goal, "status": "needs_cuts", "monthly_saving": still_needed / deadline,
                "months_to_reach": math.ceil(deadline), "cut_pct": pct, "needed_per_month": needed_per_month,
                "cut_amount": needed_per_month}
    # Too deep a cut for 12 months: how long at the backup plan's cut instead?
    backup_cut = th("backup_plan_discretionary_cut")
    saved = backup_cut * D - (S - I)  # what the cut leaves for the fund after covering the gap
    slow = {**goal, "needed_cut_pct": pct, "backup_cut_pct": backup_cut, "backup_cut_amount": backup_cut * D}
    if saved > 0:
        return {**slow, "status": "not_realistic", "monthly_saving": saved, "cut_pct": backup_cut,
                "cut_amount": backup_cut * D,
                "months_to_reach": math.ceil(still_needed / saved)}
    return {**slow, "status": "not_reachable", "monthly_saving": None, "months_to_reach": None}


def _progress(buffer: float, target: float) -> float:
    """Share of a milestone already saved, 0..1 (3 dp). A $0 target is full unless the account is overdrawn."""
    if target <= 0:
        return 1.0 if buffer >= 0 else 0.0
    return round(min(max(buffer, 0.0) / target, 1.0), 3)


def make_plan(profile: dict, shock: Shock | str | None = None, discretionary_cut: float | None = None,
              target_months: int = config.GOAL_DEFAULT_MONTHS) -> Plan:
    """Goal plan (build an emergency fund in normal times) + backup plan (if the shock hits).

    target_months picks the goal from config.GOAL_MILESTONES_MONTHS; every milestone is reported too.
    """
    if target_months not in config.GOAL_MILESTONES_MONTHS:
        raise ValueError(f"target_months must be one of {config.GOAL_MILESTONES_MONTHS}, got {target_months!r}")
    shock = as_shock(shock)
    th = config.threshold
    I, S, B, D, F = (profile[k] for k in ("typical_income", "typical_spending", "buffer",  # noqa: E741 (I = income, the brief's letter)
                                          "typical_discretionary_spending", "typical_fixed_costs"))
    cut = th("backup_plan_discretionary_cut") if discretionary_cut is None else discretionary_cut
    goal_runway = th("backup_plan_runway_goal_months")

    # ── Goal plan ──
    goal = _goal(profile, target_months)
    target, still_needed = goal["target_buffer"], goal["still_needed"]
    plan = Plan(target_buffer_months=target_months, target_buffer=target, goal_status=goal["status"],
                goal_summary="")
    plan.milestones = [
        {"months": m["months"], "target_buffer": m["target_buffer"], "reached": m["status"] == "goal_met",
         "months_to_reach": m["months_to_reach"], "monthly_saving": m["monthly_saving"],
         # how: 'goal_met' | 'saving' (from the surplus) | 'needs_cuts' | 'not_realistic' (at the backup cut)
         # | 'not_reachable'; cut_pct / cut_amount = the discretionary cut that saving depends on, if any
         "status": m["status"], "cut_pct": m["cut_pct"], "cut_amount": m.get("cut_amount"),
         "progress_pct": _progress(B, m["target_buffer"])}
        for m in (_goal(profile, n) for n in config.GOAL_MILESTONES_MONTHS)
    ]
    # The plan-level numbers are the chosen milestone's, so the two never disagree.
    plan.monthly_saving, plan.months_to_goal = goal["monthly_saving"], goal["months_to_reach"]
    deadline = th("goal_plan_deadline_months")
    if S <= 0 and goal["status"] == "goal_met":
        plan.goal_summary = "No regular spending recorded, so there is nothing to cover. Keep the buffer as is."
    elif S <= 0:
        plan.goal_summary = (f"No regular spending recorded, but the balance is ${-B:,.0f} below zero: bring it "
                             "back to zero first."
                             + (f" Saving ${goal['monthly_saving']:,.0f}/month does that in about "
                                f"{goal['months_to_reach']} months." if goal["status"] == "saving" else ""))
    elif goal["status"] == "goal_met":
        plan.goal_summary = (f"Goal already met: the ${B:,.0f} buffer covers {B / S:.1f} months of spending "
                             f"(target {target_months} months). Keep it there.")
    elif goal["status"] == "saving":
        plan.goal_summary = (f"Save ${plan.monthly_saving:,.0f}/month toward a {target_months}-month emergency "
                             f"fund (${target:,.0f}). ${still_needed:,.0f} to go: about "
                             f"{plan.months_to_goal} months.")
    elif goal["status"] == "needs_cuts":
        plan.goal_discretionary_cut_pct = goal["cut_pct"]
        plan.goal_summary = (f"Spending is above income in a typical month, so saving needs a cut: trim "
                             f"discretionary spending by {goal['cut_pct']:.0%} (${goal['needed_per_month']:,.0f}"
                             f"/month) to reach a {target_months}-month fund (${target:,.0f}) in {deadline:g} months.")
    else:  # not_realistic or not_reachable: the 12-month cut would be above the cap
        needed = goal["needed_cut_pct"]
        head = f"Not realistic in {deadline:g} months: a {target_months}-month fund (${target:,.0f}) would need "
        if goal["status"] == "not_realistic":
            plan.goal_discretionary_cut_pct = goal["cut_pct"]
            plan.goal_summary = head + (f"a {needed:.0%} cut of discretionary spending. "
                                        f"At a {goal['backup_cut_pct']:.0%} cut (${goal['backup_cut_amount']:,.0f}"
                                        f"/month), a {target_months}-month fund takes about "
                                        f"{plan.months_to_goal} months.")
        else:
            why = (f"a {needed:.0%} cut of discretionary spending, and even a {goal['backup_cut_pct']:.0%} cut "
                   "saves nothing" if math.isfinite(needed) else "cuts, but there is no discretionary spending to cut")
            plan.goal_summary = head + (f"{why}, so it is not reachable by cuts alone. First step: close the "
                                        f"${S - I:,.0f}/month gap (income or fixed costs).")

    # ── Backup plan: shock hits, fixed costs stay, discretionary spending is cut ──
    income_after, spending_after, one_off = shocked_numbers(profile, shock)
    buffer_left = B - one_off
    backup_spending = spending_after - cut * D
    backup_months = runway_formula(B, income_after, backup_spending, one_off)
    plan.backup_discretionary_cut_pct = cut
    plan.backup_spending = backup_spending
    plan.backup_runway_months = backup_months
    plan.backup_runway_label = runway_label(backup_months, buffer_left)

    if buffer_left <= 0:
        plan.backup_cut_needed_for_goal_runway_pct = None
        reach = "not reachable by cuts alone - the buffer is already gone"
    else:
        shortfall = spending_after - income_after - buffer_left / goal_runway
        if shortfall <= 0:
            plan.backup_cut_needed_for_goal_runway_pct = 0.0
            reach = f"already at least {goal_runway:g} months without cuts"
        elif D > 0 and shortfall / D <= 1:
            plan.backup_cut_needed_for_goal_runway_pct = shortfall / D
            reach = f"needs a {shortfall / D:.0%} cut of discretionary spending"
        else:
            plan.backup_cut_needed_for_goal_runway_pct = None
            reach = "not reachable by cuts alone"

    judge = runway_formula(B, income_after, spending_after, one_off)
    plan.backup_summary = (
        f"If the shock hits ({shock.describe()}): keep bills, insurance and loan payments "
        f"(~${F + shock.bills_increase_pct * profile['typical_household_bills'] + shock.bills_increase_amount:,.0f}"
        f"/month), cut discretionary "
        f"spending by {cut:.0%} (${cut * D:,.0f}/month). Runway goes from "
        f"{runway_label(judge, buffer_left)} to {plan.backup_runway_label}. "
        f"Reaching {goal_runway:g} months of runway: {reach}."
    )
    plan.backup_steps = [
        f"Cut discretionary spending (cash, card, other transfers) by {cut:.0%}: ${cut * D:,.0f}/month.",
        "Keep household bills, insurance and loan payments current - missed fixed payments cost the most.",
    ]
    if shock.income_factor < 1 and not profile["is_pensioner"]:
        plan.backup_steps.append("Apply for EI in the first week: it pays about 55% of usual earnings, up to a weekly maximum.")
    if profile["running_loan_payment"] > 0:
        plan.backup_steps.append(f"Call the bank early about the ${profile['running_loan_payment']:,.0f}/month loan "
                                 "payment (deferral or a longer term) before any payment is missed.")
    return plan


# ── Context notes ────────────────────────────────────────────────────────────
def context_notes(profile: dict, shock: Shock | str | None = None,
                  as_of_month: str = config.LAST_DATA_MONTH) -> list[str]:
    """Plain-English warnings a banker should say out loud."""
    shock = as_shock(shock)
    p = profile
    notes = []
    if p["has_negative_buffer"]:
        notes.append(f"Buffer is ${p['buffer']:,.0f} (at or below zero): runway is 0 under any shock. "
                     "Step 1 is getting out of overdraft.")
    if p["is_pensioner"]:
        msg = f"Pensioner: {p['pension_income_share']:.0%} of income is pension"
        if p["owner_age_years"] is not None:
            msg += f" (owner age {p['owner_age_years']})"
        msg += "."
        if shock.income_factor < 1:
            msg += " A job-loss / EI shock may not apply - try a bills or repair shock instead."
        notes.append(msg)
    if p["is_volatile_income"]:
        notes.append(f"Volatile income (variation {p['income_volatility_cv']:.2f}): a lean month brings only "
                     f"${p['lean_month_income_p25']:,.0f} vs a typical ${p['typical_income']:,.0f}. "
                     "The stress runway shows that case.")
    if p["has_zero_income"]:
        notes.append("Typical (median) income is $0 - most months have no money in. The account may be dormant.")
    if p["has_overdraft_history"]:
        notes.append(f"Has gone below zero before ({p['total_days_overdrawn']} days in total). Red flag: all 27 "
                     "loan customers who were overdrawn before getting their loan went on to default.")
    if p["is_balance_sliding"] and p["balance_vs_12m_peak"] is not None and p["buffer"] > 0:
        notes.append(f"Balance is sliding: last month's average is {p['balance_vs_12m_peak']:.0%} of its 12-month "
                     "peak. Defaulters fell to ~43% two months before their first overdraft.")
    if p["has_loan_in_debt"]:
        notes.append("Loan status D: the loan is running and the client is already in debt.")
    if p["running_loan_payment"] > 0 and p["loan_end_date"]:
        notes.append(f"Loan payment of ${p['running_loan_payment']:,.0f}/month ends on {p['loan_end_date']}; "
                     "after that this money is freed up.")
    if p["has_short_history"]:
        notes.append(f"Only {p['months_of_history']} months of history: the typical numbers are less reliable.")
    if p["is_stale_account"]:
        notes.append(f"Data ends in {p['last_month']}, before the rest of the data ({as_of_month}): the buffer "
                     "may be out of date.")
    return notes


# ── Look back and plan figures (numbers behind the app's resilience plan) ────
SPENDING_CATEGORY_COLUMNS = ["cash_withdrawals_genuine", "card_withdrawals", "transfers_out_other"]
"""The discretionary spending categories of a month row, compared to find the biggest lever."""


def _mean(values: list[float]) -> float:
    """Exact mean (statistics.mean sums with fractions), so cents never flip on float error."""
    return statistics.mean(values)


def look_back(profile: dict, months: list[dict]) -> dict[str, Any]:
    """Summary numbers for the account's recent months (oldest first), for the app's look-back step.

    Every number the look-back wording needs, so the app layer only formats and words them.
    Returns {"months": 0} when there is no history.
    """
    n = len(months)
    if not n:
        return {"months": 0}
    avg_in = _mean([m["money_in"] for m in months])
    avg_out = _mean([m["money_out"] for m in months])
    avg_fixed = _mean([m["fixed_costs"] for m in months])
    avg_disc = _mean([m["discretionary_spending"] for m in months])
    bal_start, bal_end = months[0]["avg_daily_balance"], months[-1]["avg_daily_balance"]
    category_avg = {col: _mean([m[col] for m in months]) for col in SPENDING_CATEGORY_COLUMNS}
    top_col, top_avg = max(category_avg.items(), key=lambda kv: kv[1])
    lowest = min(months, key=lambda m: m["money_in"])
    D = profile["typical_discretionary_spending"]
    th = config.threshold
    shrank = bal_start > 0 and bal_end < th("look_back_balance_shrink_ratio") * bal_start
    grew = bal_start > 0 and not shrank and bal_end > th("look_back_balance_grow_ratio") * bal_start
    return {
        "months": n,
        "first_month": months[0]["month"],
        "last_month": months[-1]["month"],
        "avg_money_in": avg_in,
        "avg_money_out": avg_out,
        "total_net": sum(m["net_cash_flow"] for m in months),
        "deficit_months": sum(m["net_cash_flow"] < 0 for m in months),
        "lean_months": sum(bool(m["is_lean_month"]) for m in months),
        "overdraft_days": sum(m["days_below_zero"] for m in months),
        "avg_fixed_costs": avg_fixed,
        "avg_discretionary": avg_disc,
        "balance_start": bal_start,
        "balance_end": bal_end,
        "balance_trend": "shrank" if shrank else "grew" if grew else "steady",
        "balance_shrank_pct": 1 - bal_end / bal_start if shrank else None,
        "balance_grew_pct": bal_end / bal_start - 1 if grew else None,
        "fixed_share_of_income": avg_fixed / avg_in if avg_in > 0 else None,
        "top_category": top_col,
        "top_category_avg": top_avg,
        "top_category_share_of_spending": top_avg / avg_out if avg_out > 0 else None,
        "lowest_income_month": lowest["month"],
        "lowest_income": lowest["money_in"],
        "discretionary_above_typical_pct": (
            avg_disc / D - 1 if D > 0 and avg_disc > th("look_back_discretionary_high_ratio") * D else None),
    }


def plan_figures(profile: dict, shock: Shock | str | None, months: list[dict], horizon: int = 12) -> dict[str, Any]:
    """The shock-dependent numbers behind the app's 12-month plan and its input hints.

    months: the same recent rows as look_back(); horizon: the simulation length the app shows
    (balance_kept_by_plan is measured at its last month).
    """
    shock = as_shock(shock)
    judge = judge_runway(profile, shock)
    plan = make_plan(profile, shock)
    D, H = profile["typical_discretionary_spending"], profile["typical_household_bills"]
    typ, lean = max(0.0, profile["typical_income"]), max(0.0, profile["lean_month_income_p25"] or 0.0)
    avg_fixed = _mean([m["fixed_costs"] for m in months]) if months else None
    path = simulate(profile, shock, horizon, discretionary_cut=plan.backup_discretionary_cut_pct)
    last = path[path.month == horizon].set_index("scenario")["balance"]
    kept = float(last["with_plan"] - last["shocked"])  # month-`horizon` balance the backup plan keeps
    return {
        "income_after": judge.income_after,
        "fixed_share_of_income_after": (
            avg_fixed / judge.income_after if avg_fixed is not None and judge.income_after > 0 else None),
        "backup_cut_amount": plan.backup_discretionary_cut_pct * D,
        "backup_monthly_gap": plan.backup_spending - judge.income_after,
        "typical_gap": profile["typical_spending"] - profile["typical_income"],
        # Hints for the app's input boxes and charts
        "bills_increase_amount": shock.bills_increase_pct * H + shock.bills_increase_amount,
        "bills_judges_card_amount": PRESETS["bills_up_15"].bills_increase_pct * H,
        "lean_vs_typical_pct": 1 - lean / typ if typ > 0 and lean < typ else None,
        "balance_kept_by_plan": kept,
        "balance_kept_per_month": kept / horizon,
    }


# ── One call for everything ──────────────────────────────────────────────────
_RATIO_FIELDS = {"income_volatility_cv", "lean_month_share", "pension_income_share", "cash_income_share",
                 "balance_vs_12m_peak", "buffer_months_of_spending",
                 "backup_discretionary_cut_pct", "backup_cut_needed_for_goal_runway_pct",
                 "goal_discretionary_cut_pct", "cut_pct", "progress_pct"}
_RUNWAY_FIELDS = {"months", "backup_runway_months"}


def _clean(obj: Any, key: str = "") -> Any:
    """Make output JSON-safe: round money to 2 dp, ratios to 3 dp, runway to 1 dp; never NaN / inf."""
    if isinstance(obj, dict):
        return {k: _clean(v, k) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v, key) for v in obj]
    obj = _python_value(obj)
    if isinstance(obj, bool) or obj is None:
        return obj
    if isinstance(obj, float):
        if not math.isfinite(obj):
            return None
        if key in _RUNWAY_FIELDS:
            return round(obj, 1)
        return round(obj, 3 if key in _RATIO_FIELDS else 2)
    return obj


def run(account_id: int | str, shock: Shock | str | None, repo: ProfileRepository, horizon: int = 24,
        discretionary_cut: float | None = None, target_months: int = config.GOAL_DEFAULT_MONTHS) -> dict[str, Any]:
    """Everything for one account and one twist, as a JSON-serialisable dict. Raises UnknownAccount."""
    account_id = account_key(account_id)
    profile = repo.get_profile(account_id)
    shock = as_shock(shock)
    plan = make_plan(profile, shock, discretionary_cut, target_months)
    path = simulate(profile, shock, horizon, discretionary_cut=plan.backup_discretionary_cut_pct)
    return _clean({
        "account_id": int(account_id),
        "shock": {**asdict(shock), "description": shock.describe()},
        "profile": profile,
        "judge_runway_no_shock": asdict(judge_runway(profile, Shock())),
        "judge_runway": asdict(judge_runway(profile, shock)),
        "stress_runway": asdict(stress_runway(profile, shock)),
        "simulation": {
            "horizon_months": horizon,
            "months_until_zero_baseline": months_until_zero(path, "baseline"),
            "months_until_zero_shocked": months_until_zero(path, "shocked"),
            "months_until_zero_with_plan": months_until_zero(path, "with_plan"),
            "rows": path.to_dict("records"),
        },
        "plan": asdict(plan),
        "notes": context_notes(profile, shock, repo.as_of_month),
    })


def summary_text(result: dict[str, Any]) -> str:
    """A short text card for the terminal / demo, built from run()'s output."""
    p, j, s, plan = result["profile"], result["judge_runway"], result["stress_runway"], result["plan"]
    lines = [
        f"Account {result['account_id']} - shock: {result['shock']['description']}",
        f"  Typical income (I)      ${p['typical_income']:>12,.2f}/month",
        f"  Fixed costs (F)         ${p['typical_fixed_costs']:>12,.2f}/month",
        f"  Typical spending (S)    ${p['typical_spending']:>12,.2f}/month",
        f"  Household bills (H)     ${p['typical_household_bills']:>12,.2f}/month",
        f"  Buffer (B)              ${p['buffer']:>12,.2f}",
        f"  Running loan pmt (P)    ${p['running_loan_payment']:>12,.2f}/month",
        f"  Runway, no shock        {result['judge_runway_no_shock']['label']}",
        f"  Runway, judge formula   {j['label']}",
        f"  Runway, stress-adjusted {s['label']}   (lean month: ${p['lean_month_income_p25']:,.0f} in, "
        f"${s['income_after']:,.0f} after the shock)",
        f"  Goal plan:   {plan['goal_summary']}",
        f"  Backup plan: {plan['backup_summary']}",
    ]
    lines += [f"  ! {n}" for n in result["notes"]]
    return "\n".join(lines)

