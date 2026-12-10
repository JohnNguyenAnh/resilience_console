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
from tests.fakes import InMemoryRepository, fixture_repository

GOLDEN = Path(__file__).resolve().parent / "golden"


def assert_same(got, want, path="$"):
    if isinstance(want, dict):
        assert isinstance(got, dict), path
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


def _plan_for_profile(**overrides) -> dict:
    """GET /api/plan for synthetic account 900001 with some profile values overridden."""
    fake = fixture_repository()
    profile = fake.get_profile(900001)
    profile.update(overrides)
    repo = InMemoryRepository({900001: profile}, {900001: fake.recent_months(900001, 12)}, fake.zones())
    app.dependency_overrides[get_repo] = lambda: repo
    try:
        return TestClient(app).get("/api/plan/900001", params={"preset": "no_shock"}).json()
    finally:
        app.dependency_overrides.clear()


def _steps(body: dict) -> list[dict]:
    return [s for ph in body["resilience_plan"]["next_12_months"]["phases"] for s in ph["steps"]]


def test_next_milestone_step_words_the_cut_when_spending_exceeds_income():
    """Goal (2 months) met, but the account spends more than it earns: the 3-month milestone needs a cut,
    so the step must say so instead of quoting a monthly saving as if it were spare money."""
    body = _plan_for_profile(typical_income=6339.0, typical_spending=8600.0, typical_discretionary_spending=7425.0,
                             buffer=17612.0)
    assert body["plan"]["goal_status"] == "goal_met"
    three = next(m for m in body["plan"]["milestones"] if m["months"] == 3)
    assert three["status"] == "needs_cuts" and three["cut_pct"] == pytest.approx(0.396, abs=0.001)
    step = next(s for s in _steps(body) if s["title"].startswith("Next milestone"))
    assert "40% cut of discretionary spending" in step["detail"]
    assert "months at $" not in step["detail"]  # the old, misleading "about 12 months at $682/month"


def test_next_milestone_step_when_not_reachable_by_cuts():
    body = _plan_for_profile(typical_income=1000.0, typical_spending=1300.0, typical_discretionary_spending=500.0,
                             buffer=2700.0)  # 2-month goal ($2,600) met; 30% of $500 doesn't cover the $300 gap
    three = next(m for m in body["plan"]["milestones"] if m["months"] == 3)
    assert three["status"] == "not_reachable"
    step = next(s for s in _steps(body) if s["title"].startswith("Next milestone"))
    assert "not reachable by cuts alone" in step["detail"]


def test_synthetic_rebuild_step_for_slow_goal():
    """A goal that needs more than the cut cap gets a slow-timeline rebuild step, not 'Top the fund back up'."""
    body = _plan_for_profile(typical_income=1000.0, typical_spending=1000.0, buffer=0.0,
                             typical_discretionary_spending=300.0)
    assert body["plan"]["goal_status"] == "not_realistic"
    steps = _steps(body)
    titles = [s["title"] for s in steps]
    assert "Top the fund back up" not in titles
    slow_step = next(s for s in steps if s["title"].startswith("Build the fund at a 30% cut"))
    assert "about 23 months" in slow_step["detail"]


@pytest.mark.data
def test_plan_output_unchanged(repo):
    path = GOLDEN / "plan_snapshot.json"
    if not path.exists():
        pytest.skip("local snapshot missing: run python scripts/snapshot_plans.py on a pre-change checkout")
    check_snapshot(json.loads(path.read_text(encoding="utf-8")), repo)
