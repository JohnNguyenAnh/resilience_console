# CLAUDE-app-build.md — Tangerine Resilience Engine · Web App (Flask)

Build the **delivery layer** for the resilience engine: a Flask JSON API and one hand-built page that renders it.

This is not "the front end." The backend is split across both files, and the heavier half is already specified in `CLAUDE.md`:

| Layer | Where it is specified |
|---|---|
| Storage — DuckDB warehouse, raw → staging → marts | `CLAUDE.md` P1–P3 |
| Data access — `repo.py`, the `ProfileRepo` seam | `CLAUDE.md` P3 |
| **Business logic — `engine.py`, every calculation** | `CLAUDE.md` P4 |
| Tests — parity oracle, 4,500-account sweep | `CLAUDE.md` P4 |
| **API — Flask routes, validation, JSON** | this file, A0–A1 |
| Serving — gunicorn, Docker | this file, §13 |
| UI — HTML, CSS, chart | this file, A2–A7 |

`engine.py` is the backend in any meaningful sense. Flask is roughly 150 lines that validate an id, call `run()`, and serialize the result — deliberately thin, because logic in the web layer is logic the parity tests do not cover.

**Prerequisite:** Phases P0–P4 of `CLAUDE.md` must be done. `tangerine.engine.run(account_id, shock)` must exist and pass its tests. This app adds **no** financial logic — if you find yourself computing a dollar figure in Python here or in JavaScript, stop: it belongs in `engine.py`.

Read this whole file before writing code. Build phase by phase (§11), ugly-but-working before styled.

---

## 1. Scope

The three things the brief requires, on one screen:

1. **Know the customer** — income, bills and fixed costs, savings buffer, months of runway, for any `account_id`.
2. **Take a shock** — job loss with EI, higher bills, a surprise repair, or a mix, with adjustable size.
3. **Make a plan** — a goal plan and a backup plan, both from that customer's own numbers.

Out of scope: authentication, user accounts, saved sessions, multi-page routing, any npm/webpack/node build step, React. Everything comes from a CDN.

## 2. Decisions already made

Defaults applied where no preference was given — change any of these if the team disagrees, but change them deliberately:

| Decision | Choice |
|---|---|
| Framework | Flask, hand-built HTML page. Not Streamlit (its whole-script reruns flicker during a live demo) |
| Before/after | Two numeric columns side by side, always both visible |
| Twist entry | Preset buttons **and** sliders. Buttons for speed under pressure, sliders to satisfy "change the size of the shock" |
| Chart horizon | Fixed 24 months. A fixed axis keeps slopes comparable between accounts; a dynamic axis makes every account look alike |
| AI card reader | Optional extra, built last, behind the sliders. Must degrade invisibly if offline |
| Cloud backup | Commit a marts-only DuckDB file (4,500 rows, a few hundred KB) so a deployed fallback works |
| Rehearsal | Random button prominent; the five showcase accounts in a collapsed panel |

**Naming:** give the tool its own name in the page title. Do not reproduce Tangerine's logo or wordmark — credit the track in the README and the write-up instead.

## 3. The governing constraint

This is a **demo instrument**, not a consumer product. A judge who has never seen it will use it for three minutes while you talk over it, probably on a projector.

- **Nothing below the fold.** At 1366×768 every element in §6 must be visible without scrolling. Anything that scrolls does not exist during the demo.
- **Legible across a room.** Body text never below 15px; the runway figure dominates.
- **No navigation.** One screen. The twist changes all three sections at once, so tabs would force you to click mid-sentence.
- **One-click reset** back to baseline between accounts.
- **Never blank.** While fetching, keep the previous numbers and chart on screen and dim them slightly. A flash of empty state reads as a crash.

## 4. Architecture

```
browser (one HTML page)
    │  fetch JSON
    ▼
Flask (src/tangerine/web/app.py)
    │  from tangerine.engine import run
    ▼
engine.py  →  ProfileRepo  →  DuckDBRepo  →  warehouse/tangerine.duckdb
```

Flask is a thin wrapper. It validates input, calls the engine, returns JSON. All arithmetic stays in Python so parity with the judges' answer key is preserved in exactly one place.

Files:
```
src/tangerine/web/
├── app.py              # Flask app, routes, input validation
├── static/
│   ├── app.js          # fetch + render + chart
│   └── app.css         # the visual system in §7
└── templates/
    └── index.html      # the single page
```

Run with `flask --app tangerine.web.app run` in development; gunicorn in Docker.

### Backend details that bite

