# Design: Personal Stress Test + "People Like You" + Bank Watchlist

Status: draft for Jason's approval (Nov 15). Extends the existing Tangerine Resilience Engine; it does not replace it. `FILE-MANIFEST.md`, `CLAUDE-app-build.md` and `design-decisions.md` still hold, except where this doc says otherwise.

---

## 1. Intent

Win the Tangerine track and make a strong portfolio piece. The new Discovery story is grounded in shocks that **actually happened** in the data, not only simulated ones.

**Pitch line:** *"We learned the plan from 2,584 shocks that really happened. The people who made it weren't the ones who cut hardest. They were the ones who had 2 months saved."*

**Framing:** a bank stress test, for one person. We can't predict *when* a shock hits. We can predict *how badly it would hurt this customer*, and what to do about it.

## 2. Evidence this design rests on (verified Nov 15 against the full data)

A **real dip** = 2 or more consecutive months with `money_in` ≤ 55% of the account's median `money_in`, excluding dips that touch the account's first or last month.

| Finding | Number |
|---|---|
| Real dips mid-history | 2,584 events across ~840 accounts |
| Who has them | **100% cash earners**. Salary-like (transfers > 50% of income) and pension (> 30%) accounts never do |
| Length | median 2 months; 96% back to ≥ 80% of normal income within 3 months |
| Spending during a dip | ~70% of normal (cash withdrawals 55%, bills 79%, insurance 72%, loan payments 97%) |
| Judges' formula vs reality | in the earlier probe, real balance drop was about half the formula's prediction; real outcome better than formula in 68% of dips |
| Who went overdrawn | 128 of 2,584. Their pre-dip savings: **1.4** months of spending vs **2.4** for those who got through. They cut *more* (59% vs 69%) and still went under |
| Overdraft rate by pre-dip savings | < 0.5 mo: 33% (n=21) · 0.5–1: 22.5% (n=173) · 1–2: 5.4% (n=707) · **2+: 2.7%** (n=1,417) |
| Timing signal | base 7.4% chance a dip starts next month; after a soft month (income 55–80% of normal) 12.4% (1.7×). No seasonality; past dips don't raise it |
| Locked-in money | standing orders = 47% of income for the median account; 45% of accounts commit > 50% |

Caveats to state openly: 128 overdraft cases is a small sample; evidence covers cash earners only; correlations, not causation; these are irregular-income dips, not observed job losses with EI. The pre-dip savings measure above used the prior month-end balance and must be **recomputed** with the measure in §6.2.

## 3. Goals, non-goals, anti-goals

**Goals**
- A. Personal stress test: judges' numbers + chance of going overdrawn + heads-up light + data-derived goal and backup plans.
- B. One "people like you" line built from real dips.
- C. A bank-side watchlist ranking all 4,500 accounts, with a backtest showing it works.

**Non-goals**
- Predicting *when* a shock hits. No ML timing model.
- Any claim about how people behave after a *job loss*. The data has none.
- New UI framework or architecture. Same DuckDB → engine → Flask stack.

**Anti-goals (failure even if it runs)**
- The judges' runway differs from their answer key. Parity stays sacred.
- Showing a "measured" overdraft risk for salary or pension customers. Their risk was never measured.
- Presenting correlation as cause ("saving 2 months *will* protect you").
- The demo screen scrolls at 1366×768.

## 4. Constraints

- All money math in `engine.py`. Flask and JS compute nothing (existing rule).
- `judge_reference.py` stays independent; parity tests unchanged.
- Demo screen still fits 1366×768. The watchlist is a separate page, so the one-screen rule applies to the stress-test page only.
- Build order **A → B → C**. Each stage ends with a working, demo-ready app.
- Every new number in the pitch shows its `n`.

## 5. Approaches considered

1. **All three as one engine with a second page (chosen by Jason).** A and B extend `run()` and the existing page; C is a new page reusing the same profiles. Most to build, but every piece answers a different judging criterion (A: the brief, B: Discovery/Communication, C: Impact).
2. A only. Safest, but the Discovery story is thinner.
3. A + B only. Strong demo, but no bank-side angle for Impact or the portfolio.

## 6. The design

### 6.1 Customer type (new profile column `income_type`)
Over the account's full history:
- `pension` if `pension_in / money_in` > 0.30
- else `salary` if `transfers_in / money_in` > 0.50
- else `cash`

Pension check runs first. These thresholds match the analysis in §2.

### 6.2 Savings in months (`buffer_months`)
`buffer_months = B / S` (judge B and S). For real dips, the comparable "before" number is the mean `avg_daily_balance` over the 6 months before the dip's first month, divided by that account's S. Recompute the §2 overdraft table with this definition before quoting it.

### 6.3 Part A: the stress test (extends `engine.run()`)

Adds these fields to the `run()` output (and so to the API contract in `CLAUDE-app-build.md` §5):

