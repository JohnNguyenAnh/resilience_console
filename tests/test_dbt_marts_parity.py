"""dbt marts in Postgres must equal the DuckDB reference marts, and the judge numbers must match the oracle.

Needs the CSVs, the DuckDB warehouse, the running Postgres, and a dbt build:
    python -m tangerine.ingest.load_raw && python -m tangerine.dbt_run seed && python -m tangerine.dbt_run build
Every comparison here is on EVERY row, not a sample.
"""
import pytest

from tests.pg_compare import mismatches, pg_frame

pytestmark = [pytest.mark.data, pytest.mark.postgres]


def duck(con, sql):
    return con.execute(sql).df()


def column_types(schema: str, table: str) -> dict[str, str]:
    rows = pg_frame("select column_name, data_type from information_schema.columns "
                    "where table_schema = %s and table_name = %s", (schema, table))
    return dict(zip(rows["column_name"], rows["data_type"]))


# ── Seed ─────────────────────────────────────────────────────────────────────
def test_thresholds_seed_matches_duckdb(con):
    problems = mismatches(duck(con, "select * from marts.config_thresholds"),
                          pg_frame("select * from marts.config_thresholds"), ["threshold_name"], atol=0)
    assert not problems, "\n".join(problems)


def test_thresholds_seed_types_are_declared():
    assert column_types("marts", "config_thresholds") == {
        "threshold_name": "text", "threshold_value": "double precision", "meaning": "text"}


# ── Marts: every row, every column vs DuckDB ─────────────────────────────────
# table -> key columns. Each mart is added here in the commit that ports it.
MART_KEYS = {
    "dim_district": ["district_id"],
    "dim_account": ["account_id"],
    "fact_account_month": ["account_id", "month"],  # all 185,326 rows
}


@pytest.mark.parametrize("table", list(MART_KEYS))
def test_mart_matches_duckdb_every_row(con, table):
    keys = MART_KEYS[table]
    want = duck(con, f"select * from marts.{table}")
    got = pg_frame(f"select * from marts.{table}")
    assert len(got) == len(want), f"{table}: Postgres {len(got)} rows, DuckDB {len(want)}"
    problems = mismatches(want, got, keys)
    assert not problems, f"{table}:\n" + "\n".join(problems)


@pytest.mark.parametrize("table", list(MART_KEYS))
def test_mart_docs_persisted(con, table):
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


# ── dbt unit tests (hand-made rows, boundary cases) ──────────────────────────
def test_dbt_unit_tests_pass():
    """Runs every dbt unit test (dbt/models/marts/_unit_tests.yml); dbt prints expected vs actual on failure."""
    from tangerine import dbt_run

    assert dbt_run.run(["test", "--select", "test_type:unit"]), "a dbt unit test failed: see the dbt output above"