**Connection and cache.** Open the DuckDB file **read-only** (`duckdb.connect(path, read_only=True)`) once at startup and hold it. DuckDB allows one writer but many concurrent readers, so a read-only connection can never lock the file or collide with a pipeline rebuild. Load all 4,500 profiles into memory at startup — it is a few hundred KB — so no request ever waits on a query.

**Run one gunicorn worker** for the demo (`-w 1`). Each worker gets its own connection and its own cache, so multiple workers mean the first request to each one is slower. One worker is plenty for a single judge clicking, and it makes latency uniform.

**Logging.** Log one line per request: timestamp, account_id, the shock parameters, the resulting runway, and elapsed ms. Two reasons — you can prove afterwards what the engine returned for the account a judge picked, and if something looks wrong mid-demo the terminal tells you whether the request even arrived. Log to stdout, not a file.

**Fail loudly at startup, never mid-demo.** On boot, check the warehouse file exists, has `mart_customer_profile`, and holds 4,500 rows. If not, exit with a clear message. A missing warehouse should break `docker compose up`, not the first judge's click.

## 5. API contract

Build this first and verify it with `curl` before writing any HTML. If the data side is owned by a teammate, this is the integration seam — agree it before either of you starts.

| Route | Returns |
|---|---|
| `GET /` | the page |
| `GET /api/health` | `{"ok": true, "accounts": 4500, "warehouse_built_at": "..."}` |
| `GET /api/random` | `{"account_id": 20985}` |
| `GET /api/presets` | the twist presets, so the UI renders buttons from Python — never hardcode preset values in JS |
| `GET /api/showcase` | the five rehearsal accounts with a one-line label each |
| `POST /api/run` | the full result below |

`POST /api/run` request:
```json
{
  "account_id": 20985,
  "shock": {
    "income_factor": 0.55,
    "duration_months": 6,
    "income_after_months": 0.0,
    "bills_increase_pct": 0.15,
    "one_off_cost": 0,
    "one_off_months_of_spending": 0
  }
}
```

Response — mirror `engine.run()` exactly, add nothing:
```json
{
  "account_id": 20985,
  "customer": { "age": 41, "district_name": "...", "n_months": 38,
                "first_month": "2022-11", "last_month": "2025-12" },
  "profile": { "I": 8872.83, "F": 2839.27, "S": 8226.83,
               "H": 2792.70, "B": 18775.08, "P": 0.0, "D": 4120.11 },
  "flags": [ { "code": "volatile", "label": "Volatile income",
               "severity": "warn", "detail": "Income swings 97% month to month" } ],
  "notes": [ "Loan ends 2027-03, freeing $0/month" ],
  "baseline": { "runway_months": null, "label": "No shortfall",
                "income": 8872.83, "spending": 8226.83, "gap": -646.00 },
  "shocked":  { "runway_months": 5.0, "label": "5.0 months",
                "income": 4880.06, "spending": 8645.74, "gap": 3765.68,
                "buffer_left": 18775.08, "runs_out_on": "2026-04",
                "severity": "serious" },
  "stress":   { "runway_months": 3.2, "label": "3.2 months" },
  "simulation": [ { "month_idx": 0, "month": "2026-01",
                    "baseline_balance": 18775.08, "shocked_balance": 15009.40 } ],
  "plan": {
    "goal":   { "target_buffer": 49360.98, "target_months": 6,
                "monthly_saving": 650, "months_to_goal": 14,
                "headline": "Save $650 a month to reach six months of cover by Jan 2027",
                "already_met": false },
    "backup": { "cut_from": "discretionary", "cut_amount": 1236.03, "cut_pct": 0.30,
                "new_runway_months": 7.8,
                "headline": "Cutting $1,236 of flexible spending buys 2.8 more months",
                "reaches_target": false }
  }
}
```

Rules:
- `runway_months` is `null` for "no shortfall", never `Infinity` or a string. The `label` field carries display text.
- `severity` is one of `ok` / `warning` / `serious` / `critical`, computed in Python. The front end maps it to colour and never decides it.
- Unknown `account_id` → **404** with `{"error": "No account 99999"}`. Malformed shock → **400** with the offending field named. Never a 500 for user input.
- Round money to 2 dp and runway to 1 dp server-side. The front end formats for display but never rounds.

## 6. Page layout

