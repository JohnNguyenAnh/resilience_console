# FILE-MANIFEST.md — Tangerine Resilience Engine

**Authoritative structure.** Every file in the repo, what it contains, its exact signatures, and its import rules. `CLAUDE.md` says *what to build and why*; `CLAUDE-app-build.md` covers the delivery layer; **this file says where everything goes**. If any of the three disagree about a file's name, location or contents, this file wins — but say so rather than silently picking one.

Do not invent files not listed here. Do not move logic between layers.

---

## 1. Import rules (enforced)

```
config.py           imports nothing from tangerine
repo.py             imports config
engine.py           imports config, repo (for typing only)
judge_reference.py  imports config + pandas ONLY — never repo, never engine
pipeline.py         imports config, duckdb
findings.py         imports config, duckdb, engine
web/app.py          imports config, repo, engine
                    nothing imports web
```

Three rules that matter more than the rest:

1. **`engine.py` never imports duckdb.** It receives a repo. That is what lets the Snowflake backend drop in later and what makes the engine testable without a warehouse.
2. **`judge_reference.py` is the test oracle and must stay independent.** It recomputes the judges' formulas from the raw CSVs with pandas alone. If it imports anything of ours, it stops being an independent check and the parity test becomes circular.
3. **No financial arithmetic outside `engine.py`.** Not in Flask, not in JavaScript, not in a notebook. If a dollar figure is computed anywhere else, the parity tests do not cover it.

---

## 2. Root files

| File | Contents |
|---|---|
| `CLAUDE.md` | Data-side build instructions, phases P0–P7 |
| `CLAUDE-app-build.md` | Delivery layer, phases A0–A7 |
| `FILE-MANIFEST.md` | This file |
| `README.md` | How to run, architecture diagram, data lineage, findings summary, credits. Written in P7 |
| `requirements.txt` | `duckdb>=1.1`, `pandas>=2.2`, `numpy>=1.26`, `pyarrow>=15`, `matplotlib>=3.8`, `jupyterlab>=4`, `pytest>=8`, `flask>=3.0`, `gunicorn>=21` |
| `Dockerfile` | python:3.12-slim, install requirements, copy src/sql/tests, `PYTHONPATH=/app/src` |
| `docker-compose.yml` | services `pipeline`, `test`, `findings`, `notebook`, `app` |
| `Makefile` | `build`, `pipeline`, `test`, `findings`, `notebook`, `app`, `all`, `clean` |
| `.gitignore` | `warehouse/`, `data/raw/transactions.csv`, `data/raw/*.parquet`, `__pycache__/`, `.ipynb_checkpoints/`, `.pytest_cache/`, `.env` |
| `.dockerignore` | `warehouse/`, `data/`, `notebooks/`, `.git/`, `reports/` |
| `.env.example` | `TANGERINE_BACKEND=duckdb`, plus commented Snowflake vars. Committed. Never commit `.env` |

---

## 3. `data/raw/` — read-only inputs

The nine official CSVs plus the official brief. Nothing writes here except `pipeline.py`, which writes `transactions.parquet` once.

| File | Rows | Notes |
|---|--:|---|
| `README.md` | — | The official Tangerine brief. **Source of truth.** If it conflicts with our docs, it wins |
| `monthly_summary.csv` | 185,326 | Primary metrics table. `month` is `YYYY-MM` text |
| `transactions.csv` | 1,056,320 | ~100 MB, gitignored. Converted to Parquet |
| `accounts.csv` | 4,500 | |
| `clients.csv` | 5,369 | |
| `dispositions.csv` | 5,369 | |
| `cards.csv` | 892 | |
| `loans.csv` | 682 | |
| `standing_orders.csv` | 6,471 | |
| `districts.csv` | 77 | |
| `transactions.parquet` | — | Generated. Gitignored |

---

## 4. `sql/` — one model per file