```json
"income_type": "cash",
"buffer_months": 1.3,
"overdraft_risk": {
  "measured": true,
  "pct": 5.4, "band": "1–2 months saved", "n": 707,
  "label": "Customers like this went overdrawn 5.4% of the time in a real income dip"
},
"heads_up": { "on": true, "reasons": ["Income last month was 62% of normal"] },
"locked_in": { "monthly": 4120.00, "share_of_income": 0.46, "items": ["loan payment", "household bills"] }
```

- **overdraft_risk:** looked up from a small table `mart_dip_risk` (band → pct, n). Bands: < 1, 1–2, 2+ months (merge the two lowest bands from §2; n=21 is too small alone). For `salary` and `pension`, `measured: false`, `pct: null`, label: *"Not measured: customers paid this way had no real income dips in the data."*
- **heads_up** turns on if either the latest month's income is 55–80% of I (the 1.7× signal), or the existing balance-slide flag is on.
- **locked_in:** standing orders plus the running loan payment P. Don't count the loan twice when a standing order has purpose `loan payment`.

**Goal plan (changes the old 3/6-month target):** target = **2 months of spending** for everyone. For cash earners the headline cites the evidence ("below 2 months, overdraft risk is about 8× higher"). For salary and pension customers it says the line is borrowed from cash earners. Keep the existing saving-rate and months-to-goal logic. If already at 2+ months, say so and show the next milestone (3 months).

**Backup plan:** cut flexible spending (the existing `D`, discretionary) by 30%, which brings it to roughly the 70% real dippers reached. This replaces the arbitrary `BACKUP_CUT_PCT` with an evidenced one; the value stays 0.30. Show locked-in items as "can't cut". The new runway after the cut is the **realistic runway**. If buffer_months < 1, the headline must say plainly that cutting alone is not enough (the overdrawn group cut harder and still went under).

### 6.4 Part B: "people like you" (one line on the stress-test page)
- Pre-computed table `mart_real_dips`, one row per real dip: account_id, start/end month, length, income ratio, spending ratio, pre-dip buffer_months (§6.2), went_overdrawn.
- For a cash-earner customer, the peer group = real dips from *other* accounts with pre-dip buffer_months within ±0.5 of this customer's. If fewer than 50 events, widen to ±1.0; if still fewer than 50, show nothing.
- Output line: *"Of 312 real income dips by customers with savings like yours, 94% got through without going overdrawn. They cut spending to 70% of normal."*
- Salary and pension customers: no peer line.

### 6.5 Part C: bank watchlist (new page `/watchlist`)
- Table of all 4,500 accounts, sorted by risk: heads-up on first, then lower buffer_months, then shorter EI-55% runway (judges' formula).
- Columns: account, income type, buffer months, EI runway, overdraft risk %, heads-up reasons, region.
- Filters: income type, region. Clicking a row opens that account on the stress-test page.
- Header counts, e.g. "312 cash earners below 1 month of savings."
- **Backtest (Discovery for C):** use the existing `as_of_date` seam and the F10 cutoff. Rank accounts using only data up to the cutoff, then report what share of the overdrafts after the cutoff came from the top 10% of the list.

### 6.6 New findings (`findings.py`)
- **F13 real dips:** count, cash-only, length, recovery, spending ratio by category.
- **F14 savings vs overdraft:** the band table with n. This is the pitch chart.
- **F15 heads-up signal:** base rate vs soft-month rate.
- **F16 watchlist backtest.**

### 6.7 Data layer
New marts in `sql/20_marts/`, ordered after `22_mart_customer_profile`:
- `26_mart_real_dips.sql`: gaps-and-islands over `fact_account_month`
- `27_mart_dip_risk.sql`: band table from real dips
- `mart_customer_profile` gains `income_type`, `buffer_months`, `soft_income_last_month`, `locked_in_monthly`

New quality checks: every real dip belongs to a cash earner; dip-risk bands' n sums to the dip count.

## 7. Demo flow (5 minutes)

1. **Pitch (1 min):** the F14 chart and the pitch line.
2. **Live twist (3 min):** judge's account → judges' runway (matches their sheet) → risk + peer line → plan. If they pick a pensioner, the existing banner still applies.
3. **Close:** 15 seconds on the watchlist: "and the bank sees all 4,500 at once."

## 8. Calls made by Claude (Jason to check)
- Salary and pension customers get the 2-month goal labelled "borrowed", but **no** risk % or peer line.
- The goal target changes from 3/6 months to 2 months, with 3 months shown as the next step.
- The two smallest savings bands are merged (< 1 month).
- Peer group needs at least 50 dips.
- The watchlist sort order is rule-based (§6.5), not a model.

## 9. Left to the builder
SQL implementation details, exact chip and banner wording, watchlist styling (reuse the §7 visual system), test fixtures.
