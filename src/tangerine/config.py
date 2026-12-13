"""Paths and constants shared by the pipeline, the engine, the tests and the findings.

Every number that is a *choice* (a threshold, a cap, a default) lives here, so SQL and
Python agree. The pipeline copies THRESHOLDS into the table `marts.config_thresholds`
before the marts are built, and the SQL reads it from there.
"""
from __future__ import annotations

import calendar
import os
from datetime import date
from pathlib import Path

# ── Paths ────────────────────────────────────────────────────────────────────
# Project root = the folder that holds src/, sql/, Tangerine/ (two levels above this file).
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# The official datathon CSVs. Read-only: nothing in this project writes here, and they are never committed.
# One location: env TANGERINE_DATA_DIR if set, else Tangerine/data/ (where the datathon pack unzips).
DATA_DIR = Path(os.environ.get("TANGERINE_DATA_DIR", PROJECT_ROOT / "Tangerine" / "data"))

# Everything we build goes in warehouse/ (gitignored, rebuilt by the pipeline).
WAREHOUSE_DIR = Path(os.environ.get("TANGERINE_WAREHOUSE_DIR", PROJECT_ROOT / "warehouse"))
WAREHOUSE_PATH = WAREHOUSE_DIR / "tangerine.duckdb"

# Which warehouse the app, the CLI and the engine tests read through (tangerine.repositories.factory).
# Set TANGERINE_BACKEND in the environment or in .env; DuckDB is the default and needs nothing else.
BACKEND_SETTING = "TANGERINE_BACKEND"
BACKENDS = ("duckdb", "postgres")
DEFAULT_BACKEND = "duckdb"
TRANSACTIONS_PARQUET = WAREHOUSE_DIR / "transactions.parquet"

SQL_DIR = PROJECT_ROOT / "sql"
SQL_BUILD_FOLDERS = ["00_raw", "10_staging", "20_marts"]  # run in this order
SQL_QUALITY_FOLDER = "90_quality"

REPORTS_DIR = PROJECT_ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

# ── Data facts ───────────────────────────────────────────────────────────────
REFERENCE_DATE = date(2025, 12, 31)  # last day of data; ages and "loan still running" are measured here
LAST_DATA_MONTH = "2025-12"


def as_of_settings(as_of: str | None = None) -> tuple[str, date]:
    """The cutoff of a point-in-time build: (last_data_month "YYYY-MM", reference_date = its last day).

    as_of None -> LAST_DATA_MONTH (the full data, the default build). There is deliberately no environment
    variable: the app, CLI and tests always open the default warehouse, so a cutoff must be asked for explicitly
    (`python -m tangerine.pipeline --as-of YYYY-MM` or `pipeline.build(as_of=...)`).
    A build as of a month sees only what was known at the end of that month.
    """
    month = as_of or LAST_DATA_MONTH
    try:
        year, mon = (int(x) for x in month.split("-"))
        last_day = calendar.monthrange(year, mon)[1]
    except ValueError:
        raise ValueError(f'invalid --as-of "{month}": use YYYY-MM') from None
    month = f"{year:04d}-{mon:02d}"
    if month > LAST_DATA_MONTH:
        raise ValueError(f'invalid --as-of "{month}": after the last month of data ({LAST_DATA_MONTH})')
    return month, date(year, mon, last_day)

EXPECTED_RAW_ROW_COUNTS = {
    "monthly_summary": 185_326,
    "transactions": 1_056_320,
    "accounts": 4_500,
    "clients": 5_369,
    "dispositions": 5_369,
    "cards": 892,
    "loans": 682,
    "standing_orders": 6_471,
    "districts": 77,
}

# ── Judge formula constants (from Tangerine/README.md) ───────────────────────
RUNWAY_CAP_MONTHS = 120.0
NO_SHORTFALL_LABEL = "no shortfall (120+)"
EI_REPLACEMENT_RATE = 0.55  # EI pays 55% of usual income

# Emergency-fund goal, in months of typical spending. The plan reports progress toward every
# milestone; the advisor picks which one is "the goal" (default: the first, so it is reachable).
GOAL_MILESTONES_MONTHS: tuple[int, ...] = (2, 3, 6)
GOAL_DEFAULT_MONTHS = 2

# ── Thresholds for our risk flags and plans ──────────────────────────────────
# name -> (value, plain-English meaning). Mirrored into marts.config_thresholds.
THRESHOLDS: dict[str, tuple[float, str]] = {
    "volatile_income_cv": (
        0.45,
        "Income is 'volatile' when its coefficient of variation (std / mean of monthly money in) is above this. "
        "0.45 is roughly the top-quartile cut across all accounts.",
    ),
    "pensioner_income_share": (
        0.30,
        "An account is a 'pensioner' when more than this share of all money in came from pensions.",
    ),
    "lean_month_income_ratio": (
        0.55,
        "A 'lean month' is a month whose money in is below this fraction of the account's own typical income "
        "(same size as the EI job-loss shock).",
    ),
    "balance_slide_ratio": (
        0.50,
        "Balance is 'sliding' when last month's average balance is below this fraction of the highest monthly "
        "average balance in the 12 months before it.",
    ),
    "short_history_months": (
        18,
        "History is 'short' when the account has fewer than this many months of data.",
    ),
    "backup_plan_discretionary_cut": (
        0.30,
        "Default share of discretionary spending the backup plan cuts when a shock hits.",
    ),
    "backup_plan_runway_goal_months": (
        6,
        "The backup plan reports the discretionary cut needed to reach this many months of runway.",
    ),
    "goal_max_discretionary_cut": (
        0.50,
        "Goal plan: a 12-month emergency-fund goal that needs a bigger cut of discretionary spending than this is "
        "'not realistic in 12 months'; the plan shows the timeline at the backup plan's cut instead.",
    ),
    "savings_share_of_surplus": (
        0.50,
        "Goal plan: save this share of the monthly surplus (money in minus spending)...",
    ),
    "savings_share_of_discretionary": (
        0.10,
        "...plus this share of discretionary spending, capped at the full surplus.",
    ),
    "look_back_balance_shrink_ratio": (
        0.80,
        "Look back: savings 'shrank' when the latest month's average balance is below this fraction of the first "
        "month's.",
    ),
    "look_back_balance_grow_ratio": (
        1.10,
        "Look back: savings 'grew' when the latest month's average balance is above this multiple of the first "
        "month's.",
    ),
    "look_back_discretionary_high_ratio": (
        1.25,
        "Look back: recent discretionary spending is flagged as 'above usual' above this multiple of the typical "
        "(median) discretionary spending.",
    ),
    "goal_plan_deadline_months": (
        12,
        "Goal plan when there is no surplus: the discretionary cut needed to reach the target within this many months.",
    ),
}


def threshold(name: str) -> float:
    """Return a threshold value by name."""
    return float(THRESHOLDS[name][0])
