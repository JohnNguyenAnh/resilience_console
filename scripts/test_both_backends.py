"""Run the app, API and engine tests once per backend: TANGERINE_BACKEND=duckdb, then TANGERINE_BACKEND=postgres.

    python scripts/test_both_backends.py            # both runs; exit 0 only if both pass
    python scripts/test_both_backends.py -x -k plan # extra arguments go to pytest

Needs the DuckDB warehouse and the Postgres marts (README "Local database"). TESTS must list every test file that
uses the `repo` fixture; tests/test_backend_switch.py checks that.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKENDS = ("duckdb", "postgres")
TESTS = [
    "tests/test_app.py",
    "tests/test_app_js.py",
    "tests/test_engine.py",
    "tests/test_engine_unit.py",
    "tests/test_plan_snapshot.py",
    "tests/test_backend_switch.py",
]


def main(extra: list[str]) -> int:
    results = {}
    for backend in BACKENDS:
        print(f"\n=== TANGERINE_BACKEND={backend} ===", flush=True)
        started = time.perf_counter()
        env = {**os.environ, "TANGERINE_BACKEND": backend}
        code = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS, *extra],
                              cwd=ROOT, env=env).returncode
        results[backend] = (code, time.perf_counter() - started)
    print("\n=== Summary ===")
    for backend, (code, seconds) in results.items():
        print(f"{backend:9s} {'PASSED' if code == 0 else f'FAILED (exit {code})'}  {seconds:.0f}s")
    return 0 if all(code == 0 for code, _ in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
