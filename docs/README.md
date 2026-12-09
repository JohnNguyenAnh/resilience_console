# docs/: what each file is

## Current (the portfolio rebuild)
| File | Use |
|---|---|
| `../CLAUDE.md` (repo root) | Rules Claude Code reads every session |
| `TARGET.md` | The goal: Advisor Console, stack, rules, and the decisions after the audit (§8). Source of truth |
| `BUILD-PLAN.md` | Roadmap of phases 0–9 and which phase is current |
| `superpowers/plans/` | Detailed step-by-step plan for each phase (one new file per phase) |
| `AUDIT-REPORT.md` | Snapshot of the code on Dec 9, 2026 (reference only) |
| `AUDIT-PROMPT.md` | The read-only instructions that produced the audit report (record) |

## Archive: datathon (Nov 2026)
History and background. Claude Code must **not** follow these as instructions: they describe the older DuckDB + Flask design, superseded by `TARGET.md`.

| File | What it is |
|---|---|
| `archive/datathon/tangerine-first-findings.md` | First EDA findings |
| `archive/datathon/DESIGN-stress-test-peers-watchlist.md` | Stress test + "people like you" + watchlist design and real-dip evidence (feature spec for Phase 3) |
| `archive/datathon/analysis/` | Scripts that produced the real-dip numbers (rebuild them as dbt models in Phase 3) |
| `archive/datathon/design-decisions.md` | Running log of datathon design decisions |
| `archive/datathon/CLAUDE-data-build.md`, `CLAUDE-app-build.md`, `CLAUDE-ui-build.md`, `FILE-MANIFEST.md` | Datathon build instructions (superseded) |
| `archive/datathon/GLOSSARY.md` | Plain-language finance and stats terms |
| `archive/datathon/DEMO-SCRIPT.md` | Datathon demo video script |
| `archive/datathon/DATATHON_README.md` | The datathon-era README (how the DuckDB version was run and explained) |
| `archive/datathon/HANDOFF.md`, `claude-datathon-rules.md`, `copilot-instructions.md` | Datathon-era agent handoff notes and AI-assistant rules (superseded by the root `CLAUDE.md`) |
| `archive/datathon/project-prototype.md` | The original datathon build spec |
| `archive/datathon/devpost_writeup.md` | The Devpost submission text |
| `archive/datathon/analysis/discovery_auc.ipynb` | Early AUC discovery notebook (superseded by `findings.py`) |
