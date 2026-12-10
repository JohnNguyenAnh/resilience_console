"""app/static/app.js must render real /api/plan responses without a JavaScript error.

No browser needed: tests/js/render_smoke.js runs the page script in Node with a fake DOM and calls
render() for the synthetic fixture accounts under several shocks, in both chart views. This catches
ReferenceErrors such as a variable removed in a refactor but still used further down.
Runs in CI (GitHub's ubuntu runners have Node); skipped locally only if Node is missing.
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app, get_repo
from tests.fakes import fixture_repository

ROOT = Path(__file__).resolve().parents[1]
APP_JS = ROOT / "app" / "static" / "app.js"
HARNESS = ROOT / "tests" / "js" / "render_smoke.js"
SHOCKS = [
    {"preset": "no_shock"},
    {"preset": "job_loss_ei55"},
    {"preset": "bills_up_15"},
    {"preset": "furnace_1_month"},
    {"income_factor": 0.55, "duration_months": 6, "bills_increase_amount": 250, "one_off_cost": 4000},
]


@pytest.fixture(scope="module")
def node():
    exe = shutil.which("node")
    if exe is None:
        if os.environ.get("CI"):
            pytest.fail("Node is required in CI for the app.js smoke test")
        pytest.skip("Node is not installed")
    return exe


def test_app_js_renders_every_response(node, tmp_path):
    fake = fixture_repository()
    app.dependency_overrides[get_repo] = lambda: fake
    try:
        client = TestClient(app)
        responses = {
            "meta": client.get("/api/meta").json(),
            "accounts": client.get("/api/accounts").json(),
            "plans": [client.get(f"/api/plan/{a}", params=s).json() for a in fake.account_ids() for s in SHOCKS],
        }
    finally:
        app.dependency_overrides.clear()
    path = tmp_path / "responses.json"
    path.write_text(json.dumps(responses), encoding="utf-8")
    run = subprocess.run([node, str(HARNESS), str(APP_JS), str(path)], capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr or run.stdout
