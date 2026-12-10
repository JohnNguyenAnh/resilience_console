"""Save /api/plan responses as golden snapshots, to prove a refactor changes no output.

    python scripts/snapshot_plans.py            # both snapshots
    python scripts/snapshot_plans.py --synthetic # only the synthetic one (no warehouse needed)

Writes:
- tests/golden/plan_snapshot.json            50 REAL accounts (seed 42, always incl. 61810, 66692, 72641)
                                             x presets no_shock, job_loss_ei55. Contains real dataset
                                             values, so it is gitignored and stays on this machine.
- tests/golden/plan_snapshot_synthetic.json  the 3 synthetic fixture accounts (tests/fixtures) x the same
                                             presets. Committed; checked in CI.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (ROOT / "src", ROOT):
    sys.path.insert(0, str(p))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app, get_repo  # noqa: E402
from tests.fakes import fixture_repository  # noqa: E402

PRESETS = ["no_shock", "job_loss_ei55"]
ALWAYS = [61810, 66692, 72641]
GOLDEN = ROOT / "tests" / "golden"
REAL_PATH = GOLDEN / "plan_snapshot.json"
SYNTHETIC_PATH = GOLDEN / "plan_snapshot_synthetic.json"


def real_accounts(ids: list[int], n: int = 50, seed: int = 42) -> list[int]:
    rest = [a for a in ids if a not in ALWAYS]
    return sorted(ALWAYS + random.Random(seed).sample(rest, n - len(ALWAYS)))


def snapshot(repo, accounts: list[int]) -> dict:
    app.dependency_overrides[get_repo] = lambda: repo
    try:
        client = TestClient(app)
        out = {}
        for account_id in accounts:
            for preset in PRESETS:
                r = client.get(f"/api/plan/{account_id}", params={"preset": preset})
                r.raise_for_status()
                out[f"{account_id}/{preset}"] = r.json()
        return out
    finally:
        app.dependency_overrides.clear()


def write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote {path.relative_to(ROOT)} ({len(data)} responses)")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--synthetic", action="store_true", help="only the synthetic snapshot")
    args = parser.parse_args()
    fake = fixture_repository()
    write(SYNTHETIC_PATH, snapshot(fake, fake.account_ids()))
    if not args.synthetic:
        from tangerine import config, pipeline
        from tangerine.repositories.duckdb_repo import DuckDBRepository

        pipeline.ensure_warehouse()
        repo = DuckDBRepository(config.WAREHOUSE_PATH)
        write(REAL_PATH, snapshot(repo, real_accounts(repo.account_ids())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
