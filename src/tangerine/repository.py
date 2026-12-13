"""The engine's only way to get data: a ProfileRepository.

The engine never opens a database. Whoever starts it (the API, the CLI, findings, a test) builds a
repository and passes it in. Implementations:

    tangerine.repositories.duckdb_repo.DuckDBRepository   the DuckDB warehouse (today)
    tests.fakes.InMemoryRepository                        plain dicts, for tests without a database
    tangerine.repositories.postgres_repo.PostgresRepository  the Postgres warehouse built by dbt

This module imports no database library; `tests/test_imports.py` enforces that.
"""
from __future__ import annotations

import math
from typing import Any, Protocol

import pandas as pd

# Columns of one month row returned by recent_months() (marts.fact_account_month, unchanged).
MONTH_COLUMNS = [
    "month", "money_in", "money_out", "net_cash_flow", "fixed_costs", "discretionary_spending",
    "household_bills", "insurance", "loan_payments", "bank_fees",
    "cash_withdrawals_genuine", "card_withdrawals", "transfers_out_other",
    "avg_daily_balance", "month_end_balance", "min_balance", "days_below_zero", "is_lean_month",
]

# The F10 driver whose quartiles become the check-engine zones (marts.mart_default_drivers).
ZONE_DRIVER = "stress_runway_with_loan"
ZONE_COLUMNS = ["group_order", "loans", "defaults", "min_value", "max_value"]


# Every repository rounds each float of a profile to this many decimals before the engine sees it (decision,
# Phase 2 Task 7). The DuckDB and Postgres warehouses sum floats in a different order, so an average (buffer,
# volatility, shares, interpolated percentiles) can differ in its last binary digit, and on a half cent that
# flipped a rounded money value in ~10% of engine outputs. Six decimals is far below a cent and far above the noise.
PROFILE_DECIMALS = 6


class UnknownAccount(KeyError):
    """Raised when an account_id is not in the data."""

    def __str__(self) -> str:  # KeyError would otherwise print the repr
        return str(self.args[0]) if self.args else "unknown account"


class ProfileRepository(Protocol):
    """Read-only access to what the engine needs, as of one month."""

    as_of_month: str
    """The last month of data in this repository, "YYYY-MM"."""

    backend: str
    """Which store serves the data ("duckdb", "postgres", ...); reported by the API's /api/meta."""

    def get_profile(self, account_id: int) -> dict:
        """One mart_customer_profile row as plain Python values, floats rounded (round_profile). Raises UnknownAccount."""

    def account_ids(self) -> list[int]:
        """Every known account_id, sorted."""

    def recent_months(self, account_id: int, n: int = 6) -> list[dict]:
        """The account's last n fact_account_month rows (MONTH_COLUMNS), oldest first; fewer if history is shorter."""

    def zones(self) -> list[dict]:
        """The four ZONE_DRIVER quartile rows (ZONE_COLUMNS) from mart_default_drivers, in group order."""


def account_key(account_id: Any) -> int:
    """account_id as an int, or UnknownAccount if it isn't a number."""
    try:
        return int(account_id)
    except (TypeError, ValueError):
        raise UnknownAccount(f"account_id must be a number, got {account_id!r}") from None


def round_profile(profile: dict[str, Any]) -> dict[str, Any]:
    """The profile with every float rounded to PROFILE_DECIMALS (no -0.0); other values and key order unchanged."""
    return {k: round(v, PROFILE_DECIMALS) + 0.0 if isinstance(v, float) else v for k, v in profile.items()}


def python_value(v: Any) -> Any:
    """numpy / pandas scalars -> plain Python; NaN -> None; dates -> ISO text."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    if v is pd.NaT:
        return None
    if hasattr(v, "isoformat"):
        return v.date().isoformat() if hasattr(v, "date") and callable(v.date) else v.isoformat()
    if hasattr(v, "item"):
        v = v.item()
        return None if isinstance(v, float) and math.isnan(v) else v
    return v
