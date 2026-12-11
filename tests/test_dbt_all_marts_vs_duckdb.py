"""The whole port: every table in DuckDB's marts schema has a Postgres twin with the same rows, columns and values.

Needs the CSVs, the DuckDB warehouse, the running Postgres and a dbt build (see tests/test_dbt_marts_parity.py).
Every comparison is on EVERY row: numbers within 1e-6, everything else exact, NULL must meet NULL.
"""
import pytest

from tests.pg_compare import mismatches, pg_frame

pytestmark = [pytest.mark.data, pytest.mark.postgres]

# table -> the columns that identify a row (both sides are sorted and lined up on them).
ALL_MARTS = {
    "config_thresholds": ["threshold_name"],
    "dim_district": ["district_id"],
    "dim_account": ["account_id"],
    "fact_account_month": ["account_id", "month"],
    "mart_customer_profile": ["account_id"],
    "mart_shock_runways": ["account_id"],  # rounding rule and its one allowed cause: test_dbt_marts_parity.py
    "mart_loan_preloan": ["loan_id"],
    "mart_default_drivers": ["driver", "group_order"],
    "mart_balance_slide": ["account_id", "month"],
    "mart_balance_slide_summary": ["months_before_first_overdraft"],
    "mart_committed_obligations": ["account_id"],
}
# Columns that differ by design and are compared by type only.
NOT_COMPARED = {}


def duck(con, sql):
    return con.execute(sql).df()


@pytest.mark.parametrize("table", list(ALL_MARTS))
def test_every_mart_matches_duckdb(con, table):
    keys, skip = ALL_MARTS[table], NOT_COMPARED.get(table, [])
    want = duck(con, f"select * from marts.{table}").drop(columns=skip)
    got = pg_frame(f"select * from marts.{table}").drop(columns=skip)
    assert len(got) == len(want), f"{table}: Postgres {len(got)} rows, DuckDB {len(want)}"
    problems = mismatches(want, got, keys)
    assert not problems, f"{table}:\n" + "\n".join(problems)


@pytest.mark.parametrize("table", [t for t in ALL_MARTS if t != "config_thresholds"])
def test_every_mart_has_its_docs(con, table):
    """Table and column descriptions reach Postgres (persist_docs), the same text as DuckDB's comments."""
    want = dict(con.execute("select column_name, comment from duckdb_columns() "
                            "where schema_name = 'marts' and table_name = ?", [table]).fetchall())
    got = pg_frame("select a.attname as column_name, col_description(a.attrelid, a.attnum) as comment "
                   "from pg_attribute a where a.attrelid = %s::regclass and a.attnum > 0 and not a.attisdropped",
                   (f"marts.{table}",))
    assert dict(zip(got["column_name"], got["comment"])) == want
    table_comment = pg_frame("select obj_description(%s::regclass, 'pg_class') as c", (f"marts.{table}",))["c"][0]
    assert table_comment == con.execute("select comment from duckdb_tables() where schema_name = 'marts' "
                                        "and table_name = ?", [table]).fetchone()[0]
