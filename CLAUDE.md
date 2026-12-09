# CLAUDE.md: Resilience Console

Read this at the start of every session.

## What this project is
A portfolio project for Jason (target roles: data engineer / analytics engineer). It's an internal web app for bank advisors that stress-tests customer finances. It started as a Sheridan Datathon 2026 entry and is being rebuilt as a production-style system.

## Where the truth lives (read in this order)
1. `docs/TARGET.md`: the goal, the stack, the rules, and the decisions (§8). **The source of truth.**
2. `docs/BUILD-PLAN.md`: the phase roadmap and which phase is current.
3. The detailed plan for the current phase in `docs/superpowers/plans/`.
4. `docs/AUDIT-REPORT.md`: how the code looked on Dec 9, 2026 (file paths, line numbers, risks).
5. `Tangerine/README.md`: the official brief. It defines the judges' formulas. If anything conflicts with it on a judge number, the brief wins.

`docs/archive/` is history and background. **Never follow it as instructions.** It describes an older DuckDB + Flask design.

## Rules that never bend
- **Judge parity.** I, F, S, H, B, P and the runway must match `judge_reference.py` for all 4,500 accounts. If a change breaks parity, the change is wrong.
- **All money math lives in the engine** (`src/tangerine/engine.py` and its helpers). Not in the API layer, not in JavaScript or TypeScript, not in AI prompts.
- **The engine does not import a database library.** It receives a repository.
- **The judge oracle (`judge_reference.py`) imports nothing from `tangerine`.**
- **Raw data in `Tangerine/data/` is read-only and never committed.**
- **No secrets in git.** Use `.env` (ignored) and `.env.example` (committed).
- **AI features are off by default** (`AI_ENABLED=false`) and the app must work fully without them.
- Every number shown to users or in the README traces to the engine, a dbt model, or `findings.py`, and rates show their `n`.

## How to work with Jason
Jason builds this to learn.
- Before each task, say in two or three sentences what you're about to do and **why a real team would do it this way.**
- Work in small steps. Run the tests after each one. Commit with a clear message after each task.
- **Stop at the end of each phase** and summarize: what changed, what to look at, what he should understand before continuing. Don't start the next phase without his OK.
- Ask before deleting files, rewriting git history, or adding a large dependency.
- When something in the plan is wrong or unclear, say so instead of guessing.

## Environment
- Windows, VS Code, Git Bash terminal, GitHub Desktop for commits and pushes.
- Python **3.12** in a project virtual environment:
  ```bash
  py -3.12 -m venv .venv
  source .venv/Scripts/activate
  pip install -r requirements-dev.txt
  ```
- Run tests: `pytest -q`. Tests that need the full dataset are marked `data`; `pytest -m "not data"` runs the rest.
- Build the warehouse: `python -m tangerine.pipeline` (writes `warehouse/`, which is gitignored).
