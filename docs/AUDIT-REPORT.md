# Audit report: 2026-12-09

Read-only audit of `resilience_console` against `docs/TARGET.md`. No file other than this one was created or changed. The test suite was run with Python's byte-code and pytest caches turned off, so it wrote nothing into the repo.

---

## 1. Summary

- **State:** a working datathon project. It has a DuckDB warehouse built from plain SQL (raw → staging → marts plus quality checks), a Python engine, an independent judge oracle with parity tests, a FastAPI + plain-JS demo app and generated findings. It is on `main` with 2 commits. `docs/`, a duplicate `resilience-console-docs/` folder and a `.zip` of it are untracked.
- **Health:** good. **64 / 64 tests pass** (about 3.4 min). Judge parity holds for all 4,500 accounts. The one snag is the environment: `tests/test_app.py` will not import with the installed Starlette unless the `httpx2` package is added. Dependency versions are not pinned.
- **Carry-over:** about **70–75 % of the existing logic carries over** (engine, oracle, config, findings, nearly all SQL logic, tests). Most of it needs a new wrapper rather than a rewrite. What gets replaced is mostly delivery: the plain-JS page, the orphaned React build in `web/dist`, DuckDB as the serving database, and the Docker/Make setup.
- **Biggest changes:**
  1. **DuckDB SQL → dbt models on PostgreSQL.** Parity must survive the move. Watch `median`, `quantile_cont`, `round(double, 1)` and the window median.
  2. **The engine gets a repository interface.** Today it opens DuckDB itself. The money math in `app/plan.py` and in JavaScript moves into the engine, and an `as_of_date` seam is added.
  3. **A real product around it.** Login, roles, branch row-level security, case notes with an audit log, a React app, Airflow, AWS with Terraform and CI/CD, and the AI copilot. None of this exists yet, and nor do the design-spec features (income type, real dips, peer line, watchlist, backtest).

---

## 2. What exists today

### 2.1 Inventory

Git: branch `main`. Commits: `569661a commit_first_draft` (2026-12-09) and `00e2677 Initial commit` (2026-12-07). Uncommitted: `docs/`, `resilience-console-docs/` and `resilience-console-docs.zip`, all untracked. 90 files are tracked.

Directory tree (skipping `.git`, caches, `node_modules`; data files show their size):

```
.dockerignore  .gitignore  Dockerfile  Makefile  docker-compose.yml  pyproject.toml  requirements.txt
README.md                  2 lines: describes the TARGET stack, not what exists
claude.md                  datathon EDA context (loaded by Claude Code as project instructions)
DATATHON_README.md         full datathon README (24 KB)
HANDOFF.md                 datathon hand-off notes
project prottotype.md      original datathon build spec (filename has a typo and a space)
resilience-console-docs.zip   + resilience-console-docs/docs/   identical copy of docs/ (untracked)
.github/copilot-instructions.md   (no workflows: there is no CI)
90days_what_if_app/README.md      empty stub ("# 90days_what_if_app")
Tangerine/README.md        official brief (source of truth for judge formulas)
Tangerine/data/*.csv       9 CSVs, ~125 MB (gitignored)   transactions 102.6 MB, monthly_summary 21.6 MB
data/*.csv                 same 9 CSVs, ~126 MB (gitignored). Different byte sizes; for loans.csv the only difference is line endings (CRLF)
src/tangerine/  __init__.py config.py pipeline.py engine.py judge_reference.py check_engine.py history.py findings.py
sql/00_raw/     01..09_raw_*.sql           (9 files)
sql/10_staging/ 01..10_stg_*.sql           (10 files)
sql/20_marts/   01_macro_judge_runway, 02_dim_district, 03_dim_account, 04_fact_account_month,
                05_mart_customer_profile, 06_mart_shock_runways, 07_mart_loan_preloan, 08_mart_default_drivers,
                09_mart_balance_slide (+ _summary), 10_mart_committed_obligations, 11_mart_findings
sql/90_quality/ 01..10 checks (must return 0 rows)
tests/          conftest.py test_quality.py test_judge_parity.py test_engine.py test_app.py
app/            __init__.py main.py (FastAPI) plan.py   static/ index.html app.js (594 lines) style.css
notebooks/01_eda.ipynb     (691 KB, outputs embedded)
work/discovery_auc.ipynb   legacy notebook (HANDOFF says superseded)
reports/        findings.md showcase.md data_dictionary.md devpost_writeup.md  figures/*.png (7)
warehouse/      tangerine.duckdb 180 MB, transactions.parquet 17 MB (gitignored; built 2026-11-08)
web/dist/       built React app "Twin Runway": index.html, assets/index-*.js (735 KB), *.css (tracked)
web/dist/data/  accounts.json 1.8 MB, portfolio.json, history/*.json ×4,500 (~20 MB) (ignored by the `data/` rule)
web/node_modules/  123 MB: react, vite, typescript, recharts, @reduxjs, vitest … (ignored)
                   NO web/src, package.json, tsconfig or vite config: the React source is missing
```

**Languages and dependencies actually used:** Python (pandas, numpy, duckdb, pyarrow, matplotlib, FastAPI, uvicorn, pytest, httpx, jupyterlab, nbconvert), SQL (DuckDB dialect), and vanilla JS, HTML and CSS. `requirements.txt` uses only `>=` pins. The Dockerfile uses `python:3.12-slim`. The local machine runs Python 3.14.2 with duckdb 2.0.0, pandas 3.0.0 and fastapi 0.162.2. There is no lockfile and no CI.

**Where the data lives:** the raw CSVs are in `data/` (preferred by `config.py:19-22`) and again in `Tangerine/data/`. Both are gitignored (`.gitignore:2,9,10`), and no data file appears anywhere in git history. The largest blobs in history are the notebook (691 KB) and the JS bundle (735 KB). Derived data lives in `warehouse/` (gitignored). The JSON in `web/dist/data/` is ignored by accident: the `data/` pattern on `.gitignore:9` matches any folder named `data`.

