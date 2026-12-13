"""Shared test setup: make `tangerine` importable and make sure the warehouse exists."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tangerine import config, pipeline  # noqa: E402


@pytest.fixture(scope="session")
def data_dir():
    """The raw CSV folder. Passed to the judge oracle, which imports nothing from tangerine."""
    return config.DATA_DIR


@pytest.fixture(scope="session")
def warehouse():
    """Build the warehouse once if it is missing (e.g. a fresh clone)."""
    if not config.WAREHOUSE_PATH.exists():
        pipeline.build()
    return config.WAREHOUSE_PATH


@pytest.fixture(scope="session")
def repo(warehouse):
    """The repository the engine and app tests read through, loaded once per session: DuckDB by default, Postgres
    with TANGERINE_BACKEND=postgres. scripts/test_both_backends.py runs these tests once with each."""
    from tangerine.repositories.factory import get_repository

    return get_repository()


@pytest.fixture(autouse=True)
def _warehouse_for_data_tests(request):
    """Only tests marked `data` need the warehouse; the rest must run with no dataset (CI)."""
    if request.node.get_closest_marker("data"):
        request.getfixturevalue("warehouse")


@pytest.fixture(scope="session")
def con(warehouse):
    c = pipeline.connect(read_only=True)
    yield c
    c.close()
