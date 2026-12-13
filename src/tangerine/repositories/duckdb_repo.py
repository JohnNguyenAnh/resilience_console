"""ProfileRepository over the DuckDB warehouse (warehouse/tangerine.duckdb).

Opens the file read-only once, loads what the engine needs into memory and closes it, so every call
after construction is instant and the file stays free for other readers.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import duckdb

from tangerine.repository import (
    MONTH_COLUMNS,
    ZONE_COLUMNS,
    ZONE_DRIVER,
    UnknownAccount,
    account_key,
    python_value,
    round_profile,
)

CACHED_MONTHS = 12
"""Months per account kept in memory; recent_months(n) with a larger n reads the file again."""


class DuckDBRepository:
    backend = "duckdb"

    def __init__(self, path: Path):
        self.path = Path(path)
        if not self.path.exists():
            raise FileNotFoundError(f"{self.path} does not exist yet. Build it first: python -m tangerine.pipeline")
        with self._connect() as con:
            self.as_of_month: str = self._read_as_of_month(con)
            profiles = con.execute("select * from marts.mart_customer_profile").df()
            self._profiles = {
                int(row["account_id"]): round_profile({k: python_value(v) for k, v in row.items()})
                for row in profiles.to_dict("records")
            }
            self._months = self._read_months(con, CACHED_MONTHS)
            self._zones = [
                dict(zip(ZONE_COLUMNS, map(python_value, r))) for r in con.execute(
                    f"select {', '.join(ZONE_COLUMNS)} from marts.mart_default_drivers "
                    "where driver = ? order by group_order", [ZONE_DRIVER]).fetchall()
            ]

    @staticmethod
    def _read_as_of_month(con: duckdb.DuckDBPyConnection) -> str:
        """The build's cutoff from marts.build_info (warehouses built before build_info existed: the last month)."""
        has_info = con.execute("select count(*) from duckdb_tables() "
                               "where schema_name = 'marts' and table_name = 'build_info'").fetchone()[0]
        if has_info:
            return con.execute("select as_of_month from marts.build_info").fetchone()[0]
        return con.execute("select max(month) from marts.fact_account_month").fetchone()[0]

    def _connect(self) -> duckdb.DuckDBPyConnection:
        return duckdb.connect(str(self.path), read_only=True)

    @staticmethod
    def _read_months(con: duckdb.DuckDBPyConnection, n: int) -> dict[int, list[dict[str, Any]]]:
        df = con.execute(
            f"select account_id, {', '.join(MONTH_COLUMNS)} from marts.fact_account_month "
            "where months_from_end <= ? order by account_id, month", [n]).df()
        out: dict[int, list[dict[str, Any]]] = {}
        for rec in df.to_dict("records"):
            acc = int(rec.pop("account_id"))
            rec = {k: python_value(v) for k, v in rec.items()}
            rec["days_below_zero"] = int(rec["days_below_zero"])
            rec["is_lean_month"] = bool(rec["is_lean_month"])
            out.setdefault(acc, []).append(rec)
        return out

    def get_profile(self, account_id: Any) -> dict:
        key = account_key(account_id)
        if key not in self._profiles:
            raise UnknownAccount(f"account_id {key} is not in the data ({len(self._profiles):,} accounts known)")
        return dict(self._profiles[key])

    def account_ids(self) -> list[int]:
        return sorted(self._profiles)

    def recent_months(self, account_id: int, n: int = 6) -> list[dict]:
        key = account_key(account_id)
        if n <= 0:
            return []
        if n <= CACHED_MONTHS:
            rows = self._months.get(key, [])[-n:]
        else:
            with self._connect() as con:
                rows = self._read_months(con, n).get(key, [])
        return [dict(r) for r in rows]

    def zones(self) -> list[dict]:
        return [dict(z) for z in self._zones]