### 2.2 How it works today

| Component | Files | What it does |
|---|---|---|
| **Ingest / pipeline** | `src/tangerine/pipeline.py` | 1) converts `transactions.csv` → Parquet once; 2) writes `config.THRESHOLDS` into `marts.config_thresholds`; 3) runs every `.sql` in `00_raw → 10_staging → 20_marts` in filename order after filling `{{DATA_DIR}}`-style placeholders; 4) runs the `90_quality` checks and fails if any returns rows. Rebuild ≈ 15 s. |
| **SQL: raw** | `sql/00_raw/01–09` | `read_csv` of each CSV with explicit types (`month` as text); transactions come from Parquet. No transformation. |
| **SQL: staging** | `sql/10_staging/01–10` | `stg_districts`, `stg_accounts` (district → `branch_district_id`), `stg_clients` (age on 2025-12-31), `stg_dispositions`, `stg_account_owner`, `stg_cards` (best card), `stg_loans` (`is_running` = C/D, `is_defaulted`), `stg_standing_orders`, `stg_monthly_summary` (+ fixed, discretionary, net), `stg_transactions`. |
| **SQL: marts** | `sql/20_marts/01–11` | Judge runway as a SQL macro; star schema (`dim_district`, `dim_account`, `fact_account_month` with `months_from_end`, `is_lean_month`); **`mart_customer_profile`** (I F S H B P + context, risk features, flags; *the engine reads only this*); `mart_shock_runways` (5 judge twists + 2 stress); `mart_loan_preloan` (pre-loan features, no leakage); `mart_default_drivers` (quartiles); `mart_balance_slide` (+summary); `mart_committed_obligations`; `mart_findings` (F1–F9, F11). Every column has a `comment on`. |
| **SQL: quality** | `sql/90_quality/01–10` | money-in/out identities, no duplicate account-months, every account has months, loans valid, one owner, profile complete, loan amount = duration × payment, raw row counts, runway 0–120. |
| **Engine** | `src/tangerine/engine.py` | Entry points: `run(account_id, shock)` → JSON-safe dict, `get_profile`, `judge_runway`, `stress_runway`, `simulate`, `make_plan`, `context_notes`, `Shock`, `PRESETS`, CLI. It loads `mart_customer_profile` into memory once (`_profiles`, line 126). **It imports a database library indirectly:** `ensure_warehouse()` and `_profiles()` import `tangerine.pipeline` (which imports `duckdb`) inside the function bodies (lines 113, 128). It can also *build* the warehouse if missing (line 118). Helpers `check_engine.py` (F10 red/amber/green zones) and `history.py` (last 6 months) do the same. |
| **Judge oracle + parity** | `src/tangerine/judge_reference.py`, `tests/test_judge_parity.py`, `tests/test_engine.py` | A pandas re-implementation read straight from the CSVs. P comes from dates rather than status, as a cross-check. Tests compare all six judge numbers for 4,500 accounts (tolerance 0.01), all 5 twist runways (null pattern exact, ≥ 99.9 % identical, otherwise within one 0.1 step), and the engine runway vs the oracle. |
| **Web app** | `app/main.py`, `app/plan.py`, `app/static/*` | FastAPI. Routes: `GET /` (static page), `/api/meta`, `/api/accounts`, `/api/plan/{account_id}` (preset or custom shock → `engine.run` + check-engine light + 6-month look-back + 12-month plan). No auth, no writes. CORS `*` by default. The frontend is hand-written JS with inline-SVG charts. |
| **Second frontend (orphan)** | `web/dist/**` | A built React/Vite app called "Twin Runway" that reads static JSON (`web/dist/data/*.json`) instead of the API. It **re-implements the runway formula in JS**, including an EI monthly cap of $3,159 that the engine does not have. Its source code is not in the repo. |
| **Findings / notebooks / charts** | `src/tangerine/findings.py`, `notebooks/01_eda.ipynb`, `work/discovery_auc.ipynb`, `reports/*` | `findings.py` reads the marts and computes AUC + bootstrap for F10 (stress 0.752 vs judge 0.639). It writes `reports/findings.md`, `showcase.md`, `data_dictionary.md` (from `duckdb_columns()`) and 7 PNGs. The EDA notebook imports from `tangerine` and copies no logic. `work/discovery_auc.ipynb` is a standalone legacy notebook. |
| **Docker / Make / CI** | `Dockerfile`, `docker-compose.yml`, `Makefile` | One Python image holding the code. The services `pipeline`, `test`, `findings`, `engine`, `notebook` (Jupyter with **no token**) and `app` mount `./data` read-only and `./warehouse` read-write. Make targets wrap them. **No CI** (`.github/` holds only Copilot instructions). |

---

## 3. Test results

Command: `python -m pytest -p no:cacheprovider -q` with `PYTHONDONTWRITEBYTECODE=1`. The existing warehouse was used read-only, so it was not rebuilt.

| Suite | Tests | Passed | Failed | Skipped | Runtime |
|---|--:|--:|--:|--:|--:|
| test_quality, test_judge_parity, test_engine | 46 | 46 | 0 | 0 | 136 s |
| test_app | 18 | 18 | 0 | 0 | 66 s |
| **Total** | **64** | **64** | **0** | **0** | **≈ 3.4 min** |

- **Collection error, environment only:** `tests/test_app.py` fails at import with the installed packages: `RuntimeError: The starlette.testclient module requires the httpx2 package`. The installed FastAPI/Starlette are newer than the code was written for, because `requirements.txt` is unpinned. To run these tests, `httpx2` was installed into a scratch folder **outside the repo** and added to `PYTHONPATH` for that one run. Nothing was installed into the project.
- **Not run, because they write into the repo:** `python -m tangerine.pipeline` (rewrites `warehouse/`) and `python -m tangerine.findings` (rewrites `reports/`). So this audit did **not** check that a fresh rebuild from the CSVs reproduces the November warehouse or the current `reports/findings.md`.
- The slowest tests are the "every account × every shock" engine runs (~15 s each). The F10 AUC numbers are **not** covered by any test. Only population anchors (3,315 / 23 / 435 / 1,578 / 234) are pinned (`tests/test_engine.py:129-138`).

