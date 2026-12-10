"""Engine tests on an in-memory repository: no database, no dataset, so they run in CI.

Fixture accounts (tests/fixtures/profiles.json, from scripts/dump_fixtures.py):
72641 = comfortable saver, 61810 = pensioner, 66692 = negative buffer (all in reports/showcase.md).
"""
import pytest

from tangerine import engine
from tangerine.engine import PRESETS, UnknownAccount
from tests.fakes import fixture_repository

NORMAL, PENSIONER, NEGATIVE = 72641, 61810, 66692


@pytest.fixture(scope="module")
def repo():
    return fixture_repository()


def test_fixture_has_the_three_accounts(repo):
    assert repo.account_ids() == sorted([NORMAL, PENSIONER, NEGATIVE])


def test_run_unknown_account_raises(repo):
    with pytest.raises(UnknownAccount):
        engine.run(99999, PRESETS["job_loss_ei55"], repo)


def test_run_non_numeric_account_raises(repo):
    with pytest.raises(UnknownAccount):
        engine.run("not-a-number", "no_shock", repo)


@pytest.mark.parametrize("preset", list(PRESETS))
def test_negative_buffer_runway_zero(repo, preset):
    assert engine.run(NEGATIVE, preset, repo)["judge_runway"]["months"] == 0.0


def test_pensioner_note_present(repo):
    notes = engine.run(PENSIONER, "job_loss_ei55", repo)["notes"]
    assert any("Pensioner" in n and "may not apply" in n for n in notes)


def test_normal_account_runs_every_preset(repo):
    for preset in PRESETS:
        result = engine.run(NORMAL, preset, repo)
        assert result["account_id"] == NORMAL
        assert result["profile"]["typical_income"] > 0


@pytest.mark.data
@pytest.mark.parametrize("preset", list(PRESETS))
def test_run_matches_duckdb(repo, preset):
    """The fixtures are a faithful copy: same run() output as straight from the warehouse."""
    from tangerine import config
    from tangerine.repositories.duckdb_repo import DuckDBRepository

    duck = DuckDBRepository(config.WAREHOUSE_PATH)
    for account_id in (NORMAL, PENSIONER, NEGATIVE):
        assert engine.run(account_id, preset, repo) == engine.run(account_id, preset, duck)