**Filename numbering encodes execution order**, and `pipeline.py` runs each directory in filename order. A model that depends on another must sort after it. Every file starts with a comment giving its grain and sources, and uses `CREATE OR REPLACE TABLE`.

### `sql/00_raw/` → schema `raw`
One file per CSV, no transformations. Explicit types where they matter: `month` VARCHAR, `partner_bank` VARCHAR, dates as DATE.

```
00_raw_accounts.sql          00_raw_loans.sql
00_raw_cards.sql             00_raw_monthly_summary.sql
00_raw_clients.sql           00_raw_standing_orders.sql
00_raw_dispositions.sql      00_raw_transactions.sql   ← reads the Parquet
00_raw_districts.sql
```

### `sql/10_staging/` → schema `staging`

| File | Creates | Grain | Key additions |
|---|---|---|---|
| `10_stg_monthly_summary.sql` | `stg_monthly_summary` | account × month | `month_date` DATE, `fixed_costs`, `discretionary` (= cash_withdrawals_genuine + card_withdrawals + transfers_out_other), `net_flow` |
| `10_stg_accounts.sql` | `stg_accounts` | account | types only |
| `10_stg_clients.sql` | `stg_clients` | client | `age` at `REFERENCE_DATE` |
| `10_stg_dispositions.sql` | `stg_dispositions` | disposition | types only |
| `10_stg_districts.sql` | `stg_districts` | district | NULLs preserved for district 69 |
| `10_stg_loans.sql` | `stg_loans` | loan (one per account) | `is_running` (status IN C,D), `loan_end`, `start_month` VARCHAR |
| `10_stg_standing_orders.sql` | `stg_standing_orders` | order | blank `purpose` → `'other'` |
| `10_stg_transactions.sql` | `stg_transactions` | transaction | `date` DATE, `month` VARCHAR |
| `11_stg_account_owner.sql` | `stg_account_owner` | **account** | owner's client_id, gender, age. Sorts after dispositions and clients |
| `11_stg_cards.sql` | `stg_cards` | **account** | joined via disposition; best card per account, gold > classic > junior |

### `sql/20_marts/` → schema `marts`

| File | Creates | Grain | Sources |
|---|---|---|---|
| `20_config_thresholds.sql` | `config_thresholds` | one row per threshold | literal values mirroring `config.py` |
| `20_dim_district.sql` | `dim_district` | district | `stg_districts` |
| `20_fact_account_month.sql` | `fact_account_month` | account × month | `stg_monthly_summary` + account median income for `is_lean_month` |
| `21_dim_account.sql` | `dim_account` | account | `stg_accounts`, `stg_account_owner`, `stg_cards`, `stg_loans`, `dim_district`, disposition counts |
| `22_mart_customer_profile.sql` | `mart_customer_profile` | **account (4,500 rows)** | `fact_account_month`, `dim_account`, `stg_loans`, `config_thresholds` |
| `23_mart_loan_preloan.sql` | `mart_loan_preloan` | loan (682) | `fact_account_month` filtered to `month < start_month`, `stg_loans` |
| `24_mart_default_drivers.sql` | `mart_default_drivers` | quartile × feature | `mart_loan_preloan` |
| `24_mart_balance_slide.sql` | `mart_balance_slide` | account × k (1–12) | `fact_account_month`, defaulted accounts |
| `25_mart_findings.sql` | `mart_findings` | one row per headline number | the marts above |

**`mart_customer_profile` is the single table the engine reads.** Its columns, exactly:

```
account_id
I, F, S, H, B, P, D            -- judge numbers + median discretionary
I_p25                          -- PERCENTILE_CONT(0.25) of money_in, for stress_runway
n_months, first_month, last_month
age, gender, district_id, district_name, region
has_card, card_type, n_users
has_loan, loan_status, loan_amount, monthly_payment, loan_start, loan_end, defaulted
income_cv                      -- stddev_samp/avg of money_in; NULL if avg = 0
lean_month_share, pension_share, cash_share
ever_negative, neg_days_total, balance_slide
flag_volatile, flag_pensioner, flag_overdraft_history, flag_balance_slide,
flag_loan_in_debt, flag_short_history, flag_stale,
flag_negative_buffer, flag_zero_income     -- all BOOLEAN, never NULL
```

