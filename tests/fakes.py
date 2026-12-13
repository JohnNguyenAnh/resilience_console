"""Test doubles. InMemoryRepository serves the engine from plain dicts: no database, no warehouse."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tangerine.repository import UnknownAccount, account_key

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "profiles.json"


class InMemoryRepository:
    """A ProfileRepository over dicts, e.g. the fixtures written by scripts/dump_fixtures.py."""

    backend = "in-memory"

    def __init__(self, profiles: dict[int, dict], months: dict[int, list[dict]], zones: list[dict],
                 as_of_month: str = "2025-12"):
        self.as_of_month = as_of_month
        self._profiles = {int(k): dict(v) for k, v in profiles.items()}
        self._months = {int(k): [dict(r) for r in v] for k, v in months.items()}
        self._zones = [dict(z) for z in zones]

    def get_profile(self, account_id: Any) -> dict:
        key = account_key(account_id)
        if key not in self._profiles:
            raise UnknownAccount(f"account_id {key} is not in the data ({len(self._profiles):,} accounts known)")
        return dict(self._profiles[key])

    def account_ids(self) -> list[int]:
        return sorted(self._profiles)

    def recent_months(self, account_id: int, n: int = 6) -> list[dict]:
        return [dict(r) for r in self._months.get(account_key(account_id), [])[-n:]] if n > 0 else []

    def zones(self) -> list[dict]:
        return [dict(z) for z in self._zones]


def fixture_repository() -> InMemoryRepository:
    """The three fixture accounts (normal, pensioner, negative buffer) from tests/fixtures/profiles.json."""
    data = json.loads(FIXTURES.read_text(encoding="utf-8"))
    return InMemoryRepository(data["profiles"], data["months"], data["zones"], data["as_of_month"])