---

## 4. Specific checks

### 1. Does the engine contain all money math, with none in the web layer or JavaScript?
**No. The core math is in the engine, but some leaks out.**
- `app/plan.py` computes new money figures from the history and the engine output: means and sums of income, spending, fixed costs and discretionary spending (`app/plan.py:203-213`), `fixed / income_after` (`:249`), `top_avg / avg_out` (`:261`), `avg_disc / D` (`:268`), `cut * D` (`:342`), `monthly_gap = backup_spending - income_after` (`:356`). Its docstring says "no new financial math" but then sums and averages anyway.
- `app/static/app.js`: `(v / 100) * H` and `0.15 * H` (bills hints, `:46`, `:49`), `1 - lean / typ` (`:170`), `saved = g.plan - g.shock` (`:506`).
- `web/dist/assets/index-CsKbgaA1.js`: a full JS re-implementation of the runway formula, shocks and an EI cap (`no shortfall (120+)`, `ne=3159`, `incomeMultiplier:.55` …). Parity tests do not cover it.
- `app/main.py` does no money math. `nearest_accounts` only does ID arithmetic.

### 2. Is the judge oracle independent?
**Mostly yes.** `judge_reference.py` does not import the engine, the pipeline or any SQL. It reads the CSVs with pandas and has its own `runway()` (`:51-59`). Its only repo import is `from tangerine.config import DATA_DIR` (`:23`), which supplies a path and no logic. To make it strictly independent, as TARGET's "independent oracle" wording implies, take the data folder as an argument or environment variable and drop that import.

### 3. Portability to PostgreSQL

| DuckDB construct | Where | PostgreSQL / dbt equivalent | Parity risk |
|---|---|---|---|
| `read_csv(..., types = {...})` | `00_raw/01–08` | Python loader → `COPY raw.x FROM STDIN` (TARGET: CSV → S3 → `raw`); declare column types in the DDL | Low. `month` must stay `text` |
| `read_parquet(...)` | `00_raw/09` | Load transactions with the loader, or keep them out of Postgres (drill-down only) | Low |
| `copy (...) to ... (format parquet)` | `pipeline.py:59-66` | Not needed in Postgres; keep it for DuckDB analysis only | — |
| `create or replace table` | every model | dbt `materialized='table'` (dbt writes the DDL) | — |
| `create or replace macro marts.judge_runway(...)` | `20_marts/01` | a dbt macro (`{% macro judge_runway(...) %}`) or `create function ... language sql immutable` | **High:** see `round` below |
| `round(double, 1)` | macro `01:17` | Postgres has no `round(double precision, int)`; use `round((x)::numeric, 1)` | **High:** numeric rounds half away from zero; DuckDB/Python may differ on .x5 edges. The parity test already tolerates one 0.1 step at ≥ 99.9 % |
| `least(...)` | macro | same | — |
| `median(x)` (aggregate) | `05`, `07`, `09`, `11` | `percentile_cont(0.5) within group (order by x)` | Medium: both interpolate; check results |
| `median(x) over (partition by ...)` (window) | `04_fact_account_month:12` | Not allowed: ordered-set aggregates cannot be window functions. Compute per-account medians in a CTE and join | **High:** rewrite needed |
| `quantile_cont(x, 0.25)` | `05:30`, `07:21` | `percentile_cont(0.25) within group (order by x)` | Medium: the stress runway / F10 depend on it |
| `arg_max(val, key)` | `10_staging/06_stg_cards` | `distinct on (account_id) ... order by account_id, card_rank desc`, or `(array_agg(val order by key desc))[1]` | Low |
| `strftime(date, '%Y-%m')` | `10_staging/07`, `10` | `to_char(date, 'YYYY-MM')` | Low |
| `strptime(text, '%Y-%m-%d')` | `10_staging/09` | `to_date(month || '-01', 'YYYY-MM-DD')` | Low |
| `date + to_months(n)` | `10_staging/07` | `date + make_interval(months => n)` (gives a timestamp; cast `::date`) | Low: month-end behaviour is the same |
| `date_part('year', age(...))` | `10_staging/03` | works as is | — |
| `::double`, `double` type | staging, `11` | `double precision` (or `numeric(14,2)` for money) | Medium if money becomes `numeric` |
| `group by all` | `90_quality/03` | list the columns | — |
| `order by all` | `findings.py:78` | list the columns | — |
| subquery with no alias (`select * from (...) where`) | `90_quality/09` | add an alias (needed before Postgres 16) | — |
| `duckdb_columns()`, `duckdb_tables()` | `findings.py:80-84`, notebook | `information_schema.columns` + `pg_description`, or dbt `docs generate` / `persist_docs` | — |
| `comment on table/column` | marts | supported in Postgres; in dbt use `description:` in `schema.yml` + `persist_docs` | — |
| `filter (where ...)`, `stddev_samp`, `nullif`, `row_number`, `rows between 11 preceding` | many | supported as is | — |
| `{{DATA_DIR}}`, `{{REFERENCE_DATE}}`, `{{LAST_DATA_MONTH}}` placeholders | raw, `03`, `05` | dbt `var('reference_date')` / `var('last_data_month')` (this becomes the `as_of_date` seam) | — |
| `duckdb.connect(...).df()` | `pipeline.py`, `engine.py`, `history.py`, `check_engine.py`, `findings.py` | SQLAlchemy / psycopg behind a repository interface | — |

### 4. Design-spec features (`DESIGN-stress-test-peers-watchlist.md`)