Use ANSI `PERCENTILE_CONT(0.25) WITHIN GROUP (ORDER BY money_in)`, not DuckDB's `quantile_cont` — the ANSI form is verified to work in DuckDB and is also Snowflake's syntax.

### `sql/90_quality/` → each query returns violating rows; **pass = 0 rows**

```
90_identity_money_in.sql        parts sum to money_in (abs diff > 0.01)
90_identity_money_out.sql       parts sum to money_out
90_dup_account_month.sql        duplicate (account_id, month)
90_orphan_accounts.sql          accounts with no monthly_summary rows
90_orphan_loans.sql             loans whose account is missing
90_one_owner_per_account.sql    accounts with ≠ 1 owner
90_profile_rowcount.sql         mart_customer_profile ≠ 4,500 rows
90_profile_nulls.sql            NULL in I, S, F, H, B, P or any flag
90_loan_amount_identity.sql     amount ≠ duration × payment (abs diff > 1)
90_raw_rowcounts.sql            raw row counts ≠ the expected numbers in §3
```

---

## 5. `src/tangerine/`

### `__init__.py`
Empty, or `__version__` only.

### `config.py` — constants and paths, no logic
```python
PROJECT_ROOT: Path          # resolved from __file__, never hardcoded
DATA_RAW: Path              # PROJECT_ROOT / "data" / "raw"
WAREHOUSE_PATH: Path        # PROJECT_ROOT / "warehouse" / "tangerine.duckdb"
SQL_DIR: Path
REPORTS_DIR: Path
FIGURES_DIR: Path

REFERENCE_DATE: date        # date(2025, 12, 31)
RUNWAY_CAP_MONTHS: float    # 120.0
SIM_HORIZON_MONTHS: int     # 24

EI_DEFAULT_FACTOR: float    # 0.55
EI_DEFAULT_MONTHS: int      # 6
BILLS_SHOCK_DEFAULT: float  # 0.15

# thresholds — must match marts.config_thresholds exactly
VOLATILE_CV: float          # 0.45
PENSIONER_SHARE: float      # 0.30
BALANCE_SLIDE: float        # 0.50
SHORT_HISTORY_MONTHS: int   # 18
LEAN_MONTH_FACTOR: float    # 0.55

# plan
TARGET_MONTHS_DEFAULT: int  # 3
TARGET_MONTHS_VOLATILE: int # 6
BACKUP_CUT_PCT: float       # 0.30

# severity bands for runway, in months
SEVERITY_BANDS: list[tuple[float, str]]
# None or >= 12 -> "ok"; 6–12 -> "warning"; 3–6 -> "serious"; < 3 -> "critical"
```

### `repo.py` — data access, the Snowflake seam
```python
class UnknownAccount(KeyError): ...

class ProfileRepo(Protocol):
    def get_profile(self, account_id: int) -> dict: ...
    def all_account_ids(self) -> list[int]: ...
    def get_monthly(self, account_id: int) -> pd.DataFrame: ...

class DuckDBRepo:
    def __init__(self, path: Path = config.WAREHOUSE_PATH,
                 read_only: bool = True) -> None:
        """Opens read-only and loads all profiles into a dict at init.
        Raises RuntimeError if the file or mart is missing, or rowcount != 4500."""
    # attributes: _con, _profiles: dict[int, dict]

def get_repo(backend: str | None = None) -> ProfileRepo:
    """backend from arg, else TANGERINE_BACKEND env, else 'duckdb'.
    The snowflake branch imports repo_snowflake lazily so the dependency
    is optional and the module need not exist."""
```
Every repo **lowercases result column names** before returning — Snowflake upper-cases unquoted identifiers, DuckDB preserves lowercase.

