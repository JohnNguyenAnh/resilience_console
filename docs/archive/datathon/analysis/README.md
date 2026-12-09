# Real-dip analysis scripts (Nov 15, 2026)

These produced the evidence in `docs/archive/datathon/DESIGN-stress-test-peers-watchlist.md` §2.
They are exploratory scripts, not production code. Rebuild the logic as dbt models
(`mart_real_dips`, `mart_dip_risk`) and compare the numbers.

Paths point to the chat workspace (`/mnt/user-data/uploads/...`); change `U=` to your `data/` folder.
Run in order: 03 writes `mid_events.csv`, which 04 reads.

| Script | Produces |
|---|---|
| 01_first_probe.py | first count of dips, penalty interest, payday timing, standing-order share (47%) |
| 02_formula_vs_reality.py | spending during dips vs normal; judge-formula balance drop vs actual (68% better than formula) |
| 03_real_dips_by_type.py | 2,584 mid-history dips, 100% cash earners, spending ~70% by category, 96% recovery |
| 04_predictability_and_survivors.py | soft-month signal (7.4% → 12.4%), survivors vs overdrawn, overdraft rate by savings band |

Definition used: a real dip = 2+ consecutive months with money_in <= 55% of the account's
median money_in; dips touching the account's first or last month are excluded ("mid-history").

Known differences to fix in the dbt version:
- These use whole-history medians (fine for description, NOT for the backtest: use as_of_date).
- Pre-dip savings used the previous month-end balance. The design says to use the mean
  avg_daily_balance over the 6 months before the dip, divided by S. Expect the band rates to shift.
- Income type here: pension_in/money_in > 0.3, else transfers_in/money_in > 0.5, else cash.
