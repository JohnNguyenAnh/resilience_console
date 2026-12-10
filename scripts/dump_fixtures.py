"""Write tests/fixtures/profiles.json: three accounts copied from the warehouse for database-free engine tests.

    python scripts/dump_fixtures.py

Accounts (all in reports/showcase.md): 72641 comfortable saver, 61810 pensioner, 66692 negative buffer.
Only derived aggregates are written (the profile row, 12 monthly summary rows, the F10 zone quartiles),
never raw transaction rows. Re-run after a change to the profile or month columns.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tangerine import config  # noqa: E402
from tangerine.repositories.duckdb_repo import DuckDBRepository  # noqa: E402

ACCOUNTS = {72641: "comfortable saver", 61810: "pensioner", 66692: "negative buffer"}
MONTHS = 12
OUT = ROOT / "tests" / "fixtures" / "profiles.json"


def main() -> int:
    repo = DuckDBRepository(config.WAREHOUSE_PATH)
    data = {
        "as_of_month": repo.as_of_month,
        "accounts": {str(a): kind for a, kind in ACCOUNTS.items()},
        "profiles": {str(a): repo.get_profile(a) for a in ACCOUNTS},
        "months": {str(a): repo.recent_months(a, MONTHS) for a in ACCOUNTS},
        "zones": repo.zones(),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(data, indent=1, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT.relative_to(ROOT)} ({len(ACCOUNTS)} accounts, {MONTHS} months each)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
