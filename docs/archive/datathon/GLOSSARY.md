# Finance terms — a beginner's guide

A plain-language reference for the Tangerine resilience engine. Written for someone with no finance background who has to explain this to judges.

---

## 1. The mental model

Picture a **bathtub**:

| Part | The term |
|---|---|
| Tap running in | **income** |
| Drain running out | **spending** |
| Water already in the tub | **buffer** (savings) |
| How long until it's empty | **runway** |

A shock does one of three things: slows the tap (job loss), widens the drain (bills go up), or scoops water out (a surprise repair).

The idea underneath is **liquidity** — not "how rich are you" but "how long can you keep paying your bills." A wealthy person with everything tied up in a house can have *less* liquidity than someone modest with cash in the bank. Runway measures liquidity.

The opposite term is **solvency** — whether what you own exceeds what you owe, overall. You can be solvent (own a lot) and still illiquid (can't pay this month). People usually get into trouble through illiquidity, not insolvency.

---

## 2. The judges' six numbers

The brief gives each a letter. All are calculated per customer from their own monthly history.

### I — typical money in
The **median** of monthly money in. "In a normal month, this much arrives."

Includes wages, pensions, transfers from elsewhere, and interest the bank pays.

### F — fixed costs
The **median** of household bills + insurance + loan payments. The things that are hard to skip — rent, hydro, insurance premiums, loan instalments.

**Why it's shown but not used in the runway calculation:** F is already *inside* S. Total spending includes the fixed part. Subtracting it again would count the same dollars twice. It's displayed because the brief asks to show "bills and fixed costs," and because it tells the customer how much of their spending is genuinely hard to cut.

> **Likely judge question.** "Why isn't F in your runway formula?" Answer: because S already contains it; including both would double-count.

### S — typical spending
The **median** of monthly money out — everything leaving the account, fixed and flexible together.

### H — household bills
The **median** of household bills alone (rent and utilities). It matters because a "bills go up 15%" shock applies to *this*, not to all spending.

> A worked example: if H is $2,793 then a 15% rise is **$419**, not 15% of total spending. Getting that wrong is the commonest way to disagree with the judges' answer key.

### B — buffer
The average daily balance over the customer's **last six months**. The cushion — money sitting in the account that can absorb a shock.

**Why only six months:** recent savings reflect their current situation. Averaging five years back would include a cushion they no longer have.

**Why average daily balance rather than the month-end figure:** month-end can be flattered by timing. If payday is the 30th, the balance looks healthy on the 31st and was near zero for three weeks. The daily average tells the truth.

### P — loan payment
The monthly loan instalment, counted only if the loan is **still running**. If the loan is paid off, it's zero.

---

## 3. Runway, and how a shock changes it

```
gap     = spending after the shock − income after the shock
runway  = (buffer − one-off costs) ÷ gap
```

**Gap** is the monthly bleed — how much more goes out than comes in. Also called a **shortfall** or **negative cash flow**.

If income is greater than or equal to spending there is no gap, nothing drains, and the answer is **"no shortfall."** That's most customers in normal times.

Capped at 120 months, because beyond ten years the number is meaningless.

**How each shock enters the formula:**

| Shock | What changes |
|---|---|
| Job loss, EI at 55% | income becomes 0.55 × I |
| Bills up 15% | spending becomes S + 0.15 × H |
| Repair costing a month of spending | one-off cost = S, taken off the buffer |

**The important asymmetry:** an income shock changes the *bleed rate*, so damage compounds every month. A one-off cost is a single hit to the buffer and the bleed rate is untouched. That's why job loss is far more dangerous than an expensive repair, even when the repair costs more upfront.

---

## 4. Money-flow words from the dataset

| Term | Meaning |
|---|---|
| **Credit** | money coming in (confusingly, the opposite of a credit card) |
| **Debit** | money going out |
| **Cash deposit** | cash paid in at the bank. Often a sign of self-employment or cash wages |
| **Cash withdrawal** | cash taken out |
| **Card withdrawal** | an ATM or card transaction |
| **Transfer in / out** | money moved to or from another bank |
| **Standing order** | an instruction to pay the same amount every month automatically — rent, insurance, a loan. The customer's *committed* spending |
| **Bill payment** | a bill paid at the bank |
| **Statement fee** | a small admin charge for sending statements |
| **Penalty interest** | a charge for going below zero. In this data it averages about $16 per affected customer, so it's a symptom, not a cost worth optimising |
| **Interest credited** | interest the bank pays the customer |
| **Pension** | retirement income. Important because someone on a pension cannot be laid off |
| **Balance** | money in the account at a point in time |
| **Overdraft** | a balance below zero — spending money you don't have |

### Discretionary vs committed
- **Committed** (or non-discretionary): must be paid — rent, insurance, loan instalments.
- **Discretionary**: flexible, and the only part a backup plan can realistically cut.

Our backup plan assumes a 30% cut to discretionary spending and leaves committed spending alone.

### Account, client, disposition
Banking jargon for who owns what:
- **Account** — the account itself
- **Client** — a person
- **Disposition** — the link between them, recording whether that person is the **owner** or an **authorised user** (someone allowed to use it, like a spouse or child)

---

## 5. Loan words

| Term | Meaning |
|---|---|
| **Principal** | the amount borrowed |
| **Duration / term** | how many months to repay |
| **Monthly payment / instalment** | the fixed monthly amount |
| **Default** | failing to repay as agreed. In this data, statuses B (finished, not repaid) and D (running, in debt) |
| **Payment-to-income ratio** | monthly payment ÷ monthly income. How heavily the loan weighs on them |
| **Debt service** | the cost of servicing debt — the payments. Canadian lenders use **GDS** and **TDS** ratios (gross and total debt service), which are the same idea applied to housing and all debts |

Loan status codes in this dataset: **A** finished and repaid · **B** finished, not repaid · **C** running, on track · **D** running, in debt.

---

## 6. Shock and plan words

### EI — Employment Insurance
Canada's unemployment benefit. It pays roughly **55% of your usual earnings**, which is why the judges' job-loss shock multiplies income by 0.55.

**Insurable earnings** is the income EI is calculated from. Crucially, EI is **capped at a weekly maximum** — so a high earner does *not* get 55%, they get the cap. The judges' flat 55% is a simplification that is optimistic for high earners.

> **Likely judge question.** "Doesn't EI have a maximum?" Answer: yes, and the brief's flat 55% overstates EI for higher earners. We match the judges' formula so our numbers are comparable, and we can note where the real cap would make things worse.

### Stress test
Deliberately applying a bad scenario to see what breaks. Canada has a mortgage stress test — lenders check you could still pay if rates rose. **Your app is a stress test.** That's a good word to use with judges.

### Emergency fund
Savings held specifically for shocks. The standard advice is **three to six months of expenses**. Our goal plan targets three months normally and six when income is unpredictable — which is the mainstream recommendation, not something we invented.

### One-off cost
A single unexpected expense (the furnace). Hits the buffer once, rather than changing the monthly bleed.

---

## 7. Statistics words

### Median vs mean
- **Mean** = add everything, divide by the count. One unusual month (a tax refund, a car purchase) drags it around.
- **Median** = the middle value when sorted. Describes a *typical* month.

The judges chose median deliberately, so that one odd month doesn't distort a customer's picture.

### Percentile
The value below which a given share of months fall. The **25th percentile** of income is a *lean* month — a quarter of months are worse than this.

Our stress runway uses the 25th percentile instead of the median: "what if this is one of their bad months?"

### Coefficient of variation (CV)
Standard deviation ÷ mean — how much something swings *relative to its size*. A CV of 0.2 is steady income; 1.0 swings wildly.

This matters because it's the strongest behavioural signal in the data: the most volatile quarter of customers defaulted **5.6× more often** than the steadiest. Worth saying plainly: unpredictable income predicts trouble better than small savings do.

### Quartile
Splitting customers into four equal groups, worst to best. "Top quartile" = the worst 25% on that measure.

### AUC
"Area under the curve" — a score from 0.5 to 1.0 for how well a number separates two groups. **0.5 is a coin flip; 1.0 is perfect.**

Plain reading: pick one customer who defaulted and one who didn't at random. AUC is the probability your measure ranks the defaulter as riskier.

Our result: the stress runway scores **0.752** against the judges' runway at **0.639**.

### Confidence interval
A range the true value probably sits in. Ours for the improvement is **[0.048, 0.180]**, and because that range does not include zero, the improvement is unlikely to be chance.

> **Likely judge question.** "How do you know your measure is actually better?" Answer: AUC 0.752 versus 0.639, a gap of 0.113, with a confidence interval that excludes zero.

### Data leakage
When a predictor secretly contains the answer. Our example: *all* defaulters had negative-balance days — but status D means "currently in debt," so the negative balance is a *consequence* of defaulting, not a warning of it. Useless for prediction.

The clean version: 27 customers went below zero **before their loan was even approved**, and all 27 later defaulted. That one is honest because it only uses information the bank had at the time.

> Say this proactively. Volunteering the trap reads as rigour; being caught on it reads as luck.

### Backtest
Testing a prediction using only data from before the outcome. Compute the risk flags as of mid-2025, then check who actually got into trouble afterwards. It's the only honest way to claim a measure predicts anything.

---

## 8. Questions a judge might ask

| Question | Short answer |
|---|---|
| Why isn't F in the runway? | S already includes it — using both double-counts. |
| Why median, not average? | One unusual month shouldn't distort the typical picture. |
| Why only six months for the buffer? | Recent savings reflect their current situation. |
| Why does your number differ from ours? | We also run a stress version using a lean month (25th percentile) instead of a typical one. The judges' number is shown beside it, unchanged. |
| Is three months the right emergency fund? | Standard advice is three to six. We use six when income is unpredictable. |
| How do you know the flags work? | AUC 0.752 vs 0.639, confidence interval [0.048, 0.180], excludes zero. |
| Couldn't they just borrow to get through? | Honest answer: we can't tell. The data has no credit limits or available credit, so runway measures cash on hand only. |
| Doesn't EI have a cap? | Yes. The flat 55% is optimistic for high earners. We match the judges' formula for comparability and flag where the real cap would bite. |
| Is 76 defaults enough to conclude anything? | It's a small sample, which is why every rate is reported with its denominator and why we give a confidence interval rather than a point estimate. |
| What about inflation? | Not modelled. The bills shock is the lever for that, and the brief links Statistics Canada CPI data for sizing it. |

---

## 9. Plain-language versions for the screen

Judges score Communication at 25%. Finance jargon costs you there. Use the right-hand column on screen and the left in Q&A.

| The term | What to put on screen |
|---|---|
| Typical money in (I) | What normally comes in |
| Fixed costs (F) | Bills you can't skip |
| Typical spending (S) | What normally goes out |
| Buffer (B) | What you've got put by |
| Runway | How long the savings last |
| Gap / shortfall | How fast money drains |
| No shortfall | More comes in than goes out |
| Discretionary spending | Flexible spending |
| Income volatility | Unpredictable income |
| Stress-adjusted runway | How long in a bad month |
