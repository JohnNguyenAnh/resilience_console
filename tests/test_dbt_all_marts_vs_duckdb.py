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
    "mart_findings": ["finding_id", "metric"],
    "build_info": ["as_of_month"],
}
# Columns that differ by design and are compared by type only.
NOT_COMPARED = {"build_info": ["built_at"]}  # when each warehouse was built


def duck(con, sql):
    return con.execute(sql).df()


def test_every_duckdb_mart_is_compared(con):
    """The list above is the whole of DuckDB's marts schema, so a new mart cannot be skipped by accident."""
    duck_tables = {r[0] for r in con.execute(
        "select table_name from duckdb_tables() where schema_name = 'marts'").fetchall()}
    assert duck_tables == set(ALL_MARTS), (f"not compared: {sorted(duck_tables - set(ALL_MARTS))}, "
                                           f"not in DuckDB: {sorted(set(ALL_MARTS) - duck_tables)}")


def test_build_info_built_at_is_this_build():
    """built_at is not compared with DuckDB (each warehouse has its own build time), but it must be set."""
    built_at = pg_frame("select built_at from marts.build_info")["built_at"]
    assert len(built_at) == 1 and built_at.notna().all()


@pytest.mark.parametrize("table", list(ALL_MARTS))
def test_every_mart_matches_duckdb(con, table):
    keys, skip = ALL_MARTS[table], NOT_COMPARED.get(table, [])
    want = duck(con, f"select * from marts.{table}").drop(columns=skip)
    got = pg_frame(f"select * from marts.{table}").drop(columns=skip)
    assert len(got) == len(want), f"{table}: Postgres {len(got)} rows, DuckDB {len(want)}"
    problems = mismatches(want, got, keys)
    assert not problems, f"{table}:\n" + "\n".join(problems)


# DuckDB type -> the Postgres type a faithful port gives. Value comparisons cannot see a type change
# (4500 == 4500.0), and the app reads these columns, so types are checked on their own.
SAME_TYPE = {"VARCHAR": "text", "DOUBLE": "double precision", "BIGINT": "bigint", "INTEGER": "integer",
             "BOOLEAN": "boolean", "DATE": "date", "TIMESTAMP": "timestamp without time zone",
             # DuckDB's sum(integer) is a 128-bit HUGEINT, which Postgres does not have; its sum(integer) is bigint.
             "HUGEINT": "bigint"}


@pytest.mark.parametrize("table", list(ALL_MARTS))
def test_every_mart_has_the_same_column_types(con, table):
    want = {c: SAME_TYPE.get(d, d) for c, d in con.execute(
        "select column_name, data_type from duckdb_columns() where schema_name = 'marts' and table_name = ?",
        [table]).fetchall()}
    got = pg_frame("select column_name, data_type from information_schema.columns "
                   "where table_schema = 'marts' and table_name = %s", (table,))
    got = dict(zip(got["column_name"], got["data_type"]))
    assert got == want, f"{table}: " + ", ".join(f"{c}: DuckDB {want.get(c)} Postgres {got.get(c)}"
                                                 for c in sorted(set(want) | set(got)) if want.get(c) != got.get(c))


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
