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
