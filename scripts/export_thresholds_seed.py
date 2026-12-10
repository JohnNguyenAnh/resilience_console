"""Write dbt/seeds/config_thresholds.csv from config.THRESHOLDS (the one place thresholds are defined).

    python scripts/export_thresholds_seed.py

Configuration, not data: safe to commit. tests/test_thresholds_seed.py fails if the CSV and config drift.
The column types are declared in dbt/seeds/_seeds.yml, so dbt never guesses them from the CSV.
"""
from __future__ import annotations

import csv
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tangerine import config  # noqa: E402

SEED_PATH = ROOT / "dbt" / "seeds" / "config_thresholds.csv"
COLUMNS = ["threshold_name", "threshold_value", "meaning"]


def seed_csv() -> str:
    """The seed's text: one row per threshold, in config order; values as Python floats (18 -> 18.0)."""
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(COLUMNS)
    for name, (value, meaning) in config.THRESHOLDS.items():
        writer.writerow([name, repr(float(value)), meaning])
    return out.getvalue()


def main() -> int:
    SEED_PATH.parent.mkdir(parents=True, exist_ok=True)
    SEED_PATH.write_text(seed_csv(), encoding="utf-8", newline="\n")
    print(f"Wrote {SEED_PATH.relative_to(ROOT)} ({len(config.THRESHOLDS)} thresholds)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
