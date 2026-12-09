# Tangerine track: first findings (Nov 7)

Challenge: an engine that (1) knows the customer: I, F, S, B, runway; (2) applies an adjustable shock; (3) makes a goal plan plus a backup plan. Judging: Discovery 35 / Data Use 25 / Communication 25 / Impact 15. Live twist on a judge-picked account_id.

Data: 4,500 accounts, 2020-01 to 2025-12, 12–72 months each (median 36). 682 loans, 76 defaulted (B+D).

## Findings
- **Overdraft before the loan = default.** 27 accounts had a negative-balance day before their loan was granted, and all 27 defaulted. Overall, all 76 defaulters had negative days and no non-defaulter did (part of this is probably leakage after default).
- **Income volatility predicts default.** Pre-loan income CV top quartile: 22.8% default rate vs 4.1% in the bottom quartile (5.6x). Defaulters' median CV is 0.87 vs 0.40.
- **Payment-to-income.** Top quartile: 19.9% default vs 4.1% in the bottom.
- **Buffer barely separates them** (2.0 vs 1.9 months of spending before the loan). Volatility and overdraft history matter more than the size of the cushion.
- **Early warning.** Before a defaulter's first overdraft, their average balance as a share of its 12-month peak: about 65% (4–12 months before), 58% (3 months), 43% (2 months), 24% (1 month). There is a 2–3 month warning window.
- **EI twist at scale.** Under the judges' formula with EI at 55%, 454 accounts run out within 3 months and 1,587 (35%) within 6. With no shock, 3,315 have no shortfall.
- **Pensioners.** 740 accounts (16%, median age 72) get more than 30% of income from pensions. An EI/job-loss shock does not apply to them, so the engine should flag that.
- **Medians hide lean months.** 19% of accounts already have at least 20% of months with income below 55% of their median, so they live through "EI-level" months regularly.
- Card holders: median income 13.6k vs 5.8k; buffer 35.8k vs 19.1k.
- Region differences are small (7–12% of accounts under 3 months of EI runway).

## Caveats
- Loan "running at end-2025" was approximated as start + duration × 30.44 days.
- 10 accounts have median income 0; 23 have a negative buffer.