### `engine.py` — all financial logic
```python
@dataclass(frozen=True)
class Shock:
    income_factor: float = 1.0
    duration_months: int | None = None      # None = applies forever (judge formula)
    income_after_months: float = 0.0        # factor once duration expires
    bills_increase_pct: float = 0.0         # applied to H
    one_off_cost: float = 0.0
    one_off_months_of_spending: float = 0.0

PRESETS: dict[str, Shock]
# job_loss_ei55, ei55_6_months, bills_up_15, furnace_1_month, job_loss_plus_bills

@dataclass
class RunwayResult:
    months: float | None        # None = no shortfall. NEVER inf
    label: str                  # "5.0 months" | "No shortfall" | "Already overdrawn"
    severity: str               # ok | warning | serious | critical
    income: float
    spending: float
    gap: float
    buffer_left: float
    runs_out_on: str | None     # "YYYY-MM"

@dataclass
class Plan:
    goal: dict
    backup: dict

def one_off_total(profile: dict, shock: Shock) -> float
def income_after(profile: dict, shock: Shock) -> float
def spending_after(profile: dict, shock: Shock) -> float
def severity_for(months: float | None) -> str

def judge_runway(profile: dict, shock: Shock) -> RunwayResult
    """The official formula, exactly. Never changes."""

def stress_runway(profile: dict, shock: Shock) -> RunwayResult
    """Same shape, but income = I_p25 instead of I. Our check-engine number."""

def simulate(profile: dict, shock: Shock,
             horizon: int = config.SIM_HORIZON_MONTHS) -> list[dict]
    """One dict per month: month_idx, month, baseline_balance, shocked_balance.
    Honours duration_months: income_factor for N months, then income_after_months."""

def derive_flags(profile: dict) -> list[dict]
    """[{code, label, severity, detail}] from the flag_* columns."""

def derive_notes(profile: dict, shock: Shock) -> list[str]
    """Context strings: pensioner, loan end date, status D, short/stale history."""

def make_plan(profile: dict, shock: Shock, shocked: RunwayResult) -> Plan

def run(account_id: int, shock: Shock,
        repo: ProfileRepo | None = None) -> dict
    """The single public entry point. Returns the JSON-serialisable dict
    specified in CLAUDE-app-build.md §5. Raises UnknownAccount."""
```

Guarantees `run()` must satisfy: no `inf`, no `NaN`, no numpy scalars (cast to `float`/`int`), money at 2 dp, runway at 1 dp, and the same input always gives the same output.

### `judge_reference.py` — the independent test oracle
```python
def judge_metrics() -> pd.DataFrame
    """Reads data/raw/monthly_summary.csv and loans.csv with pandas only.
    Returns index=account_id, columns I, F, S, H, B, P. No SQL, no repo, no engine."""

def reference_runway(I: float, S: float, H: float, B: float,
                     income_factor: float = 1.0,
                     bills_increase_pct: float = 0.0,
                     one_off: float = 0.0) -> float | None
    """The formula re-derived from the brief. Deliberately duplicates engine
    logic — that duplication is the test."""
```

### `pipeline.py` — build the warehouse
```python
def ensure_parquet() -> Path
    """Convert transactions.csv → parquet if absent. Idempotent."""

def run_sql_dir(con, directory: Path) -> list[str]
    """Execute every .sql in filename order. Returns filenames run."""

def run_quality(con) -> list[tuple[str, int]]
    """Run sql/90_quality. Returns [(filename, violating_rows)]."""

def build(rebuild: bool = False) -> None
    """ensure_parquet → 00_raw → 10_staging → 20_marts → quality.
    Raises QualityCheckFailed naming the file and row count on any failure."""

def main() -> None   # python -m tangerine.pipeline
```
Print one line per SQL file with elapsed time, and a quality summary table at the end.

