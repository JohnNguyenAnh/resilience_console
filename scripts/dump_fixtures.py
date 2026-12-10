"""Generate tests/fixtures/profiles.json: three SYNTHETIC accounts for database-free engine tests.

    python scripts/dump_fixtures.py

The repo is public, so no real dataset rows are stored (docs/TARGET.md §8). Nothing here reads the
warehouse or the CSVs: each persona is a handful of hand-picked settings plus a seeded random
generator, producing 12 monthly rows with the same columns as marts.fact_account_month. The profile
is then summarised from those rows with the brief's definitions (I = median money in, S = median
money out, H = median household bills, B = mean of the last 6 average daily balances), so the
profile and its months agree with each other.

    900001  comfortable saver   steady salary, no loan, ~8 months of spending saved
    900002  pensioner           pension income, older owner
    900003  negative buffer     volatile cash income, overdrawn, loan in arrears

The output is deterministic (fixed seeds): re-running it rewrites the same file.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests" / "fixtures" / "profiles.json"
AS_OF = "2025-12"
MONTHS = [f"2025-{m:02d}" for m in range(1, 13)]

PERSONAS = {
    900001: dict(kind="comfortable saver", seed=1, income=4200.0, income_cv=0.03, bills=1050.0, insurance=60.0,
                 loan_payment=0.0, discretionary=1900.0, start_balance=26_000.0, pension_share=0.0,
                 cash_share=0.05, age=44, gender="F", region="central", card="gold",
                 loan=None, flags=dict()),
    900002: dict(kind="pensioner", seed=2, income=1850.0, income_cv=0.01, bills=820.0, insurance=45.0,
                 loan_payment=0.0, discretionary=780.0, start_balance=11_000.0, pension_share=0.97,
                 cash_share=0.02, age=73, gender="M", region="east", card=None,
                 loan=None, flags=dict(is_pensioner=True)),
    900003: dict(kind="negative buffer", seed=3, income=1500.0, income_cv=0.45, bills=640.0, insurance=0.0,
                 loan_payment=260.0, discretionary=780.0, start_balance=-2600.0, pension_share=0.0,
                 cash_share=0.95, age=31, gender="F", region="north", card="classic",
                 loan=dict(status="D", end="2027-06-30"),
                 flags=dict(is_volatile_income=True, has_overdraft_history=True, has_loan_in_debt=True,
                            has_negative_buffer=True, is_balance_sliding=True)),
}

# Synthetic check-engine zones: 4 quartiles of a made-up 680-loan test (not the real F10 numbers).
ZONES = [
    {"group_order": 1, "loans": 170, "defaults": 41, "min_value": 0.0, "max_value": 4.2},
    {"group_order": 2, "loans": 170, "defaults": 16, "min_value": 4.2, "max_value": 11.5},
    {"group_order": 3, "loans": 170, "defaults": 6, "min_value": 11.5, "max_value": 120.0},
    {"group_order": 4, "loans": 170, "defaults": 5, "min_value": 120.0, "max_value": 120.0},
]


def months_for(p: dict) -> list[dict]:
    rng = np.random.default_rng(p["seed"])
    rows, balance = [], p["start_balance"]
    for month in MONTHS:
        money_in = max(0.0, p["income"] * (1 + p["income_cv"] * rng.standard_normal()))
        household_bills = p["bills"] * (1 + 0.04 * rng.standard_normal())
        disc = max(0.0, p["discretionary"] * (1 + 0.15 * rng.standard_normal()))
        cash, card = disc * p["cash_share"] * 0.9 + disc * 0.3, disc * 0.2
        transfers = disc - cash - card
        fees = 5.0 if balance >= 0 else 25.0
        fixed = household_bills + p["insurance"] + p["loan_payment"]
        money_out = fixed + disc + fees
        net = money_in - money_out
        avg_balance = balance + net / 2
        min_balance = min(balance, balance + net) - 0.3 * abs(net)
        balance += net
        rows.append({
            "month": month, "money_in": money_in, "money_out": money_out, "net_cash_flow": net,
            "fixed_costs": fixed, "discretionary_spending": disc, "household_bills": household_bills,
            "insurance": p["insurance"], "loan_payments": p["loan_payment"], "bank_fees": fees,
            "cash_withdrawals_genuine": cash, "card_withdrawals": card, "transfers_out_other": transfers,
            "avg_daily_balance": avg_balance, "month_end_balance": balance, "min_balance": min_balance,
            "days_below_zero": int(min(30, max(0, round(-avg_balance / 100)))) if min_balance < 0 else 0,
        })
    median_in = float(np.median([r["money_in"] for r in rows]))
    for r in rows:
        r["is_lean_month"] = bool(r["money_in"] < 0.55 * median_in)
        for k, v in r.items():
            if isinstance(v, float):
                r[k] = round(v, 2)
    return rows


def profile_for(account_id: int, p: dict, rows: list[dict]) -> dict:
    col = {k: np.array([r[k] for r in rows], dtype=float) for k in rows[0] if k != "month"}
    income, spending = float(np.median(col["money_in"])), float(np.median(col["money_out"]))
    buffer = float(np.mean(col["avg_daily_balance"][-6:]))
    peak = float(np.max(col["avg_daily_balance"]))
    flags = {"is_volatile_income": False, "is_pensioner": False, "has_overdraft_history": False,
             "is_balance_sliding": False, "has_loan_in_debt": False, "has_short_history": False,
             "is_stale_account": False, "has_negative_buffer": False, "has_zero_income": False, **p["flags"]}
    loan = p["loan"]
    return {
        "account_id": account_id,
        "typical_income": income,
        "typical_fixed_costs": float(np.median(col["fixed_costs"])),
        "typical_spending": spending,
        "typical_household_bills": float(np.median(col["household_bills"])),
        "buffer": buffer,
        "running_loan_payment": p["loan_payment"],
        "typical_discretionary_spending": float(np.median(col["discretionary_spending"])),
        "lean_month_income_p25": float(np.percentile(col["money_in"], 25)),
        "typical_monthly_surplus": income - spending,
        "buffer_months_of_spending": buffer / spending if spending else None,
        "months_of_history": 60,
        "first_month": "2021-01",
        "last_month": AS_OF,
        "income_volatility_cv": float(np.std(col["money_in"], ddof=1) / np.mean(col["money_in"])),
        "lean_month_share": float(np.mean(col["is_lean_month"])),
        "pension_income_share": p["pension_share"],
        "cash_income_share": p["cash_share"],
        "ever_overdrawn": bool(np.any(col["min_balance"] < 0)),
        "total_days_overdrawn": int(col["days_below_zero"].sum()),
        "days_overdrawn_last_6_months": int(col["days_below_zero"][-6:].sum()),
        "balance_vs_12m_peak": (col["avg_daily_balance"][-1] / peak) if peak > 0 else None,
        "owner_age_years": p["age"],
        "owner_gender": p["gender"],
        "branch_region": p["region"],
        "has_card": p["card"] is not None,
        "best_card_type": p["card"],
        "has_loan": loan is not None,
        "loan_status": loan and loan["status"],
        "loan_monthly_payment": p["loan_payment"] if loan else None,
        "loan_end_date": loan and loan["end"],
        **flags,
    }


def main() -> int:
    profiles, months = {}, {}
    for account_id, p in PERSONAS.items():
        rows = months_for(p)
        months[str(account_id)] = rows
        profiles[str(account_id)] = profile_for(account_id, p, rows)
    data = {
        "_note": "SYNTHETIC accounts generated by scripts/dump_fixtures.py. Not real dataset rows.",
        "as_of_month": AS_OF,
        "accounts": {str(a): p["kind"] for a, p in PERSONAS.items()},
        "profiles": profiles,
        "months": months,
        "zones": ZONES,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)} ({len(PERSONAS)} synthetic accounts, {len(MONTHS)} months each)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
