"""Recent month-by-month history per account, for the app's "look back" step.

The rows come from the ProfileRepository (marts.fact_account_month in the warehouse), unchanged.
"""
from __future__ import annotations

from typing import Any

from tangerine.repository import ProfileRepository

LOOK_BACK_MONTHS = 6


def recent_months(repo: ProfileRepository, account_id: int) -> list[dict[str, Any]]:
    """The account's last LOOK_BACK_MONTHS months of data, oldest first (fewer if history is shorter)."""
    return repo.recent_months(int(account_id), LOOK_BACK_MONTHS)