```
┌──────────────┬────────────────────────────────────────────────────┐
│ Account      │  Account 20985                                     │
│ ┌──────────┐ │  Age 41, Toronto branch, 38 months of history       │
│ │  20985   │ │                                                    │
│ └──────────┘ │  [⚠ Volatile income]  [⚠ Overdraft history]         │
│  Random      │                                                    │
│  Showcase ▸  │                         Today      After shock      │
│              │  Money in              $8,873          $4,880       │
│ ── Twist ──  │  Spending              $8,227          $8,646       │
│  Job loss    │  Fixed costs           $2,839               —       │
│  Bills +15%  │  Buffer               $18,775         $18,775       │
│  Furnace     │  ─────────────────────────────────────────────      │
│  Combined    │  Runway          No shortfall      5.0              │
│              │                                    months           │
│ EI pays   ●──│                                    Runs out Apr 2026│
│   55%        │                                                     │
│ for  ●───    │  ┌──────────────────────────────────────────────┐   │
│   6 months   │  │  balance over 24 months, two lines,          │   │
│ Bills   ●──  │  │  zero line, EI-ends marker at month 6        │   │
│   +15%       │  └──────────────────────────────────────────────┘   │
│ Repair ●─    │                                                     │
│   $0         │  Goal plan                 If the shock hits        │
│              │  Save $650 a month to      Cutting $1,236 of        │
│  Reset       │  reach six months of       flexible spending buys   │
│              │  cover by Jan 2027         2.8 more months          │
└──────────────┴────────────────────────────────────────────────────┘
```

**The statement structure is the point.** Quantities sit in ruled rows with right-aligned figures in two columns, exactly as a bank statement sets debits against credits. A heavier rule separates the inputs from the total, and runway *is* the total — set at 88px, it is the one loud element on the page. Everything else stays quiet.

Sidebar is fixed width (around 280px) and holds every control. The main column holds only output. A judge's eye never has to hunt for where to click.

Flag chips sit **above** the numbers, not below. They are the Discovery; buried, they are worthless.

## 7. Visual system

### Tokens
```css
:root {
  --ground:        #F7F8FA;  /* cool paper, not cream */
  --ground-sunk:   #EDEFF3;  /* sidebar */
  --ink:           #16181B;
  --ink-soft:      #5B6472;  /* secondary text */
  --ink-faint:     #8A93A1;  /* labels, axis */
  --rule:          #D8DCE3;
  --rule-strong:   #16181B;  /* the totals rule */

  --series-today:  #0369A1;  /* validated */
  --series-shock:  #C4351C;  /* validated */

  --ok:            #1F6F4A;
  --warning:       #96620A;
  --serious:       #C4351C;
  --critical:      #8C1F10;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --ground: #1A1A19; --ground-sunk: #121212;
    --ink: #F2F3F5; --ink-soft: #A8B0BC; --ink-faint: #767E8B;
    --rule: #2E3135; --rule-strong: #F2F3F5;
    --series-today: #2E90C4; --series-shock: #E05C38;  /* selected dark steps */
  }
}
```
Both palettes passed the five-check validator (lightness band, chroma floor, CVD separation, normal-vision floor, contrast). The dark series colours are chosen steps, not a flip of the light ones — do not substitute.

**Light is the demo default.** Projectors wash out dark backgrounds in a lit room.

### Type
IBM Plex Sans, one family, via Google Fonts. Weights 400 / 500 / 600.

```
13px  labels, axis
16px  body, plan text
20px  figures in the statement rows
28px  account heading
88px  runway figure (weight 600, letter-spacing -0.02em)
```

**`font-variant-numeric: tabular-nums` on every number.** Without it digit widths shift while a slider drags and the whole page jitters.

### Not to do
No cards, no box-shadows, no gradients, no border-radius above 4px, no ALL-CAPS labels, no middle-dot separators in meta text (`A · B · C`), no monospace for data labels, no arrows appended to button text, no fade-up animation on page sections. Structure comes from rules, alignment and whitespace.

## 8. Chart

**Form:** line chart. The question is "does the balance cross zero, and when" — change over time against a threshold.

Chart.js plus the annotation plugin, both from a CDN.

- **Two series, one y-axis.** Both are dollars; never add a second axis.
- `Today` in `--series-today`, `After shock` in `--series-shock`. 2px lines, no point markers except at the crossing.
- **Legend present and both lines directly labelled** at their right-hand ends. Identity is never carried by colour alone.
- **Zero line** at y=0 in `--ink-faint`, 1px dashed — a reference, so it never wears a series colour.
- **EI-ends marker:** a vertical annotation at `duration_months` labelled "EI ends", shown only when the shock has a duration. The kink in the line afterwards is our differentiator — make it visible.
- **Crossing marker:** a dot plus label "Runs out Apr 2026" where the shocked line first goes negative.
- Grid recessive: horizontal only, `--rule`, no vertical grid.
- Axis labels: y in abbreviated dollars (`$20k`), x as month labels every 3 months.
- Hover: crosshair with a tooltip giving both balances. Values in ink with a small colour swatch, never coloured text.
- **Table view:** a "Show as table" toggle under the chart that renders `simulation` as rows. Required for accessibility and useful if a judge asks for exact figures.

