"""ProfileRepository over the Postgres warehouse (the marts schema dbt builds).

Same behaviour as DuckDBRepository (tests/test_repository_contract.py compares them object by object): it loads
what the engine needs once at construction, then answers from memory; only recent_months(n > 12) reads again.

Safety, in one place:
- Login: only tg_app, whose role (app_role) may read marts and nothing else. The constructor checks the
  session's role and refuses any other login, so a writer's DSN (e.g. dbt's tg_transform) cannot be used.
- Every session is also read-only (default_transaction_read_only=on): writing would need two mistakes.
- Timeouts: CONNECT_TIMEOUT_S to connect, STATEMENT_TIMEOUT_MS per query.
- Lifecycle: each read opens a connection in a `with` block, which closes it; nothing stays open between calls.
- SQL: constants or psycopg.sql compositions of fixed identifiers; every value (account_id, n, the zone driver)
  is a bound parameter. tests/test_postgres_repository.py checks this in the source.
"""
from __future__ import annotations

from typing import Any

import psycopg
from psycopg import sql
from psycopg.rows import dict_row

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
"""Months per account kept in memory, as in DuckDBRepository; recent_months(n) with a larger n reads again."""
CONNECT_TIMEOUT_S = 5
STATEMENT_TIMEOUT_MS = 15_000
REQUIRED_ROLE = "app_role"

SESSION_OPTIONS = f"-c statement_timeout={STATEMENT_TIMEOUT_MS} -c default_transaction_read_only=on"

AS_OF_SQL = "select as_of_month from marts.build_info"
ROLE_SQL = "select current_user as role"
PROFILES_SQL = "select * from marts.mart_customer_profile order by account_id"
MONTHS_ALL_SQL = sql.SQL(
    "select account_id, {cols} from marts.fact_account_month where months_from_end <= %s order by account_id, month"
).format(cols=sql.SQL(", ").join(map(sql.Identifier, MONTH_COLUMNS)))
MONTHS_ONE_SQL = sql.SQL(
    "select account_id, {cols} from marts.fact_account_month "
    "where account_id = %s and months_from_end <= %s order by month"
).format(cols=sql.SQL(", ").join(map(sql.Identifier, MONTH_COLUMNS)))
ZONES_SQL = sql.SQL(
    "select {cols} from marts.mart_default_drivers where driver = %s order by group_order"
).format(cols=sql.SQL(", ").join(map(sql.Identifier, ZONE_COLUMNS)))


class PostgresRepository:
    backend = "postgres"

    def __init__(self, dsn: str):
        self._dsn = dsn
        with self._connect() as con:
            role = con.execute(ROLE_SQL).fetchone()["role"]
            if role != REQUIRED_ROLE:
                raise PermissionError(f"PostgresRepository must connect as tg_app ({REQUIRED_ROLE}, read-only marts); "
                                      f"this DSN runs as {role!r}")
            self.as_of_month: str = con.execute(AS_OF_SQL).fetchone()["as_of_month"]
            self._profiles = {
                int(row["account_id"]): round_profile({k.lower(): python_value(v) for k, v in row.items()})
                for row in con.execute(PROFILES_SQL)
            }
            self._months = self._read_months(con.execute(MONTHS_ALL_SQL, [CACHED_MONTHS]))
            self._zones = [{k.lower(): python_value(v) for k, v in row.items()}
                           for row in con.execute(ZONES_SQL, [ZONE_DRIVER])]

    def _connect(self) -> psycopg.Connection:
        """A new read-only connection with timeouts; use it in a `with` block, which closes it."""
        return psycopg.connect(self._dsn, connect_timeout=CONNECT_TIMEOUT_S, options=SESSION_OPTIONS,
                               row_factory=dict_row)

    @staticmethod
    def _read_months(rows) -> dict[int, list[dict[str, Any]]]:
        out: dict[int, list[dict[str, Any]]] = {}
        for row in rows:
            rec = {k.lower(): python_value(v) for k, v in row.items()}
            out.setdefault(int(rec.pop("account_id")), []).append(rec)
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
                rows = self._read_months(con.execute(MONTHS_ONE_SQL, [key, n])).get(key, [])
        return [dict(r) for r in rows]

    def zones(self) -> list[dict]:
        return [dict(z) for z in self._zones]
