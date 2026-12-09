# AUDIT-PROMPT.md: instructions for Claude Code

Read this whole file before doing anything.

## Your job
Audit this repository and compare it with the goals in `docs/TARGET.md`. Produce **one** file, `docs/AUDIT-REPORT.md`, that maps what to **keep, adapt, replace, cut and add**. Jason will review and approve it before any build work starts.

## Guiding principle: reuse first
Most of the existing work is expected to carry over. Default every component to **Keep** or **Adapt**. Recommend **Replace** or **Cut** only with a concrete reason (it cannot meet a requirement in `docs/TARGET.md`, it is broken, or adapting would cost more than rewriting), and state that reason. For each Adapt, describe the smallest change that gets it to the target. Highlight logic that must be preserved exactly (judge formula, engine, findings).

## Hard rules
- **Read-only.** Do not modify, move, delete or create any file except `docs/AUDIT-REPORT.md`. No refactors, no "quick fixes", no dependency installs into the project, no commits.
- You may run read-only commands (listing, `git log`, `grep`) and the existing test suite. If running something would write files inside the repo (e.g. a pipeline build), say so in the report instead of running it.
- **Do not trust the existing docs** (`CLAUDE.md`, `CLAUDE-app-build.md`, `FILE-MANIFEST.md`, etc.). They are known to have drifted from the code. Discover the real structure from the files themselves, and record where docs and code disagree.
- If something is unclear, write it under "Open questions". Do not guess and do not ask mid-audit. Finish the report, then stop.

## Steps

### 1. Inventory what actually exists
- Full directory tree (skip `.git`, virtualenvs, caches, `node_modules`, data files). Note file sizes for data and database files.
- `git log --oneline | head -30` and the current branch. Note uncommitted changes.
- Languages, frameworks and dependencies actually used (`requirements.txt`, `pyproject.toml`, `Dockerfile`, compose files, `Makefile`).
- Where the data lives: raw CSVs, Parquet, DuckDB files. Which are gitignored.

### 2. Understand how it works today
For each component, find its files and write 2–4 lines on what it does:
- ingest / pipeline
- SQL models (list each layer and model)
- the engine (financial logic): entry points, and whether it imports any database library
- the judge-formula oracle and parity tests
- the web app (framework, routes, frontend)
- findings / notebooks / charts
- Docker, Makefile, CI

### 3. Check health
- Run the test suite. Report: total, passed, failed, skipped, runtime. Quote failures briefly.
- Note anything that cannot run and why (missing data, missing warehouse file, etc.).

### 4. Specific checks
Answer each one with evidence (file + line):
1. Does the engine contain all money math, with none in the web layer or JavaScript?
2. Is the judge oracle independent (no imports of engine or repo)?
3. **Portability to PostgreSQL:** list every DuckDB-specific SQL function or syntax in the SQL models (e.g. `quantile_cont`, `read_csv`, `read_parquet`, `CREATE OR REPLACE TABLE`, list/struct types, `QUALIFY`) and its PostgreSQL equivalent.
4. Which parts of `DESIGN-stress-test-peers-watchlist.md` (income type, buffer months, real dips, dip risk, heads-up, peer line, watchlist, backtest) already exist, partly exist, or are missing?
5. Is the `as_of_date` seam implemented?
6. Any secrets, keys or personal data in the repo or its git history?
7. Test coverage of edge cases: pensioners, negative buffer, zero income, unknown account.

### 5. Map current → target
A table covering **every** current component and **every** item in `docs/TARGET.md`:

| Item | Today | Target | Decision | Why | Effort (S/M/L) |
|---|---|---|---|---|---|

Decision is one of:
- **Keep**: works as is in the target
- **Adapt**: keep the logic, change the wrapper (e.g. SQL → dbt model, DuckDB → Postgres)
- **Replace**: same purpose, new technology (e.g. Flask → FastAPI)
- **Cut**: no longer needed. Say whether to delete or archive
- **Add**: does not exist yet

Things that must be preserved through any change: the judge-formula parity, the engine's purity, the findings numbers.

### 6. Risks and proposed order
- Top risks (things most likely to break parity, eat time, or cost money), each with a mitigation.
- A proposed phase order from the current state to the target. Each phase must end runnable and testable. Rough size per phase.

## Report format (`docs/AUDIT-REPORT.md`)
```
# Audit report: <date>
## 1. Summary (10 lines max: state of the repo, health, roughly what share of the existing code carries over, the 3 biggest changes)
## 2. What exists today (inventory + how it works)
## 3. Test results
## 4. Specific checks (numbered answers 1–7)
## 5. Current → target map (the table)
## 6. Docs vs code drift
## 7. Risks and mitigations
## 8. Proposed phase order
## 9. Open questions for Jason
```
Write plainly. Jason is learning, so for each Replace or Adapt decision, add one sentence on *why* a real team would make that change.

When the report is written, stop and tell Jason it is ready for review.