| Feature | Status | Evidence |
|---|---|---|
| Income type (`pension` / `salary` / `cash`) | **Missing** | No `income_type` anywhere. Related flags exist: `is_pensioner`, `pension_income_share`, `cash_income_share` (`05_mart_customer_profile.sql:36-37, 88`). There is no salary rule (transfers > 50 %) |
| Buffer months (`B / S`) | **Exists** | `buffer_months_of_spending` (`05:60`). The real-dip "pre-dip" variant (§6.2) is missing |
| Real dips (`mart_real_dips`) | **Missing** | No gaps-and-islands model. The 2,584-dip evidence is not reproduced anywhere in code or notebooks |
| Dip risk by savings band (`mart_dip_risk`, `overdraft_risk`) | **Missing** | — |
| Heads-up light | **Partly** | `is_balance_sliding` exists (`05:90`). The "soft month" (latest income 55–80 % of I) trigger and the `heads_up` output are missing. The *check-engine light* (`check_engine.py`, F10 zones) is a different, existing signal |
| Locked-in money | **Partly** | `mart_committed_obligations` (standing orders by purpose) exists, but it is not in the engine output, and the "don't double-count the loan" rule is not applied |
| "People like you" peer line | **Missing** | — |
| Watchlist | **Missing** | — |
| Time-split backtest | **Missing** | Depends on `as_of_date` (check 5). F10 is a per-loan, pre-loan test, not a watchlist backtest |
| Goal plan = 2 months for everyone | **Not done** | The engine still uses 3 / 6 months (`config.py:84-91`, `engine.py:308-310`) |
| Backup plan = cut discretionary 30 % | **Exists** | `backup_plan_discretionary_cut` 0.30 (`config.py:92`), `make_plan` (`engine.py:351-394`). "Show locked-in money" is missing |

### 5. Is the `as_of_date` seam implemented?
**No.** No code mentions `as_of_date`. The cut-off is hard-coded: `REFERENCE_DATE = date(2025, 12, 31)` and `LAST_DATA_MONTH = "2025-12"` (`config.py:38-39`), which are pasted into SQL as text (`pipeline.py:39-40`). `months_from_end` is computed over the full history (`04_fact_account_month.sql:11`), so B is always "the last 6 months of all data". The only point-in-time logic is the per-loan pre-loan cut in `07_mart_loan_preloan.sql:13`. The archived `design-decisions.md` (§3) records the plan but not an implementation.

