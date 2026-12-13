"""The backend switch: TANGERINE_BACKEND picks DuckDB (default) or Postgres for the app, the CLI and the tests."""
from __future__ import annotations

import ast
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tangerine import config, db

TESTS_DIR = Path(__file__).resolve().parent


@pytest.fixture
def no_env_file(monkeypatch):
    """Ignore any TANGERINE_BACKEND in the environment or the developer's .env (the passwords stay), so only what a
    test sets counts."""
    real = db._env_file()
    monkeypatch.setattr(db, "_env_file", lambda: {k: v for k, v in real.items() if k != config.BACKEND_SETTING})
    monkeypatch.delenv(config.BACKEND_SETTING, raising=False)


# ── Choosing the backend (no database needed) ────────────────────────────────
def test_duckdb_is_the_default(no_env_file):
    from tangerine.repositories.factory import backend_name

    assert config.DEFAULT_BACKEND == "duckdb"
    assert backend_name() == "duckdb"


def test_the_setting_selects_the_backend(no_env_file, monkeypatch):
    from tangerine.repositories.factory import backend_name

    monkeypatch.setenv(config.BACKEND_SETTING, " Postgres ")
    assert backend_name() == "postgres"


def test_the_env_file_selects_it_too(no_env_file, monkeypatch):
    from tangerine.repositories.factory import backend_name

    monkeypatch.setattr(db, "_env_file", lambda: {config.BACKEND_SETTING: "postgres"})
    assert backend_name() == "postgres"


def test_an_argument_beats_the_setting(no_env_file, monkeypatch):
    from tangerine.repositories.factory import backend_name

    monkeypatch.setenv(config.BACKEND_SETTING, "postgres")
    assert backend_name("duckdb") == "duckdb"


def test_an_unknown_backend_is_refused(no_env_file, monkeypatch):
    from tangerine.repositories.factory import backend_name

    monkeypatch.setenv(config.BACKEND_SETTING, "mysql")
    with pytest.raises(ValueError, match="duckdb, postgres"):
        backend_name()


def test_unreachable_postgres_says_how_to_start_it(no_env_file, monkeypatch):
    """A closed port gives a clear message instead of a driver traceback (and never shows the password)."""
    from tangerine.repositories.factory import get_repository

    monkeypatch.setenv("TG_PG_HOST", "127.0.0.1")
    monkeypatch.setenv("TG_PG_PORT", "1")
    monkeypatch.setenv("TG_PG_APP_PASSWORD", "not-a-real-password")
    with pytest.raises(RuntimeError, match="docker compose up -d postgres") as e:
        get_repository("postgres")
    assert "not-a-real-password" not in str(e.value)


def test_both_backends_script_covers_every_test_that_uses_the_repo():
    """scripts/test_both_backends.py must run every test file that asks for the `repo` fixture."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("both", config.PROJECT_ROOT / "scripts" / "test_both_backends.py")
    both = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(both)
    users = set()
    for path in TESTS_DIR.glob("test_*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.FunctionDef):
                continue
            is_test_or_fixture = node.name.startswith("test_") or any(
                "fixture" in ast.unparse(d) for d in node.decorator_list)
            if is_test_or_fixture and any(a.arg == "repo" for a in node.args.args):
                users.add(f"tests/{path.name}")
    assert users and users <= set(both.TESTS), f"not run on both backends: {sorted(users - set(both.TESTS))}"


# ── The real thing ───────────────────────────────────────────────────────────
@pytest.mark.data
def test_factory_builds_duckdb_by_default(no_env_file):
    from tangerine.repositories.factory import get_repository

    assert get_repository().backend == "duckdb"


@pytest.mark.data
@pytest.mark.postgres
def test_factory_builds_postgres_when_set(no_env_file, monkeypatch):
    from tangerine.repositories.factory import get_repository

    monkeypatch.setenv(config.BACKEND_SETTING, "postgres")
    repo = get_repository()
    assert repo.backend == "postgres" and len(repo.account_ids()) == 4500


@pytest.fixture
def app_on(no_env_file, monkeypatch):
    """The real app (no dependency override), with its repository chosen by the setting."""
    from app.main import app, get_repo

    def start(backend: str) -> TestClient:
        monkeypatch.setenv(config.BACKEND_SETTING, backend)
        get_repo.cache_clear()
        return TestClient(app)
    yield start
    get_repo.cache_clear()


@pytest.mark.data
@pytest.mark.parametrize("backend", ["duckdb", pytest.param("postgres", marks=pytest.mark.postgres)])
def test_app_on_each_backend(app_on, backend):
    client = app_on(backend)
    assert client.get("/api/meta").json()["backend"] == backend
    r = client.get("/api/plan/72641")
    assert r.status_code == 200 and r.json()["account_id"] == 72641


@pytest.mark.data
@pytest.mark.postgres
def test_cli_gives_the_same_text_on_both_backends(no_env_file, capsys):
    from tangerine import cli

    out = {}
    for backend in ("duckdb", "postgres"):
        assert cli.main(["72641", "--shock", "job_loss_ei55", "--backend", backend]) == 0
        out[backend] = capsys.readouterr().out
    assert out["duckdb"] == out["postgres"] and "72641" in out["duckdb"]
