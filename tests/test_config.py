"""Paths come from environment variables so CI, Docker and tests can point at other folders;
the build cutoff (as_of) does not."""
import importlib
from datetime import date

import pytest

from tangerine import config


def test_warehouse_dir_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("TANGERINE_WAREHOUSE_DIR", str(tmp_path))
    try:
        importlib.reload(config)
        assert config.WAREHOUSE_PATH == tmp_path / "tangerine.duckdb"
    finally:
        monkeypatch.undo()
        importlib.reload(config)


def test_data_dir_from_env(monkeypatch, tmp_path):
    monkeypatch.setenv("TANGERINE_DATA_DIR", str(tmp_path))
    try:
        importlib.reload(config)
        assert config.DATA_DIR == tmp_path
    finally:
        monkeypatch.undo()
        importlib.reload(config)


def test_data_dir_default_is_tangerine_data(monkeypatch):
    monkeypatch.delenv("TANGERINE_DATA_DIR", raising=False)
    try:
        importlib.reload(config)
        assert config.DATA_DIR == config.PROJECT_ROOT / "Tangerine" / "data"
    finally:
        monkeypatch.undo()
        importlib.reload(config)


# ── as_of_settings: the only way a build gets its cutoff ──

def test_default_is_the_full_data():
    assert config.as_of_settings() == (config.LAST_DATA_MONTH, config.REFERENCE_DATE)


def test_environment_does_not_change_the_default(monkeypatch):
    """Readers (app, CLI, tests) always open the default warehouse, so a stray env var must not
    turn the default build into an as-of build behind their backs."""
    monkeypatch.setenv("TANGERINE_AS_OF", "2024-06")
    assert config.as_of_settings() == (config.LAST_DATA_MONTH, config.REFERENCE_DATE)


@pytest.mark.parametrize("month, last_day", [("2024-06", date(2024, 6, 30)), ("2024-02", date(2024, 2, 29))])
def test_explicit_cutoff(month, last_day):
    assert config.as_of_settings(month) == (month, last_day)


@pytest.mark.parametrize("bad", ["2025-13", "2026-01", "abc", "2025", "2024-06-01", "2024-00"])
def test_bad_cutoff_rejected(bad):
    with pytest.raises(ValueError):
        config.as_of_settings(bad)
