"""PostgresRepository safety: who it connects as, what that login may do, timeouts, and how its SQL is built."""
from __future__ import annotations

import ast
from pathlib import Path

import psycopg
import pytest
from psycopg import errors

from tangerine import db

REPO_SOURCE = Path(__file__).resolve().parents[1] / "src" / "tangerine" / "repositories" / "postgres_repo.py"

# Everything tg_app must NOT be able to do. Each is refused by the role's privileges (InsufficientPrivilege).
FORBIDDEN = {
    "insert a mart row": "insert into marts.mart_customer_profile (account_id) values (1)",
    "update a mart row": "update marts.dim_account set has_card = true",
    "delete mart rows": "delete from marts.mart_findings",
    "truncate a mart": "truncate marts.build_info",
    "drop a mart": "drop table marts.build_info",
    "alter a mart": "alter table marts.build_info add column x int",
    "index a mart": "create index on marts.dim_account (account_id)",
    "create in marts": "create table marts.x (i int)",
    "create a view in marts": "create view marts.v as select 1 as one",
    "create in staging": "create table staging.x (i int)",
    "create in raw": "create table raw.x (i int)",
    "create in app": "create table app.x (i int)",
    "create in public": "create table public.x (i int)",
    "create a function": "create function public.f() returns int language sql as 'select 1'",
    "create a temp table": "create temp table x (i int)",
    "create a schema": "create schema x",
    "read raw": "select 1 from raw.monthly_summary limit 1",
    "read staging": "select 1 from staging.stg_loans limit 1",
}


@pytest.fixture(scope="module")
def pg_repo():
    from tangerine.repositories.postgres_repo import PostgresRepository

    return PostgresRepository(db.dsn("app"))


# ── Who it connects as ───────────────────────────────────────────────────────
@pytest.mark.data
@pytest.mark.postgres
def test_repository_connects_as_tg_app(pg_repo):
    with pg_repo._connect() as con:
        row = con.execute("select session_user, current_user").fetchone()
    assert (row["session_user"], row["current_user"]) == ("tg_app", "app_role")


@pytest.mark.postgres
@pytest.mark.parametrize("role", ["transform", "ingest", "analyst"])
def test_repository_refuses_any_other_login(role):
    """Handing it another role's DSN (e.g. dbt's tg_transform, which can write) is refused before any read."""
    from tangerine.repositories.postgres_repo import PostgresRepository

    with pytest.raises(PermissionError, match="app_role"):
        PostgresRepository(db.dsn(role))


@pytest.mark.data
@pytest.mark.postgres
def test_session_is_read_only_with_timeouts(pg_repo):
    from tangerine.repositories import postgres_repo

    with pg_repo._connect() as con:
        assert con.execute("show default_transaction_read_only").fetchone()["default_transaction_read_only"] == "on"
        timeout = con.execute("show statement_timeout").fetchone()["statement_timeout"]
        assert timeout == f"{postgres_repo.STATEMENT_TIMEOUT_MS // 1000}s"
        assert con.info.get_parameters()["connect_timeout"] == str(postgres_repo.CONNECT_TIMEOUT_S)


@pytest.mark.data
@pytest.mark.postgres
def test_connections_are_closed_after_use(pg_repo):
    """Loading and re-reading leave no session of tg_app open (each read opens and closes its own)."""
    pg_repo.recent_months(72641, 13)  # the path that opens a new connection
    with psycopg.connect(db.dsn("analyst")) as con:  # pg_stat_activity shows every session's user to any role
        open_app = con.execute("select count(*) from pg_stat_activity where usename = 'tg_app'").fetchone()[0]
    assert open_app == 0


# ── What tg_app may do ───────────────────────────────────────────────────────
@pytest.mark.data
@pytest.mark.postgres
def test_tg_app_reads_every_mart(pg_repo):
    with pg_repo._connect() as con:
        tables = [r["tablename"] for r in con.execute(
            "select tablename from pg_tables where schemaname = 'marts' order by 1")]
        assert len(tables) == 13
        for table in tables:
            con.execute(f"select count(*) from marts.{table}")  # names from the catalog, not from input


@pytest.mark.postgres
@pytest.mark.parametrize("statement", list(FORBIDDEN.values()), ids=list(FORBIDDEN))
def test_tg_app_cannot_write_create_or_read_outside_marts(statement):
    """On a plain tg_app connection (no read-only session), the role's privileges alone refuse it."""
    with psycopg.connect(db.dsn("app"), autocommit=True) as con, pytest.raises(errors.InsufficientPrivilege):
        con.execute(statement)


@pytest.mark.data
@pytest.mark.postgres
@pytest.mark.parametrize("statement", list(FORBIDDEN.values()), ids=list(FORBIDDEN))
def test_repository_session_refuses_it_too(pg_repo, statement):
    """Through the repository's own session it fails as well (read-only session or privileges, whichever is first)."""
    with pg_repo._connect() as con, pytest.raises((errors.InsufficientPrivilege, errors.ReadOnlySqlTransaction)):
        con.execute(statement)


# ── How its SQL is built (no database needed) ────────────────────────────────
def _string_built(node: ast.AST) -> str | None:
    """Why an execute() argument is string-built SQL, or None if it is not."""
    for n in ast.walk(node):
        if isinstance(n, ast.JoinedStr):
            return "f-string"
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Mod, ast.Add)):
            return "% or + on strings"
        if (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "format"
                and isinstance(n.func.value, ast.Constant)):
            return "str.format"
    return None


def test_postgres_repository_sql_is_never_string_built():
    """Every execute() in postgres_repo.py gets a constant or a psycopg.sql composition; values go as parameters."""
    tree = ast.parse(REPO_SOURCE.read_text(encoding="utf-8"))
    constants = {t.id: node.value for node in tree.body if isinstance(node, ast.Assign)
                 for t in node.targets if isinstance(t, ast.Name)}
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
             and n.func.attr == "execute"]
    assert calls, "no execute() calls found: is the path right?"
    for call in calls:
        query = call.args[0]
        if isinstance(query, ast.Name) and query.id in constants:
            query = constants[query.id]
        reason = _string_built(query)
        assert reason is None, f"line {call.lineno}: query built with {reason}"


def test_the_sql_guard_catches_string_building():
    bad = ast.parse('con.execute(f"select * from t where id = {account_id}")').body[0].value
    assert _string_built(bad.args[0]) == "f-string"
    assert _string_built(ast.parse('"select %s" % x').body[0].value) == "% or + on strings"
    assert _string_built(ast.parse('"select {}".format(x)').body[0].value) == "str.format"
    assert _string_built(ast.parse('sql.SQL("select {}").format(sql.Identifier("a"))').body[0].value) is None
