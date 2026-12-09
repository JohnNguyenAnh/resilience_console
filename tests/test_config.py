"""Paths come from environment variables so CI, Docker and tests can point at other folders."""
import importlib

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
