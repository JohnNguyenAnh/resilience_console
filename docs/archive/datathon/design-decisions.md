# Tangerine engine: design decisions (running log)

This chat is for design only. Coding happens later in the IDE, from the handoff file `CLAUDE-data-build.md`.

## Core requirement
- Any `account_id` a judge picks, any twist card: a correct answer in seconds, live.
- The engine is the product. The warehouse and app only feed it and display it.

## Jason's concept (Nov 7)
One screen: type any account number → see the judges' numbers → enter a hypothetical emergency → a chart shows whether the account survives, and for how long.

## Screen layout (one page, top to bottom)
1. **Account box**: account # input, Go, random button.
2. **Know the customer**: I, F, S, B, runway. Must match the judges' numbers.
3. **What if… (emergency box)**: structured controls, not free text:
   - Job loss → EI % slider (default 55%) + duration in months (default 6)
   - Bills increase % slider (applies to H)
   - One-off repair: $ amount or N months of spending
   - Output: new runway + "runs out in <month>"
   - **Chart**: balance month by month, baseline vs shocked; the zero crossing answers "do they make it?"
4. **The plan**: goal plan + backup plan, both updating live as sliders move.
- Optional AI extra: paste a twist card's text → AI fills the sliders. Sliders stay the source of truth.

## Architecture
- Pipeline: CSV → Python ingest → DuckDB (raw → staging → marts) → Python engine → Streamlit app (later).
- Storage: DuckDB in a single file. Not Postgres, not a data lake. Data is small (~125 MB) and static; the demo must run offline with no server.
- Star schema: `fact_account_month` + `dim_account` + `dim_district`. Marts: `mart_customer_profile`, `mart_loan_preloan`, `mart_default_drivers`, `mart_balance_slide`, `mart_findings`.
- Transforms: plain SQL files run in order. dbt-duckdb only if time allows.
- Shock and plan math runs live in `engine.py`, never pre-computed — judges set the parameters on the spot.
- Leave `transactions.csv` out of the deployed database, or store it as Parquet (GitHub 100 MB limit).
- Docker + compose for reproducibility. No Kubernetes, no AWS.

## Engine design
- `profile(account_id)` → `apply_shock(profile, shock)` → `make_plan(profile, result)`.
- Shock = `income_factor`, `duration_months`, `income_after_months`, `bills_increase_pct`, `one_off_cost`. Every twist card maps to these.
- Show the judges' runway (exact formula) beside our stress-adjusted runway (income = 25th percentile) and a month-by-month simulation.
- Validation: all 4,500 accounts × every preset. No crashes; parity with an independently written judge formula to 1 decimal.

## Seams to build now, use later (decided Nov 7)
Rough-in plumbing: cheap during P3, expensive to retrofit after the engine and tests each open their own connection.

### 1. Repo interface (pathway to Snowflake)
- `src/tangerine/repo.py` defines `ProfileRepo` with exactly three methods: `get_profile`, `all_account_ids`, `get_monthly`.
- `DuckDBRepo` is the only implementation today. `engine.py` never imports duckdb; it takes a repo.
- `get_repo()` switches on `TANGERINE_BACKEND` env var (default `duckdb`). The snowflake branch imports `repo_snowflake` lazily, so `requirements.txt` stays clean and `repo_snowflake.py` need not exist.
- Do NOT over-build: three methods, no dialect templating, no config framework.

### 2. Portable SQL conventions
- Use ANSI `PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY money_in)`, not DuckDB's `quantile_cont(...)`. Verified: the ANSI form works in DuckDB and is also Snowflake's syntax.
- `MEDIAN()`, `STDDEV_SAMP()`, window functions, `USING (col)` all work in both.
- **Identifier case:** Snowflake folds unquoted names to UPPERCASE; DuckDB preserves lowercase. Never quote identifiers; every repo lowercases result column names before returning.
- Keep `read_csv()` confined to `sql/00_raw/` — ingest is allowed to differ per backend. Staging and marts stay portable.

### 3. `as_of_date` parameter
- Thread `as_of_date` through the profile queries, defaulting to the account's latest month.
- Judge metrics are "median over all months" and "buffer over the last 6 months" — in production that window moves monthly, so every number must be reproducible for any point in time.
- This is what makes the F10 backtest possible.

### Optional Phase P8 — Snowflake
- Only after P6 findings are done. Drop without regret if time is short.
- Value: portability proof — the same SQL models, identical numbers on DuckDB and Snowflake, parity-tested on all 4,500 accounts. Strengthens Impact ("drops into a bank's existing warehouse").
- Use a Programmatic Access Token (`Authorization: Bearer <secret>`, `X-Snowflake-Authorization-Token-Type: PROGRAMMATIC_ACCESS_TOKEN`) against `POST /api/v2/statements`. Simpler than key-pair JWT.
- If the goal is just Snowflake experience, the Python connector is easier than REST. REST is the right choice only for the serverless/AI-agent angle.
- Do NOT claim scale: 1M transaction rows is small, and a cold warehouse is slower than DuckDB. Judges will ask.
- Write `docs/SNOWFLAKE.md`: export marts → Parquet, PUT to stage, COPY INTO, set env vars, run parity against both.

## Production reality (for the pitch, no build cost)
The given CSVs are a snapshot of a moving stream. In a real deployment:
- **Transactions**: append-only event stream; monthly aggregates rebuild incrementally (only the current month).
- **Loans, clients, accounts**: slowly changing records. Keep **Type 2 history** (valid_from / valid_to) rather than overwriting — our whole Discovery depends on knowing what was true *before* trouble hit. A bank that overwrites loan status can see "in debt now" but not the slide.
- The engine's `as_of_date` makes every number reproducible for any point in time.
- One slide in the pitch, ~30 seconds.

## Edge cases the engine must handle
| Case | Count | Handling |
|---|--:|---|
| Buffer ≤ 0 | 23 | Runway 0; plan starts with "exit overdraft" |
| Median income 0 | 10 | EI = 0; no divide-by-zero |
| No shortfall | ~3,300 at baseline | "no shortfall (120+)" |
| Pensioners (>30% pension income) | 740 | Flag that job loss/EI doesn't apply; still show the judges' number |
| Short history (12 months) | some | Confidence note |
| History ends before Dec 2025 | 76 | Buffer uses the account's own last 6 rows; note it |
| Running loan (C/D) | 448 | P > 0; plan can use the loan end date |
| Loan status D | 45 | Red flag |
| Unknown account_id | — | Clear message |

## Check-engine light (Discovery layer)
Income volatility, overdraft history, and the balance slide before the first overdraft, shown beside the judges' runway.

## Pitch analogy
The judges' runway is a fuel gauge; we add a check-engine light.

## Open questions
- Chart horizon: until the money runs out, or a fixed window (12 or 24 months)?
- Plain SQL or dbt-duckdb?
- F10 backtest cutoff: 2025-06-30, or earlier for a longer outcome window?
