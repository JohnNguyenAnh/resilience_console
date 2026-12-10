"""dbt staging models in Postgres must equal the DuckDB reference staging tables.

For every staging table: the same row count, and the same values for every row (tables up to 10,000 rows)
or for 200 seeded random keys (the two big tables), plus the cases Review Focus 5 names: district 69's
NULL 2022 figures and 5 accounts with quiet all-zero months. Numbers within 1e-6, NULL must meet NULL.
Needs the CSVs, the DuckDB warehouse, the running Postgres, `python -m tangerine.ingest.load_raw` and
`python -m tangerine.dbt_run build --select staging`.
"""
import random

import pandas as pd
import pytest

from tests.pg_compare import mismatches, pg_count, pg_frame

pytestmark = [pytest.mark.data, pytest.mark.postgres]

KEYS = {
    "stg_districts": ["district_id"],
    "stg_accounts": ["account_id"],
    "stg_clients": ["client_id"],
    "stg_dispositions": ["disposition_id"],
    "stg_account_owner": ["account_id"],
    "stg_cards": ["account_id"],
    "stg_loans": ["loan_id"],
    "stg_standing_orders": ["order_id"],
    "stg_monthly_summary": ["account_id", "month"],
    "stg_transactions": ["transaction_id"],
}
SAMPLE = 200                   # random keys compared in the two big tables
FULL_COMPARE_MAX_ROWS = 10_000  # every row compared below this size


def test_every_duckdb_staging_table_is_ported(con):
    duck = {t for (t,) in con.execute(
        "select table_name from information_schema.tables where table_schema = 'staging'").fetchall()}
    assert duck == set(KEYS)


def _sample_keys(con, table: str, keys: list[str]) -> list[tuple]:
    rows = con.execute(f"select {', '.join(keys)} from staging.{table} order by all").fetchall()
    if len(rows) <= FULL_COMPARE_MAX_ROWS:  # small tables: compare every row, it costs nothing
        return rows
    picked = random.Random(f"staging-parity-{table}").sample(rows, SAMPLE)
    if table == "stg_districts":
        picked += [(69,)]
    if table == "stg_monthly_summary":  # Review Focus 5: quiet (all-zero) months stay in staging
        quiet = con.execute("select account_id, month from staging.stg_monthly_summary "
                            "where money_in = 0 and money_out = 0 order by all").fetchall()
        accounts = sorted({a for a, _ in quiet})[:5]
        picked += [(a, m) for a, m in quiet if a in accounts]
    return sorted(set(picked))


@pytest.mark.parametrize("table", list(KEYS))
def test_staging_matches_duckdb(con, table):
    keys = KEYS[table]
    assert pg_count(f"staging.{table}") == con.execute(f"select count(*) from staging.{table}").fetchone()[0]
    sample = _sample_keys(con, table, keys)
    duck = con.execute(f"select * from staging.{table}").df().merge(pd.DataFrame(sample, columns=keys), on=keys)
    values = ", ".join("(" + ", ".join("%s" for _ in keys) + ")" for _ in sample)
    params = [v for row in sample for v in row]
    pg = pg_frame(f"select t.* from staging.{table} t join (values {values}) as k({', '.join(keys)}) "
                  f"using ({', '.join(keys)})", params)
    assert len(pg) == len(sample), f"{table}: {len(sample) - len(pg)} sampled keys missing in Postgres"
    problems = mismatches(duck, pg, keys)
    assert not problems, f"{table}:\n" + "\n".join(problems)


def test_district_69_keeps_its_nulls():
    row = pg_frame("select unemployment_rate_2022, crimes_2022 from staging.stg_districts where district_id = 69")
    assert row.isna().all(axis=None)


def test_quiet_months_are_kept(con):
    duck = con.execute("select count(*) from staging.stg_monthly_summary "
                       "where money_in = 0 and money_out = 0").fetchone()[0]
    pg = pg_frame("select count(*) as n from staging.stg_monthly_summary where money_in = 0 and money_out = 0")
    assert duck == int(pg["n"][0]) > 0
