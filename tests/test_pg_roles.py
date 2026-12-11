"""Least-privilege roles in the local Postgres (Review Focus 4). Each test expects a DENIAL or a grant.

Needs the running database: `docker compose up -d postgres` (see README "Local database").
The probe tables are created and dropped here; nothing real is read.
"""
import psycopg
import pytest
from psycopg import errors

from tangerine import db

pytestmark = pytest.mark.postgres


def connect(role):
    try:
        return psycopg.connect(db.dsn(role), autocommit=True, connect_timeout=5)
    except psycopg.OperationalError as e:
        pytest.fail(f"cannot connect as {role!r}: {e}\nStart the database: docker compose up -d postgres")


@pytest.fixture(scope="module")
def raw_probe():
    """A probe table in raw, created by the loader's login (tg_ingest), as the loader will."""
    with connect("ingest") as con:
        con.execute("drop table if exists raw.role_probe")
        con.execute("create table raw.role_probe (i int)")
        con.execute("insert into raw.role_probe values (1)")
    yield "raw.role_probe"
    with connect("ingest") as con:
        con.execute("drop table if exists raw.role_probe")


@pytest.fixture(scope="module")
def marts_probe():
    """A probe table in marts, created by dbt's login (tg_transform), as dbt will."""
    with connect("transform") as con:
        con.execute("drop table if exists marts.role_probe")
        con.execute("create table marts.role_probe (i int)")
        con.execute("insert into marts.role_probe values (1)")
    yield "marts.role_probe"
    with connect("transform") as con:
        con.execute("drop table if exists marts.role_probe")


def test_app_cannot_read_raw(raw_probe):
    with connect("app") as con, pytest.raises(errors.InsufficientPrivilege):
        con.execute(f"select 1 from {raw_probe}")


def test_app_cannot_write_marts():
    with connect("app") as con, pytest.raises(errors.InsufficientPrivilege):
        con.execute("create table marts.x (i int)")


def test_app_cannot_change_mart_rows(marts_probe):
    with connect("app") as con, pytest.raises(errors.InsufficientPrivilege):
        con.execute(f"delete from {marts_probe}")


def test_analyst_cannot_write():
    with connect("analyst") as con, pytest.raises(errors.InsufficientPrivilege):
        con.execute("create table staging.x (i int)")


def test_ingest_cannot_touch_marts():
    with connect("ingest") as con, pytest.raises(errors.InsufficientPrivilege):
        con.execute("create table marts.x (i int)")


def test_transform_reads_raw_writes_marts(raw_probe):
    with connect("transform") as con:
        assert con.execute(f"select count(*) from {raw_probe}").fetchone()[0] == 1
        con.execute("drop table if exists marts.transform_probe")
        con.execute("create table marts.transform_probe (i int)")
        con.execute("drop table marts.transform_probe")


def test_app_and_analyst_read_tables_dbt_creates_later(marts_probe):
    """Default privileges: a table created after the grants is still readable by app and analyst."""
    for role in ("app", "analyst"):
        with connect(role) as con:
            assert con.execute(f"select count(*) from {marts_probe}").fetchone()[0] == 1, role


def test_nobody_but_the_superuser_uses_schema_app():
    for role in ("ingest", "transform", "app", "analyst"):
        with connect(role) as con, pytest.raises(errors.InsufficientPrivilege):
            con.execute("create table app.x (i int)")


def test_only_transform_creates_temp_tables():
    """dbt unit tests build their fixtures as temp tables; no other role needs TEMPORARY."""
    with connect("transform") as con:
        con.execute("create temp table temp_probe (i int)")
    for role in ("ingest", "app", "analyst"):
        with connect(role) as con, pytest.raises(errors.InsufficientPrivilege):
            con.execute("create temp table temp_probe (i int)")
