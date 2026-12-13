"""Run the engine for one account from the command line.

    python -m tangerine.cli 72641 --shock job_loss_ei55 [--backend postgres]

Reads through the repository the TANGERINE_BACKEND setting chooses (DuckDB by default, built first if missing).
"""
from __future__ import annotations

import argparse
import sys

from tangerine import config, engine
from tangerine.repositories.factory import get_repository


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the engine for one account.")
    parser.add_argument("account_id", type=int)
    parser.add_argument("--shock", default="job_loss_ei55", choices=list(engine.PRESETS))
    parser.add_argument("--backend", choices=list(config.BACKENDS), default=None,
                        help=f"default: the {config.BACKEND_SETTING} setting, else {config.DEFAULT_BACKEND}")
    args = parser.parse_args(argv)
    try:
        repo = get_repository(args.backend)
    except (RuntimeError, ValueError) as e:
        print(e, file=sys.stderr)
        return 1
    try:
        result = engine.run(args.account_id, args.shock, repo)
    except engine.UnknownAccount as e:
        print(e, file=sys.stderr)
        return 1
    print(engine.summary_text(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