### `findings.py` — the numbers and charts for the pitch
```python
def f1_preloan_overdraft(con) -> dict      # expect 27 of 27
def f2_volatility_vs_buffer(con) -> dict   # expect 22.8% vs 4.1%
def f3_payment_burden(con) -> dict         # expect 19.9% vs 4.1%
def f4_balance_slide(con) -> dict          # expect 65/58/43/24
def f5_ei_population(con) -> dict          # expect 454 under 3mo, 1,587 under 6
def f6_lean_months(con) -> dict            # expect 19%
def f7_pensioners(con) -> dict             # expect 740
def f8_card_holders(con) -> dict
def f9_regions(con) -> dict
def f10_backtest(con, cutoff: str = "2025-06") -> dict
    """Flags computed from months <= cutoff; outcome = overdraft after cutoff."""
def f11_stress_vs_judge(con) -> dict
    """Which runway separates defaulters better. Rank-based AUC, no sklearn."""
def f12_committed_obligations(con) -> dict  # standing orders as a share of I

def pick_showcase(con) -> list[dict]
    """Five rehearsal accounts: pensioner, volatile cash earner,
    defaulter with a visible slide, comfortable saver, negative buffer."""

def write_findings_md(results: list[dict], path: Path) -> None
def write_showcase_md(accounts: list[dict], path: Path) -> None
def chart_default_by_volatility(con, out: Path) -> None
def chart_balance_slide(con, out: Path) -> None
def chart_ei_runway_distribution(con, out: Path) -> None
def main() -> None   # python -m tangerine.findings
```
Every finding dict carries `{id, headline, value, n, source_table, caveat}`. **`n` is never omitted** — 76 defaults is a small sample and every rate must show its denominator.

### `web/app.py` — Flask
```python
app: Flask

def create_app() -> Flask        # also usable as a factory for tests
def check_warehouse_or_die() -> None
    """At boot: file exists, mart present, 4,500 rows. Else sys.exit with a message."""

def validate_shock(payload: dict) -> Shock
    """Raises BadRequest(400) naming the offending field.
    Bounds: income_factor 0–2, duration_months 0–120, bills_increase_pct 0–2,
    one_off_cost >= 0, one_off_months_of_spending 0–12."""

@app.get("/")              -> render index.html
@app.get("/api/health")    -> {ok, accounts, warehouse_built_at}
@app.get("/api/random")    -> {account_id}
@app.get("/api/presets")   -> PRESETS serialised
@app.get("/api/showcase")  -> the five rehearsal accounts
@app.post("/api/run")      -> engine.run(...)

@app.errorhandler(UnknownAccount)  -> 404 {"error": "No account 99999"}
@app.errorhandler(BadRequest)      -> 400 {"error": "...", "field": "..."}
```
One module-level repo, opened read-only at startup. One request log line per call: timestamp, account_id, shock, runway, elapsed ms, to stdout.

### `web/templates/index.html`
Single page. Semantic regions in this order: `header` (account heading + meta), `#banners`, `#flags`, `#statement` (the ruled two-column table), `#runway` (the 88px total), `#chart` + table toggle, `#plans`. Sidebar `<aside>` holds every control. No inline styles, no inline event handlers.

### `web/static/app.css`
The token block from `CLAUDE-app-build.md` §7 at the top, then layout, then components. Light and dark both defined. `font-variant-numeric: tabular-nums` on every numeric class.

### `web/static/app.js`
```js
const state = { accountId, shock, presets, chart }

async function loadPresets()
async function fetchRun()                 // POST /api/run, debounced caller
async function randomAccount()

function render(data)                     // calls the five renderers below
function renderCustomer(data)
function renderFlags(data)
function renderBanners(data)              // the §10 edge cases
function renderStatement(data)            // the ruled rows + runway total
function renderPlans(data)

function initChart()                      // one Chart.js instance, created once
function updateChart(simulation, shock)   // replace data, call update() — never recreate
function renderTable(simulation)

function bindControls()
function applyPreset(name)
function reset()

function fmtMoney(n)                      // "$8,873" — no cents above 1000
function fmtRunway(n, label)
function debounce(fn, ms)
```
No business logic. If a function here computes a dollar figure, it is in the wrong file.

