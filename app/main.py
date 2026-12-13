"""FastAPI backend: serves the resilience engine and the resilience plan (look back + next 12 months) as JSON,
plus the HTML page.

Run:  python app/main.py                     (local Python; http://localhost:8000, or the next free port)
      docker compose up app                 (Docker; http://localhost:8000)
"""
from __future__ import annotations

import bisect
import sys
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path

# Make `app` and `tangerine` importable however this file is started (VS Code Run button, python app/main.py, uvicorn).
_ROOT = Path(__file__).resolve().parents[1]
for _p in (_ROOT / "src", _ROOT):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import os

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.plan import build_look_back, build_next_12_months
from tangerine import check_engine, config, engine, history
from tangerine.engine import PRESETS, Shock, UnknownAccount
from tangerine.repositories.factory import get_repository
from tangerine.repository import ProfileRepository

STATIC = Path(__file__).parent / "static"

# Quick-pick cards shown in the app. Bills and repairs are typed in as numbers instead (bills as % of H, which is
# the judges' rule, or $/month; repair in $). All presets stay in the engine for the findings and tests.
APP_PRESETS = ["no_shock", "job_loss_ei55"]
HORIZON_MONTHS = 12

# Rehearsed accounts from reports/showcase.md, offered as quick picks in the page.
SHOWCASE = {
    "Pensioner": 61810,
    "Volatile cash earner": 56404,
    "Defaulter with a balance slide": 59243,
    "Comfortable saver": 72641,
    "Negative buffer": 66692,
}

@lru_cache(maxsize=1)
def get_repo() -> ProfileRepository:
    """The one repository the app reads through, built on first use from the TANGERINE_BACKEND setting (DuckDB by
    default; on a fresh clone its warehouse is built first). Tests can swap it with app.dependency_overrides[get_repo]."""
    return get_repository()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Load the repository (DuckDB: building the warehouse first on a fresh clone) before serving, so no request
    # waits or races on it.
    get_repo()
    yield


app = FastAPI(
    title="Tangerine resilience plan",
    version="1.0",
    lifespan=lifespan,
    description="Know the customer, take a shock, make a plan. Interactive docs at /docs. Any front end (React, "
                "mobile, a notebook) can call these endpoints; judge numbers are returned unchanged beside ours.",
)
# Let other UIs (e.g. the React app in web/ on http://localhost:5173) call the API from the browser.
# Read-only GET API with no cookies or logins, so any origin is allowed; restrict with CORS_ORIGINS if deployed.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.environ.get("CORS_ORIGINS", "*").split(",")],
    allow_methods=["GET"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/meta")
def meta(repo: ProfileRepository = Depends(get_repo)) -> dict:
    """Presets (twist cards), showcase accounts, the number of accounts known and the backend serving them."""
    return {
        "presets": {name: PRESETS[name].describe() for name in APP_PRESETS},
        "showcase": SHOWCASE,
        "account_count": len(repo.account_ids()),
        "backend": repo.backend,
    }


@app.get("/api/accounts")
def accounts(repo: ProfileRepository = Depends(get_repo)) -> list[int]:
    """Every valid account_id (sorted). IDs are sparse (20111-99984), so the page offers these instead of guessing."""
    return repo.account_ids()


def nearest_accounts(account_id: int, ids: list[int], n: int = 4) -> list[int]:
    """The n valid account_ids (from the sorted list ids) closest to a number that isn't one."""
    i = bisect.bisect_left(ids, account_id)
    window = ids[max(0, i - n):i + n]
    return sorted(sorted(window, key=lambda a: abs(a - account_id))[:n])


@app.get("/api/plan/{account_id}")
def plan(
    account_id: int,
    preset: str | None = Query(None, description="A twist card name; overrides the sliders when given."),
    income_factor: float = Query(1.0, ge=0, le=1.5, description="Share of typical income still coming in."),
    duration_months: int | None = Query(None, ge=1, le=24, description="Months the income cut lasts."),
    bills_increase_pct: float = Query(0.0, ge=0, le=2, description="Household bills increase, 0.15 = +15%."),
    bills_increase_amount: float = Query(0.0, ge=0, le=100_000, description="Bills increase in dollars per month."),
    one_off_cost: float = Query(0.0, ge=0, le=1_000_000, description="One-off cost in dollars."),
    one_off_months_of_spending: float = Query(0.0, ge=0, le=12, description="One-off cost in months of spending."),
    target_months: int = Query(config.GOAL_DEFAULT_MONTHS,
                               description=f"Emergency-fund goal in months: one of {config.GOAL_MILESTONES_MONTHS}."),
    repo: ProfileRepository = Depends(get_repo),
) -> dict:
    """Engine result (judge numbers + ours), the 6-month look back and the 12-month plan for one account and shock."""
    if target_months not in config.GOAL_MILESTONES_MONTHS:
        raise HTTPException(422, f"target_months must be one of {list(config.GOAL_MILESTONES_MONTHS)}, "
                                 f"got {target_months}")
    if preset is not None:
        if preset not in PRESETS:
            raise HTTPException(400, f"Unknown preset {preset!r}. Choose one of: {', '.join(PRESETS)}")
        shock: Shock | str = preset
    else:
        shock = Shock(
            income_factor=income_factor,
            duration_months=duration_months,
            bills_increase_pct=bills_increase_pct,
            bills_increase_amount=bills_increase_amount,
            one_off_cost=one_off_cost,
            one_off_months_of_spending=one_off_months_of_spending,
        )
    try:
        result = engine.run(account_id, shock, repo, horizon=HORIZON_MONTHS, target_months=target_months)
    except UnknownAccount as e:
        suggestions = nearest_accounts(account_id, repo.account_ids())
        raise HTTPException(404, {"message": str(e), "suggestions": suggestions}) from None
    # Check-engine light (F10): the no-shock stress runway placed in the F10 test's zones, with the evidence.
    no_shock_stress = engine.stress_runway(repo.get_profile(account_id), "no_shock")
    result["check_engine"] = check_engine.light(no_shock_stress.months, repo)
    profile, months = repo.get_profile(account_id), history.recent_months(repo, account_id)
    figures = engine.plan_figures(profile, shock, months, horizon=HORIZON_MONTHS)
    look_back = build_look_back(result, months, engine.look_back(profile, months), figures)
    result["resilience_plan"] = {"look_back": look_back,
                                 "next_12_months": build_next_12_months(result, look_back, figures)}
    # Numbers the page shows next to its inputs and chart, so the browser does no money math.
    result["hints"] = {k: _round_money(figures[k]) for k in HINT_KEYS}
    return result


HINT_KEYS = ["bills_increase_amount", "bills_judges_card_amount", "lean_vs_typical_pct", "balance_kept_by_plan",
             "balance_kept_per_month"]


def _round_money(x: float | None) -> float | None:
    return None if x is None else round(x, 3)


if __name__ == "__main__":
    import socket

    import uvicorn

    def _free(p: int) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            return s.connect_ex(("127.0.0.1", p)) != 0

    if "PORT" in os.environ:
        port = int(os.environ["PORT"])
    else:  # 8000 if free; otherwise (e.g. the Docker app is running there) the next free port
        port = next(p for p in range(8000, 8011) if _free(p))
        if port != 8000:
            print("Port 8000 is busy (is the Docker app running? That copy is at http://localhost:8000).")
    print(f"Open http://localhost:{port}")
    uvicorn.run("app.main:app", host="127.0.0.1", port=port)
