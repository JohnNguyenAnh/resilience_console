"""Run the engine for one account from the command line.

    python -m tangerine.cli 72641 --shock job_loss_ei55

Builds the warehouse first if it is missing, then reads it through a DuckDBRepository.
"""
from __future__ import annotations

import argparse
import sys

from tangerine import config, engine, pipeline
from tangerine.repositories.duckdb_repo import DuckDBRepository


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the engine for one account.")
    parser.add_argument("account_id", type=int)
    parser.add_argument("--shock", default="job_loss_ei55", choices=list(engine.PRESETS))
    args = parser.parse_args(argv)
    pipeline.ensure_warehouse()
    repo = DuckDBRepository(config.WAREHOUSE_PATH)
    try:
        result = engine.run(args.account_id, args.shock, repo)
    except engine.UnknownAccount as e:
        print(e, file=sys.stderr)
        return 1
    print(engine.summary_text(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
