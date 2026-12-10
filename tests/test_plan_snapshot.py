"""The /api/plan output must not change while its arithmetic moves into the engine.

Snapshots come from scripts/snapshot_plans.py, taken before the refactor:
- plan_snapshot_synthetic.json: the 3 synthetic fixture accounts (committed, runs in CI);
- plan_snapshot.json: 50 real accounts (gitignored: real data stays local; skipped if missing).
Floats compare within 0.005. The `hints` key is new and checked separately.
"""
import json
import math
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app, get_repo
from tests.fakes import fixture_repository

GOLDEN = Path(__file__).resolve().parent / "golden"
IGNORED_KEYS = {"hints"}


def assert_same(got, want, path="$"):
    if isinstance(want, dict):
        assert isinstance(got, dict), path
        got = {k: v for k, v in got.items() if k not in IGNORED_KEYS}
        assert set(got) == set(want), f"{path}: keys differ: {set(got) ^ set(want)}"
        for k in want:
            assert_same(got[k], want[k], f"{path}.{k}")
    elif isinstance(want, list):
        assert isinstance(got, list) and len(got) == len(want), path
        for i, (g, w) in enumerate(zip(got, want)):
            assert_same(g, w, f"{path}[{i}]")
    elif isinstance(want, float) and not isinstance(want, bool):
        # The API rounds money to cents. Two builds of the same data can differ by
        # ~1e-12 (DuckDB float summation order), which can flip a value sitting on
        # a half-cent boundary by one cent (e.g. 2673.4849999 vs 2673.485).
        # Allow exactly one display-rounding step, nothing more.
        assert isinstance(got, (int, float)) and math.isclose(got, want, abs_tol=0.01 + 1e-9), f"{path}: {got} != {want}"
    else:
        assert got == want, f"{path}: {got!r} != {want!r}"


def check_snapshot(snapshot: dict, repo) -> None:
    app.dependency_overrides[get_repo] = lambda: repo
    try:
        client = TestClient(app)
        for key, want in snapshot.items():
            account_id, preset = key.split("/")
            got = client.get(f"/api/plan/{account_id}", params={"preset": preset}).json()
            assert_same(got, want, key)
    finally:
        app.dependency_overrides.clear()


def test_synthetic_plan_output_unchanged():
    snapshot = json.loads((GOLDEN / "plan_snapshot_synthetic.json").read_text(encoding="utf-8"))
    check_snapshot(snapshot, fixture_repository())


def test_synthetic_api_returns_hints():
    fake = fixture_repository()
    app.dependency_overrides[get_repo] = lambda: fake
    try:
        client = TestClient(app)
        for account_id in fake.account_ids():
            hints = client.get(f"/api/plan/{account_id}", params={"preset": "bills_up_15"}).json()["hints"]
            H = fake.get_profile(account_id)["typical_household_bills"]
            assert hints["bills_increase_amount"] == pytest.approx(0.15 * H, abs=0.01)
            assert set(hints) >= {"bills_increase_amount", "bills_judges_card_amount",
                                  "lean_vs_typical_pct", "balance_kept_by_plan"}
    finally:
        app.dependency_overrides.clear()


@pytest.mark.data
def test_plan_output_unchanged(repo):
    path = GOLDEN / "plan_snapshot.json"
    if not path.exists():
        pytest.skip("local snapshot missing: run python scripts/snapshot_plans.py on a pre-change checkout")
    check_snapshot(json.loads(path.read_text(encoding="utf-8")), repo)