**Update, never recreate.** Keep one Chart.js instance; replace `data` and call `update()`. Recreating the canvas causes the flicker we switched away from Streamlit to avoid.

## 9. Interaction

- Slider input → debounce 120ms → `POST /api/run` → render. Dim the output to 60% opacity while in flight; never clear it.
- Preset button → set all sliders to that preset's values, fire one request.
- Account input accepts Enter. Random button fires immediately.
- Reset returns every slider to neutral (`income_factor: 1.0`, everything else 0) and re-renders the baseline.
- Runway figure recolours by `severity` **and** carries a word next to it (`Comfortable` / `Tight` / `Serious` / `Critical`). Colour alone is not an encoding.
- Keyboard: sliders reachable by Tab, visible focus ring, arrow keys adjust.
- `prefers-reduced-motion: reduce` → set Chart.js animation duration to 0.

## 10. Edge cases — UI treatment

These are where the demo is won. Each is a full-width banner above the statement rows, in `--warning` or `--serious`, driven by `flags` and `notes` from the engine. Never a footnote.

| Condition | Banner text |
|---|---|
| Pensioner **and** shock includes job loss | "This customer has no employment income, so a layoff shock does not apply. The judges' formula still gives *X* months — here is the shock that does threaten them." Then suggest the bills/repair shock. |
| Buffer ≤ 0 | "This account is already overdrawn. Runway is zero under any shock, and step one of the plan is getting back to positive." |
| Median income 0 | "No recorded income, so income-based shocks have no effect. Spending and one-off shocks still apply." |
| Loan status D | "This customer is already behind on loan payments." |
| History < 18 months | "Only *N* months of history, so typical figures are less reliable." |
| Last month < 2025-12 | "This account's records stop at *YYYY-MM*. The buffer uses its own last six months." |

The pensioner banner is the one to get right: roughly one account in six is a pensioner, so there is a real chance a judge lands on one. Every other team's app will print a confident nonsense number.

## 11. Build phases

| Phase | Build | Done when |
|---|---|---|
| **A0** | Flask skeleton, `/api/health`, a page that says hello | `curl /api/health` returns the account count |
| **A1** | All API routes wired to the engine | every route verified by `curl`; 404 and 400 paths tested |
| **A2** | **Unstyled** HTML showing every field end to end | all three requirements visible and correct; no CSS yet |
| **A3** | Layout: sidebar, statement rows, two columns | fits 1366×768 with no scrolling |
| **A4** | Chart with both lines, zero line, markers, table toggle | redraws on slider change with no flicker |
| **A5** | Visual system from §7 | matches the tokens; checked in light and dark |
| **A6** | Edge-case banners, reset, keyboard, reduced motion | every row of §10 verified on a real account |
| **A7** | *Optional* AI card reader | works, and failure is invisible |

**A2 before A3.** Build it ugly and correct, then style it. Reversing this order is how hackathon frontends consume an evening.

Commit after each phase.

## 12. Demo safety checklist

Run this before you present. Every item has sunk a demo somewhere.

- [ ] Wi-Fi **off**: page loads, every control works (fonts and CDN assets must be cached or vendored — vendor them if unsure)
- [ ] Random button pressed 30 times: no errors, no blank states
- [ ] All five showcase accounts verified by hand against `engine.run()`
- [ ] A pensioner account with the job-loss preset: banner appears
- [ ] A negative-buffer account: shows 0, no divide-by-zero
- [ ] Account `99999`: clean "no account" message, no stack trace
- [ ] Reset returns to exactly the baseline figures
- [ ] Browser zoom 100%, no horizontal scroll at 1366×768
- [ ] Zero console errors
- [ ] Cold page load under 2 seconds
- [ ] Tested on the actual projector resolution if you can get to the room early
- [ ] Laptop power settings: display sleep disabled

## 13. Docker

Add to `docker-compose.yml`:
```yaml
  app:
    build: .
    command: gunicorn -b 0.0.0.0:5000 tangerine.web.app:app
    ports: ["5000:5000"]
    volumes:
      - ./warehouse:/app/warehouse:ro
```
Read-only warehouse: the app must never be able to lock or write the DuckDB file. Add `flask` and `gunicorn` to `requirements.txt`.

For the live demo, run it locally rather than in Docker — one less layer to fail.

## 14. If the app stalls

The brief accepts "a dashboard, an app, a notebook, an AI agent or anything else." The API from A1 plus a notebook that calls `engine.run()` is a legitimate submission. If A3–A5 are eating the evening, stop and polish the notebook and the findings instead — Discovery is 35% of the score and the frontend is worth none of it directly.
