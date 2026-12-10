"""The dbt thresholds seed is generated from config.THRESHOLDS and must never drift from it. Needs no data."""
import csv
import io

from scripts.export_thresholds_seed import SEED_PATH, seed_csv
from tangerine import config


def test_seed_matches_config():
    """The committed CSV equals what export_thresholds_seed.py writes (line endings aside: git may add CRLF)."""
    assert SEED_PATH.read_text(encoding="utf-8").splitlines() == seed_csv().splitlines()


def test_seed_holds_every_threshold():
    rows = list(csv.DictReader(io.StringIO(seed_csv())))
    assert [r["threshold_name"] for r in rows] == list(config.THRESHOLDS)
    for r in rows:
        assert float(r["threshold_value"]) == float(config.THRESHOLDS[r["threshold_name"]][0])
        assert r["meaning"] == config.THRESHOLDS[r["threshold_name"]][1]
