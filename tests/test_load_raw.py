"""CSV -> Postgres raw loader (Review Focus 3: loading twice never doubles rows).

Needs the CSVs and the running database. Loads into the local Postgres only; nothing is written to git.
"""
import hashlib
import shutil

import psycopg
import pytest

from tangerine import config, db
from tangerine.ingest import load_raw

pytestmark = [pytest.mark.data, pytest.mark.postgres]

TABLES = list(config.EXPECTED_RAW_ROW_COUNTS)


def query(sql, params=None):
    with psycopg.connect(db.dsn("ingest")) as con:
        return con.execute(sql, params).fetchall()


def counts():
    return {t: query(f"select count(*) from raw.{t}")[0][0] for t in TABLES}


def log_rows():
    rows = dict(query("select table_name, count(*) from raw._load_log group by 1"))
    return {t: rows.get(t, 0) for t in TABLES}


@pytest.fixture(scope="module")
def loaded():
    return load_raw.load_all()


def test_row_counts(loaded):
    assert loaded == config.EXPECTED_RAW_ROW_COUNTS
    assert counts() == config.EXPECTED_RAW_ROW_COUNTS


def test_load_is_idempotent(loaded):
    before = log_rows()
    load_raw.load_all()
    load_raw.load_all()
    assert counts() == config.EXPECTED_RAW_ROW_COUNTS
    after = log_rows()
    assert {t: after[t] - before[t] for t in TABLES} == {t: 2 for t in TABLES}


def test_load_log_checksum(loaded, data_dir):
    for table in TABLES:
        (logged,) = query("select file_sha256 from raw._load_log where table_name = %s "
                          "order by loaded_at desc limit 1", (table,))[0]
        assert logged == hashlib.sha256((data_dir / f"{table}.csv").read_bytes()).hexdigest(), table


def test_types(loaded):
    types = dict(query("select table_name || '.' || column_name, data_type from information_schema.columns "
                       "where table_schema = 'raw'"))
    assert types["monthly_summary.month"] == "text"
    assert types["loans.loan_start"] == "date"
    assert types["transactions.partner_bank"] == "text"
    assert types["monthly_summary.avg_daily_balance"] == "double precision"


def test_nulls_survive(loaded):
    """Empty CSV fields are NULL, as in DuckDB: district 69's missing 2022 figures, orders without a purpose."""
    assert query("select count(*) from raw.districts where unemployment_rate_2022 is null")[0][0] == 1
    assert query("select count(*) from raw.districts where crimes_2022 is null")[0][0] == 1
    assert query("select count(*) from raw.standing_orders where purpose is null")[0][0] == 1379


def test_failed_load_keeps_previous_rows(loaded, data_dir, tmp_path):
    """One transaction per table: a broken file rolls back, leaving the old rows and no log entry."""
    shutil.copy(data_dir / "districts.csv", tmp_path / "districts.csv")
    text = (tmp_path / "districts.csv").read_text(encoding="utf-8").splitlines()
    text[0] = text[0].replace("region", "regionx")  # header no longer matches the table
    (tmp_path / "districts.csv").write_text("\n".join(text) + "\n", encoding="utf-8")
    before = log_rows()["districts"]
    with pytest.raises(psycopg.Error):
        load_raw.load_all(tmp_path, tables=["districts"])
    assert counts()["districts"] == 77
    assert log_rows()["districts"] == before