### `web/static/vendor/`
Vendored `chart.js`, the annotation plugin, and the IBM Plex Sans woff2 files. **Do not use a CDN** — the demo must work with Wi-Fi off.

---

## 6. `tests/`

| File | Contents |
|---|---|
| `conftest.py` | Fixtures: `con` (read-only DuckDB), `repo`, `profiles` (all 4,500), `oracle` (`judge_reference.judge_metrics()`, session-scoped — it parses CSVs and is slow) |
| `test_quality.py` | Every file in `sql/90_quality` returns 0 rows. Parametrised over the directory so new checks are picked up automatically |
| `test_judge_parity.py` | For all 4,500 accounts, mart I/F/S/H/P/B match the oracle within 0.01 |
| `test_engine.py` | All accounts × all `PRESETS` + 3 seeded random shocks: no exception, no NaN/inf, judge runway matches the oracle to 1 dp. Edge-case fixtures for B ≤ 0, I = 0, pensioner notes, `UnknownAccount`. `run()` under 50 ms warm |
| `test_api.py` | Flask test client: health, random, presets, showcase, a valid run, unknown account → 404, each malformed shock field → 400 with the field named |
| `test_imports.py` | Asserts `judge_reference` imports neither `engine` nor `repo`, and `engine` does not import `duckdb`. Parse the source with `ast`; do not rely on inspection |

Population anchors (investigate before proceeding if yours differ): baseline — 23 accounts at runway 0, 3,315 no-shortfall. EI 55% — 23 at 0, 431 in (0,3), 1,133–1,142 in [3,6), 234 no-shortfall.

---

## 7. Other directories

| Path | Contents |
|---|---|
| `notebooks/01_eda.ipynb` | Narrative EDA. **Imports from `tangerine`** — never re-implements a calculation. Figures saved to `reports/figures/` |
| `reports/findings.md` | Generated by `findings.py`. Do not hand-edit |
| `reports/showcase.md` | Generated. The five rehearsal accounts with their numbers |
| `reports/figures/*.png` | Generated |
| `docs/SNOWFLAKE.md` | Optional P8: export marts → Parquet, PUT to stage, COPY INTO, env vars, parity against both backends |
| `warehouse/tangerine.duckdb` | Generated, gitignored |
| `warehouse/marts_only.duckdb` | Small committed copy for the cloud fallback. Marts only, no transactions |

---

## 8. Build order across all three documents

```
P0  scaffold ──────────────► every root file in §2, empty src/ tree
P1  ingest ────────────────► pipeline.ensure_parquet, sql/00_raw
P2  staging ───────────────► sql/10_staging, quality checks pass
P3  marts + repo ──────────► sql/20_marts, config.py, repo.py, test_judge_parity
P4  engine ────────────────► engine.py, judge_reference.py, test_engine, test_imports
    ──── the app can now be built against a working engine ────
A0  flask skeleton ────────► web/app.py, /api/health
A1  api ───────────────────► all routes, test_api
P5  analysis marts ────────► preloan, drivers, slide, findings marts
A2  ugly page ─────────────► index.html wired end to end
P6  findings ──────────────► findings.py, charts, showcase, notebook
A3  layout
A4  chart
A5  visual system
A6  edge cases + demo checklist
P7  README
A7  optional AI card reader
P8  optional Snowflake
```

P5/P6 and A2–A6 are independent once P4 lands, so with two people one takes the analysis and the other the app. **A1 is the handoff point** — agree the §5 JSON contract before splitting.