### 6. Secrets, keys or personal data?
**None found.**
- Searched every commit (2) for API keys, passwords, AWS keys (`AKIA…`), Anthropic and Google key formats, GitHub tokens and private-key headers. The only match was random characters inside a base64 PNG in the notebook. There is no `.env` file, and `.gitignore:14-16` ignores `.env*`.
- Data files were never committed. The dataset is anonymized and public (PKDD'99).
- Commit author emails are GitHub `noreply` addresses.
- Minor: `HANDOFF.md:10` and `DATATHON_README.md:35` name a teammate's GitHub repo and team branch names. Not secret, but decide whether a public portfolio repo should keep them (open question).
- Security notes for later, not leaks: Jupyter runs with an empty token (`docker-compose.yml:35`), and the API allows CORS `*` (`app/main.py:66-71`).

### 7. Test coverage of edge cases

| Edge case | Covered? | Where |
|---|---|---|
| Pensioners | Yes (engine note) | `test_engine.py:156` (`test_pensioner_gets_note`). Every account (pensioners included) also runs through the plan builder (`test_app.py:28`). There is no test that the API/plan says "EI doesn't apply" |
| Negative buffer | Yes | `test_engine.py:141` (runway 0, label, overdraft note), plus the anchor of 23 negative buffers (`:135`) |
| Zero income | Partly | `test_engine.py:149` checks one zero-income account for the flag and no NaN/inf. Dormant accounts (S = 0 → `goal_met` branch, `engine.py:316`) are not tested explicitly |
| Unknown account | Yes | engine: `test_engine.py:162`; API 404 + suggestions: `test_app.py:102`; bad input 422/400: `test_app.py:118` |
| Not covered | — | stale accounts (data ends before 2025-12), short history, the F10 AUC / findings numbers, `check_engine` red/amber edges beyond the existing zone test, anything about auth or branch isolation (none exists yet) |

---

## 5. Current → target map

Effort: S = under a day, M = a few days, L = a week or more (learning pace).

### 5.1 Every current component

| Item | Today | Target | Decision | Why | Effort |
|---|---|---|---|---|---|
| Judge formulas (I F S H B P, runway) | SQL macro + `mart_customer_profile` + `engine.runway_formula` | identical numbers, oracle parity | **Keep** (logic) | Anti-goal #1. Move them with no formula change | — |
| `judge_reference.py` oracle | pandas from CSVs; imports `config.DATA_DIR` | independent oracle | **Adapt** | Remove the `config` import (take the path as an argument). *Teams keep the test oracle free of shared code so a bug in shared code can't make both sides wrong in the same way.* | S |
| Parity tests | DuckDB marts vs oracle, 4,500 accounts | same, against Postgres/dbt marts | **Adapt** | Point the `con` fixture at Postgres; keep the tolerances. *The test is the safety net for the whole migration, so it is adapted first and kept green throughout.* | S |
| `engine.py` | pure math + lazy DuckDB load + auto-build | pure package, repository interface, no DB imports | **Adapt** | Add a `ProfileRepository` protocol (`get_profile`, `account_ids`, `recent_months`, `zones`). The engine receives one, with DuckDB and Postgres implementations outside the engine. Remove `ensure_warehouse`. *Separating logic from storage lets the same engine run in the API, Airflow and tests without a database.* | M |
| `Shock`, `PRESETS`, `simulate`, `make_plan`, `context_notes` | in engine | same | **Keep** | Matches TARGET's shocks (EI factor + duration, bills, one-off, combos) | — |
| Goal plan target | 3 / 6 months by income volatility | **2 months for everyone** | **Adapt** | TARGET §3 + design §6.3. Change the config thresholds and summary text. *Changing a target is a product decision; doing it in config keeps it a one-line change.* (See open question 2.) | S |
| `check_engine.py` (F10 light) | reads `mart_default_drivers` via DuckDB | engine helper through the repository | **Adapt** | Same logic; get zones from the repository. *Same reason as the engine: no hidden database calls inside business logic.* | S |
| `history.py` | reads `fact_account_month` via DuckDB | repository method | **Adapt** | Becomes `repo.recent_months(account_id, as_of)`. *The API and the pipeline then read history the same way.* | S |
| `app/plan.py` | look-back + 12-month plan; does averages, ratios, gaps | money math in engine only | **Adapt** | Move the number crunching (averages, shares, gaps) into the engine (e.g. `engine.look_back()`). Keep only wording in the API layer. *Logic in the web layer isn't covered by parity tests and gets duplicated by every new client.* | M |
| `config.py` | paths, thresholds, constants | settings via env (pydantic-settings) + thresholds | **Adapt** | Keep `THRESHOLDS`; move paths and DB URLs to environment settings; add `AI_ENABLED`, `AI_PROVIDER`. *Twelve-factor apps read config from the environment so the same image runs locally and on AWS.* | S |
| `sql/00_raw/*` | DuckDB `read_csv` | Python loaders: CSV → S3 landing → `raw` (`ingest_role`) | **Replace** | `read_csv` is DuckDB-only, and TARGET wants a landing-zone pattern. *Loading is separate from transforming so raw files can be re-loaded and audited.* | M |
| `sql/10_staging/*` | DuckDB SQL tables | dbt staging models (`staging` schema) | **Adapt** | Small dialect fixes (check 3). *dbt adds dependency order, tests and docs that the hand-made runner lacks.* | M |
| `sql/20_marts/*` | DuckDB SQL tables + macro | dbt marts (`marts` schema), judge runway as a dbt macro | **Adapt** | Rewrite the window `median` in `04` and the `round` in the macro. Comments become `schema.yml` descriptions. *Same reason; it is also the analytics-engineer standard TARGET asks for.* | L |
| `sql/90_quality/*` | 10 "return 0 rows" checks | dbt tests (generic + singular) | **Adapt** | Most become `unique` / `not_null` / `relationships`; the identity checks become singular tests (they are already in that shape). *Tests that live next to models run on every `dbt build`.* | S |
| `marts.config_thresholds` | written by `pipeline.py` | dbt seed (`thresholds.csv`) or a var | **Adapt** | Generate the seed from `config.THRESHOLDS` so SQL and Python agree. *Seeds are dbt's normal way to ship small reference tables.* | S |
| `pipeline.py` | runs SQL folders + checks, makes Parquet | loader + `dbt build`, orchestrated by Airflow | **Replace** | Its job is split between the loaders, dbt and the Airflow DAG. Keep a DuckDB copy for notebooks if wanted. *Orchestrators give retries, schedules and history that a script can't.* | M |
| DuckDB warehouse (`warehouse/*.duckdb`) | the only database | Postgres for app + marts; DuckDB allowed for analysis | **Adapt** (narrow its role) | Keep it for notebooks and backtests (TARGET §4); stop serving the app from it. *DuckDB is single-writer and file-based, so it can't serve many users with roles and RLS.* | S |
| `findings.py` | marts → reports, AUC, figures | same numbers, reading from Postgres or DuckDB analysis copy | **Adapt** | Swap `duckdb_columns()` / `order by all`; add golden tests pinning F1–F11 numbers. *Pinning headline numbers in tests is how a team proves a migration changed nothing.* | S |
| `reports/*` (findings, showcase, dictionary, figures) | generated | generated; dictionary from dbt docs | **Keep** (dictionary → **Adapt**) | Findings are the "honest numbers" TARGET wants | S |
| `reports/devpost_writeup.md` | hand-written datathon text | — | **Cut → archive** | Move to `docs/archive/datathon/` | S |
| `notebooks/01_eda.ipynb` | imports `tangerine`, uses DuckDB | analysis notebook (DuckDB allowed) | **Keep** | TARGET allows DuckDB for analysis. Consider stripping outputs to shrink the repo | S |
| `work/discovery_auc.ipynb` | legacy, superseded | — | **Cut → archive** | Its logic is now in `findings.py` (F10) | S |
| `app/main.py` (FastAPI) | 4 GET routes, no auth | FastAPI + Pydantic + SQLAlchemy + Alembic, auth, write paths | **Adapt** | The framework already matches. Restructure into routers, add Pydantic response models, auth dependency, DB session. *Typed response models give automatic, accurate API docs and catch contract breaks.* | M |
| `app/static/*` (plain JS page) | the demo UI | React + TypeScript + Vite | **Replace** | TARGET names React/TS. The page is a single-customer demo with no login or routing. Reuse its wording and chart ideas. *A typed component framework scales to many screens and roles; hand-written DOM code doesn't.* | L |
| `web/dist/**` ("Twin Runway" React build) | built bundle + static JSON, no source | — | **Cut → delete** (unless the source is found) | It can't be changed without source, and it re-implements money math in JS (breaks the engine rule). See open question 1 | S |
| `web/node_modules` | 123 MB, ignored | rebuilt from a new `package.json` | **Cut → delete** | Orphaned from the missing source | S |
| `Dockerfile` | one Python image, code only | separate images: api, web, airflow; pushed to ECR | **Adapt** | Multi-stage api image; new web image (nginx or Vite build). *Small single-purpose images deploy and scale independently.* | S |
| `docker-compose.yml` | pipeline/test/findings/engine/notebook/app over a file DB | postgres, airflow, api, web | **Adapt** | Add postgres, airflow, web; drop the file-DB services; add a Jupyter token. *"One command to run everything" is how a new teammate gets started.* | M |
| `Makefile` | wraps compose | same idea, new targets | **Adapt** | `make up`, `make test`, `make dbt`, `make load` | S |
| `requirements.txt` / `pyproject.toml` | unpinned, mixes app + notebook deps | pinned, split (api / pipeline / dev) | **Adapt** | Pin versions (today's `httpx2` break is the proof). *Pinned dependencies make builds reproducible in CI and on AWS.* | S |
| `.gitignore` | `data/` matches any `data` folder | same intent | **Adapt** | Anchor to `/data/`; add `.terraform/`, `*.tfstate`, `web/dist/` | S |
| `.github/copilot-instructions.md` | datathon rules | — | **Cut → archive** or rewrite | It points to the old layout | S |
| `claude.md` (root) | datathon EDA context; loaded as project instructions | a new CLAUDE.md for the rebuild | **Replace** (archive the old one) | It describes DuckDB as *the* warehouse, which conflicts with TARGET. *Agent instructions that contradict the goal cause drift.* | S |
| `DATATHON_README.md`, `HANDOFF.md`, `project prottotype.md` | datathon docs | — | **Cut → archive** | Move to `docs/archive/datathon/`. Keep the findings summary for the new README | S |
| `README.md` | 2-line target description | real README (how to run, architecture, findings, credits) | **Adapt** | Grows each phase (TARGET §8) | S |
| `Tangerine/` + `data/` CSV copies | two copies of the raw data | one landing location | **Cut** one copy (delete locally) | Keep one source folder; see open question 3 | S |
| `resilience-console-docs/` + `.zip` | duplicate of `docs/` (untracked) | — | **Cut → delete** | Identical to `docs/` (checked with `diff -rq`) | S |
| `90days_what_if_app/` | empty stub | — | **Cut → delete** | Holds no code | S |

### 5.2 Every TARGET item

| Item | Today | Target | Decision | Why | Effort |
|---|---|---|---|---|---|
| Users: advisor / manager / admin | none | 3 roles | **Add** | TARGET §2 | M |
| Branch = `accounts.district_id` | `dim_account.branch_district_id` exists | branch assignments per advisor | **Add** (`app.user_branch`) | The data side is ready | S |
| Row-level security by branch | none | RLS in Postgres | **Add** | Anti-goal #5. Policies on marts views by `current_setting('app.user_id')`; `app_role` must not own the tables | M |
| Stress test (judge runway + shocks) | engine + API | same, behind auth | **Keep** | — | — |
| Plans (goal 2 months, backup −30 %) | goal 3/6 months, backup −30 % | 2 months, −30 %, show locked-in | **Adapt** | see 5.1 | S |
| Income type | missing | `pension`/`salary`/`cash` | **Add** (dbt column) | design §6.1 | S |
| Buffer months | exists | same | **Keep** | — | — |
| Overdraft risk by savings band (cash earners only) | missing | `mart_real_dips` + `mart_dip_risk` | **Add** | design §6.3 / §6.7. The 2,584-dip evidence must be re-derived and pinned in tests | M |
| Heads-up light | partly (balance slide) | soft-month OR slide | **Add** (finish) | — | S |
| "People like you" peer line | missing | engine + mart | **Add** | design §6.4 | M |
| Watchlist | missing | advisor branch list, manager all branches | **Add** | design §6.5, under RLS | M |
| Time-split backtest | missing | backtest + drift alarm | **Add** | needs `as_of_date` | M |
| `as_of_date` seam | missing | threaded through marts and engine | **Add** | dbt var + repository parameter | M |
| Case notes + actions (CRUD) | none | `app` schema, Alembic | **Add** | — | M |
| Audit log | none | who changed what | **Add** | trigger-based or app-level table in `app` | S |
| Login / JWT / hashed passwords | none | FastAPI auth | **Add** | — | M |
| AI copilot (4 features, `AI_ENABLED` default off) | none | provider interface, Gemini first | **Add** | The AI only calls engine tools and never outputs money it didn't get from the engine; a human approves every draft | L |
| Monthly refresh pipeline + quality + re-learning + backtest + drift alarm | manual `pipeline.py` | Airflow DAG | **Add** | — | L |
| PostgreSQL (local Docker → RDS) | none | primary DB | **Add** | — | M |
| Schemas `raw`/`staging`/`marts`/`app` | `raw`/`staging`/`marts` in DuckDB | same names in Postgres + `app` | **Adapt** | Names already match | S |
| dbt (dbt-postgres) with tests and docs | plain SQL runner | dbt project | **Adapt** | see 5.1 | L |
| Loaders CSV → S3 → raw | none | Python loaders | **Add** | local MinIO or a local folder first, S3 in the AWS phase | M |
| Airflow (Docker) | none | monthly DAG | **Add** | — | M |
| Analysis with DuckDB in notebooks | exists | allowed | **Keep** | — | — |
| FastAPI + Pydantic + SQLAlchemy + Alembic | FastAPI only | full stack | **Adapt** | — | M |
| React + TS + Vite | none usable | frontend | **Add** | — | L |
| Docker Compose: postgres, airflow, api, web | compose with other services | these 4 | **Adapt** | — | M |
| DB roles `ingest_role`, `transform_role`, `app_role`, `analyst_ro` | none | least privilege | **Add** | — | S |
| Indexes justified with `EXPLAIN ANALYZE` | none | documented | **Add** | e.g. `(branch_district_id)`, `(account_id, month)` | S |
| Backups + PITR + tested restore | none | RDS + runbook | **Add** | — | S |
| Monitoring (slow-query log, CloudWatch alarms) | none | — | **Add** | — | S |
| Secrets in env / Secrets Manager | no secrets yet; `.env` ignored | same | **Keep** + add `.env.example` | — | S |
| AWS: RDS, ECS Express (Fargate), ECR, S3, Secrets Manager, CloudWatch | none | deployed | **Add** | — | L |
| Terraform (one `terraform destroy`) | none | IaC | **Add** | — | L |
| GitHub Actions: lint, tests, dbt tests, build, deploy | none | CI/CD | **Add** | Start with lint + tests on the current code in phase 0 | M |

---

## 6. Docs vs code drift

| Doc says | Code says |
|---|---|
| `FILE-MANIFEST.md`: `repo.py`, `data/raw/`, `web/app.py` (Flask), `sql/00_raw/00_raw_*.sql`, `.env.example`, `flask`/`gunicorn` in requirements | None of these exist. The real layout is `app/main.py` (FastAPI), `sql/00_raw/01_raw_*.sql`, data in `data/` + `Tangerine/data/`, no `.env.example`, FastAPI/uvicorn in requirements |
| `FILE-MANIFEST.md` §1: "`engine.py` never imports duckdb. It receives a repo." | The engine imports `tangerine.pipeline` (duckdb) inside functions (`engine.py:113,128`) and can build the warehouse itself. There is no repo object |
| `FILE-MANIFEST.md` §1 rule 3 and `DESIGN` §4: "No financial arithmetic outside `engine.py`… not in JavaScript" | `app/plan.py`, `app/static/app.js` and the `web/dist` bundle all compute money figures (check 1) |
| `CLAUDE-app-build.md`: Flask app, no npm build | FastAPI + static JS. There is also an npm-built React bundle in `web/dist` |
| `DESIGN-stress-test-peers-watchlist.md`: "Same DuckDB → engine → Flask stack", "after `22_mart_customer_profile`", "use the existing `as_of_date` seam" | The app is FastAPI; the profile model is `05_mart_customer_profile.sql`; `as_of_date` does not exist |
| `design-decisions.md` §3: "Thread `as_of_date` through the profile queries" | Not implemented |
| `claude.md` §2: raw files at `Tangerine/data/`, run with `python -m tangerine.pipeline` | `config.py:19-22` prefers `data/` and falls back to `Tangerine/data/` |
| `claude.md` §6 F2: pre-loan buffer 1.86 vs 2.03 months | `reports/findings.md`: 1.84 (defaulters) vs 2.01 (non-defaulters) |
| `HANDOFF.md`: app has "4 twist cards", "Full suite 62/62", "Raw CSVs are tracked in `data/`", repo is a teammate's GitHub repo on branch `Jason` | `APP_PRESETS = ["no_shock", "job_loss_ei55"]` (`app/main.py:36`); 64 tests; `data/` is gitignored (`.gitignore:9`); this repo is a separate one on `main` |
| `README.md` (root): "PostgreSQL + dbt + Airflow data platform, FastAPI + React, deployed on AWS with Terraform" | Describes the target; none of it exists yet |
| `pyproject.toml`: "90-day resilience plan app" | The app builds a 6-month look-back + 12-month plan (`HORIZON_MONTHS = 12`) |
| `.github/copilot-instructions.md`: raw CSVs in `Tangerine/data/` | see the `claude.md` row |
| `app/plan.py` docstring: "No new financial math lives here" | It averages and divides money columns (`:203-213`, `:249`, `:356`) |
| `docs/README.md`: `DESIGN-…md` is "still the feature spec for the engine" | None of its new features are built (check 4) |

---

## 7. Risks and mitigations

| # | Risk | Why it matters | Mitigation |
|---|---|---|---|
| 1 | **Parity breaks in the Postgres port** (`round` on double, window `median`, `percentile_cont` vs `quantile_cont`, `numeric` vs `double`) | Anti-goal #1 | Port with parity tests running against Postgres from the first dbt model. Keep money as `double precision` until parity is green, then decide on `numeric`. Use one judge-runway macro. Keep DuckDB as a second reference during the move |
| 2 | **Findings numbers drift silently** (AUC 0.752 / 0.639, 27/27, quartile rates) | They are the "honest numbers" story, and no test pins them today | Phase 0: add golden tests that pin F1–F11 + F10 AUC from the current warehouse before anything moves |
| 3 | **Goal-plan change vs "logic must not change"** | TARGET says both; changing the target alters plan outputs | Confirm (open question 2). Do it as a config change with its own commit and tests |
| 4 | **Real-dip evidence not reproducible** (2,584 dips, band rates) | Peer line, dip risk and the pitch depend on numbers that exist only in an archived doc | Build `mart_real_dips` first and compare with the doc. If the numbers differ, the code wins and the doc gets corrected |
| 5 | **RLS gives false safety** (table owner bypasses RLS, connection pooling leaks `app.user_id`, the API uses a superuser) | Anti-goal #5 | `app_role` doesn't own tables; `FORCE ROW LEVEL SECURITY`; set the user per transaction (`SET LOCAL`); add an API test where advisor A requests a branch-B customer and gets 404 |
| 6 | **AI produces a dollar figure** | Anti-goal #2 | The copilot sees engine tool results only. Post-check every draft: every number must appear in the tool output, or the draft is blocked. Tests with `AI_ENABLED=false` hide every AI route |
| 7 | **Scope too large** (Airflow + AWS + React + AI + DBA) | Anti-goal #6 | Strict phases that each end runnable (section 8). AI and AWS come last. Airflow can start as one DAG wrapping the same commands |
| 8 | **AWS cost** (RDS + Fargate + ALB running for weeks) | TARGET §7 | Terraform with `destroy`; smallest RDS class; deploy only for demos; AWS Budgets alarm; decide the cloud pipeline runner without MWAA |
| 9 | **Environment drift** (Python 3.14 locally vs 3.12 in Docker; unpinned deps already broke `test_app`) | Hard-to-explain CI failures | Pin versions and one Python version; CI runs in the same image |
| 10 | **The fresh-clone rebuild has not been verified recently** | The warehouse is from Nov 8; two CSV copies differ in line endings | Phase 0: rebuild into a temporary folder (`TANGERINE_WAREHOUSE_DIR`), then run the parity + golden tests |
| 11 | **Laptop resources** (Airflow + Postgres + api + web in Compose) | Slow local loop | Light Airflow setup (LocalExecutor, one scheduler); Compose profiles so Airflow is optional |

---

## 8. Proposed phase order

Each phase ends with tests passing, the README updated and something runnable (TARGET §8).

| Phase | Goal | Ends with (runnable + testable) | Size |
|---|---|---|---|
| **0. Baseline and hygiene** | Pin deps; fix `.gitignore`; archive the datathon docs (`claude.md`, `HANDOFF.md`, `DATATHON_README.md`, `project prottotype.md`, devpost write-up, `work/`); delete duplicates (`resilience-console-docs*`, the second CSV copy, `90days_what_if_app/`, `web/dist`, `web/node_modules`); **golden tests for F1–F11**; fresh rebuild check; GitHub Actions running lint + the current pytest | Today's app and tests green in CI; findings pinned | S |
| **1. Engine purity** | Repository interface (DuckDB implementation for now); move `app/plan.py` and JS money math into the engine; oracle drops its `config` import; `as_of_date` parameter in the repository + SQL vars; goal plan → 2 months (if approved) | Same API, same parity; engine tests run with a fake in-memory repo, no database | M |
| **2. Postgres + dbt** | Compose Postgres; Python loader → `raw`; dbt staging + marts + tests + docs; seeds for thresholds; DB roles (`ingest_role`, `transform_role`, `analyst_ro`); Postgres implementation of the repository | `dbt build` green; parity tests pass **against Postgres** for all 4,500 accounts; the app can switch between DuckDB and Postgres by config | L |
| **3. Design-spec features** | `income_type`, `mart_real_dips`, `mart_dip_risk`, heads-up, locked-in, peer line, watchlist query, backtest using `as_of_date`; findings F13–F16 | New engine fields with tests; F13–F16 pinned; evidence numbers compared with the archived doc | M–L |
| **4. Backend for real users** | FastAPI routers + Pydantic models; SQLAlchemy + Alembic for `app` (users, roles, branch assignments, case notes, actions, audit log); JWT auth; `app_role` + RLS; watchlist and briefing endpoints | API tests including the cross-branch denial test; OpenAPI docs; audit rows written on every edit | L |
| **5. React frontend** | Vite + TS: login, watchlist, customer page (stress test, plan, peer line), case notes, manager view, admin users | `docker compose up` gives a usable console; component tests + one end-to-end smoke test | L |
| **6. Orchestration** | Airflow monthly DAG: load → dbt build/test → risk-table re-learning → backtest → drift alarm | DAG runs end-to-end locally; a failing quality test stops the run | M |
| **7. AI copilot** | Provider interface (Gemini first); 4 features behind `AI_ENABLED` (default off); human approval; number check against tool output | Full test suite green with AI off; AI tests use a fake provider | M |
| **8. AWS + IaC + CD** | Terraform: RDS (backups, PITR), ECR, ECS Express (api, web), S3 landing, Secrets Manager, CloudWatch alarms + slow-query log; GitHub Actions build → push → deploy | `terraform apply` → working URL; `terraform destroy` → nothing left running | L |
| **9. DBA evidence** | `EXPLAIN ANALYZE` notes for indexes; restore drill runbook; monitoring docs | Documented, repeatable restore test | S |

Phases 2–4 can partly overlap once phase 1's repository interface is in. Phase 3 can run on DuckDB if Postgres is slow to land, because the features live in models and the engine either way.

---

## 9. Open questions for Jason

1. **`web/dist` "Twin Runway" React app:** where is its source (no `src/` or `package.json`; only the build and `node_modules`)? Who built it, and should anything from it be kept? It re-implements the runway in JS and adds an **EI monthly cap of $3,159**, which the engine doesn't have. Should the engine get an EI cap?
2. **Goal plan target:** TARGET §3 says "logic must not change" but also "save to **2 months** of spending". The engine uses 3 months (steady) / 6 months (volatile). Confirm switching to 2 months (with 3 as the next milestone, per design §6.3).
3. **Raw data:** which copy is canonical, `data/` or `Tangerine/data/`? Their byte sizes differ; for `loans.csv` only the line endings differ. How should a person cloning the public repo get the data (download script, link to the PKDD'99 source, or commit the small CSVs)?
4. **Real-dip evidence:** the numbers in `DESIGN-…md` §2 (2,584 dips, band rates) are not in any code or notebook here. Is there a notebook somewhere else, or should they be re-derived from scratch?
5. **Check-engine light (F10 zones) vs heads-up light:** TARGET lists the heads-up light from the design spec. Should the existing F10 red/amber/green light stay as well, be merged into it, or be dropped from the product?
6. **Transactions in Postgres:** load all 1.06 M rows into `raw` (drill-downs), or leave transactions out of the operational DB and keep them in DuckDB/Parquet only?
7. **Old docs with team details:** `HANDOFF.md` and `DATATHON_README.md` name a teammate's GitHub repo and team branches. Keep them as credits in the archive, or remove the details from the public repo?
8. **`claude.md` at the root** is still loaded as project instructions and describes DuckDB as the warehouse. OK to archive it and write a new CLAUDE.md pointing to TARGET in phase 0?
9. **Deletes in phase 0:** confirm deleting `resilience-console-docs/` + `.zip`, `90days_what_if_app/`, `web/dist`, `web/node_modules`, and one of the two CSV copies.
10. **Python version:** standardise on 3.12 (Dockerfile) or 3.13/3.14 (your machine)? Pandas 3 and DuckDB 2 are installed locally; the code was written against pandas 2 / DuckDB 1.x.
11. **Seed users and branches:** 77 districts = 77 branches. How many demo advisors and managers, and which branches should each advisor get?
12. **Pipeline in the cloud:** TARGET leaves this open (MWAA is expensive). Is "Airflow locally, an ECS scheduled task in AWS" acceptable, or does Airflow itself need to run in the cloud for the portfolio?
13. **Money type in Postgres:** keep `double precision` (matches today's parity) or move to `numeric(14,2)` (the usual banking choice, but it may move some runways by one 0.1 step)?
