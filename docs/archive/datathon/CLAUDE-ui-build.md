# CLAUDE-ui-build.md — Tangerine Resilience Engine · Demo UI

Build the demo UI. **The data side is already built, tested and verified — do not change it.**

## 0. Before anything else: find out what is actually there

Earlier planning documents (`FILE-MANIFEST.md`, older `CLAUDE*.md` drafts) describe a layout this repo does **not** use. They are superseded. **The code on disk is the only source of truth.** Discover it, then build against what you found — never against what a document claims.

Run these and record the real answers before writing a line of UI code:

```bash
# 1. What exists, and where
ls -R . | grep -v __pycache__ | grep -v '\.git/' | head -120

# 2. The engine's public surface — the UI's only dependency
grep -n "^def \|^class \|^@dataclass\|^PRESETS\|^[A-Z_]* =" src/tangerine/engine.py

# 3. The thresholds and plan targets you must not duplicate
cat src/tangerine/config.py

# 4. THE IMPORTANT ONE — the actual shape of what run() returns
python -c "
import json
from tangerine.engine import run, PRESETS
out = run(61810, PRESETS['job_loss_ei55'])
print(json.dumps(out, indent=2, default=str))
"

# 5. Which columns the profile mart really has
python -c "
import duckdb
con = duckdb.connect('warehouse/tangerine.duckdb', read_only=True)
print(con.execute('DESCRIBE marts.mart_customer_profile').df().to_string())
print(con.execute('SHOW TABLES FROM marts').df().to_string())
"

# 6. The rehearsal accounts and the findings you are presenting
cat reports/showcase.md
cat reports/findings.md
```

If `PYTHONPATH` is not already set, use `PYTHONPATH=src` or run inside the existing Docker service.

**Write down the real key names from step 4.** Every renderer in §5 is built against those keys. If a key this document mentions does not exist, the key you found wins — say so and move on, do not reshape the engine's output to match a document.

### The facts the UI needs

Locate each of these in the actual `run()` output. The left column is what the screen must show; the right is where to look.

| The UI needs | Find it in |
|---|---|
| Customer identity, age, district, months of history | the profile/customer section of `run()` |
| I, F, S, H, B, P | same — the judge numbers |
| Judge runway + its display label | the judge-runway section |
| Stress runway + label | the stress section |
| Risk flags, each with a severity | the flags section, or derive from `flag_*` columns |
| Context notes (pensioner, loan end, etc.) | the notes section, or `summary_text()` |
| Month-by-month balance path | `simulate()`, or the simulation key in `run()` |
| Goal plan and backup plan figures | the plan section |

If any of these turns out **not** to be in `run()`, check whether a separate engine function supplies it (`simulate`, `summary_text`, a plan function). Call that function from Flask. **Do not compute it yourself** — see the hard rules.

---

## 1. What you are building

One screen that does the three things the brief requires, for any of the 4,500 accounts:

1. **Know the customer** — income, bills and fixed costs, savings buffer, months of runway.
2. **Take a shock** — job loss with EI, higher bills, a surprise repair, or a mix, with adjustable size.
3. **Make a plan** — a goal plan and a backup plan, from that customer's own numbers.

Judging: Discovery 35% · Data Use 25% · **Communication 25%** · Impact 15%. The UI is where the Communication score is won.

Demo: 1 min pitch → 3 min live twist (a judge names an `account_id` and reads a twist card) → 1 min Q&A.

---

## 2. Hard rules (inherited — do not relax)

From the existing `CLAUDE.md`, which remains authoritative for all of these:

1. **No financial arithmetic in the UI.** Not in Flask, not in JavaScript. Every number comes from the engine. The 46 passing tests cover the engine; they cover nothing you write here.
2. Judge numbers must match the official formulas exactly. Show "our" numbers **beside** them, never instead.
3. Gap ≤ 0 displays as **"no shortfall (120+)"**, never `inf`. Money 2 dp, runway 1 dp.
4. Every number on screen must trace to the engine or a mart.
5. Never load `transactions.csv`. The marts already aggregate it.
6. **`pytest` must stay green.** Run it before and after. If your change breaks a test, the change is wrong.

Open the warehouse **read-only** (`duckdb.connect(path, read_only=True)`). DuckDB allows one writer but many readers, so read-only means the UI can never lock the file or collide with a pipeline rebuild.

---

## 3. Framework: Flask

A Flask JSON API plus one hand-built page. **Not Streamlit**, despite what the handoff note suggests — that line came from a stale planning document.

Reasons, in order of importance:
- Streamlit re-runs the whole script on every widget change, so the page visibly flickers. During a three-minute live demo, while dragging an EI slider and talking, that stutter is what the judges notice.
- Every other team will arrive with the same default Streamlit layout.
- The team already knows Flask.

Flask stays thin — validate the input, call `engine.run()`, return its output as JSON. Roughly 150 lines.

```
src/tangerine/web/
├── app.py
├── static/
│   ├── app.css
│   ├── app.js
│   └── vendor/        # chart library + font files, vendored (see §9)
└── templates/
    └── index.html
```

Add `flask` and `gunicorn` to `requirements.txt`, and an `app` service to `docker-compose.yml` on port 5000 with `./warehouse` mounted read-only. **Run the live demo locally, not in Docker** — one less layer to fail.

### Routes

| Route | Returns |
|---|---|
| `GET /` | the page |
| `GET /api/health` | `{"ok": true, "accounts": <count>}` |
| `GET /api/random` | a random valid `account_id` |
| `GET /api/presets` | the engine's `PRESETS`, serialised — so the UI builds its buttons from Python and never hardcodes shock values |
| `GET /api/showcase` | the five rehearsal accounts |
| `POST /api/run` | `{account_id, shock:{...}}` → **`engine.run()`'s output, passed straight through** |

`/api/run` must not reshape, rename or recompute anything. If a field is awkward for the front end, fix it in the front end.

Error handling: unknown account → **404** with a clear message. Out-of-range shock → **400** naming the offending field. Never a 500 for user input. Validate bounds: `income_factor` 0–2, `duration_months` 0–120, `bills_increase_pct` 0–2, `one_off_cost` ≥ 0, `one_off_months_of_spending` 0–12.

**At startup:** confirm the warehouse exists, the profile mart is present, and it holds 4,500 rows. If not, exit with a clear message. A missing warehouse should break startup, not the first judge's click.

**Log one line per request** to stdout: timestamp, account_id, shock parameters, resulting runway, elapsed ms. If a judge questions a number afterwards you can show exactly what the engine returned.

---

## 4. The governing constraint

This is a **demo instrument**, not a consumer product. A judge who has never seen it will use it for three minutes, on a projector, while you talk.

- **Nothing below the fold.** At 1366×768 every element must be visible without scrolling.
- **Legible across a room.** Body text never under 15px.
- **No navigation, no tabs.** One shock changes all three sections at once.
- **One-click reset** between accounts.
- **Never blank.** While fetching, keep the previous numbers on screen and dim them. A flash of empty state reads as a crash.

---

## 5. Layout

```
┌──────────────┬────────────────────────────────────────────────────┐
│ Account      │  Account 61810                                     │
│ ┌──────────┐ │  Age 74, Prague branch, 61 months of history        │
│ │  61810   │ │                                                    │
│ └──────────┘ │  [⚠ Pension income]  [⚠ Volatile income]            │
│  Random      │                                                    │
│  Showcase ▸  │  ╔══ banner, when an edge case applies (§8) ══╗     │
│              │                                                    │
│ ── Twist ──  │                         Today      After shock      │
│  Job loss    │  Money in              $3,530          $1,941       │
│  Bills +15%  │  Spending              $2,381          $2,699       │
│  Furnace     │  Fixed costs           $1,774               —       │
│  Combined    │  Buffer               $14,335         $14,335       │
│              │  ─────────────────────────────────────────────      │
│ EI pays   ●──│  Runway          No shortfall     18.9              │
│   55%        │                                   months            │
│ for  ●───    │  Stress-adjusted                  11.2 months       │
│   6 months   │                                                     │
│ Bills   ●──  │  ┌──────────────────────────────────────────────┐   │
│   +15%       │  │  balance over 24 months, two lines,          │   │
│ Repair ●─    │  │  zero line, "EI ends" marker at month 6      │   │
│   $0         │  └──────────────────────────────────────────────┘   │
│              │                                                     │
│  Reset       │  Goal plan                 If the shock hits        │
│              │  ...                       ...                      │
└──────────────┴────────────────────────────────────────────────────┘
```

**The statement structure is the point.** Quantities sit in ruled rows with right-aligned figures in two columns, the way a bank statement sets debits against credits. A heavier rule separates inputs from the total, and **runway is the total** — set at 88px, it is the one loud element on the page. The stress runway sits directly beneath it in smaller type: that juxtaposition is the whole pitch, visible without a word from you.

Sidebar fixed at ~280px holding every control; the main column holds only output. The judge's eye never hunts for where to click.

**Flag chips go above the numbers.** They are the Discovery; buried, they are worthless.

---

## 6. Visual system

```css
:root {
  --ground:       #F7F8FA;   /* cool paper, not cream */
  --ground-sunk:  #EDEFF3;   /* sidebar */
  --ink:          #16181B;
  --ink-soft:     #5B6472;
  --ink-faint:    #8A93A1;
  --rule:         #D8DCE3;
  --rule-strong:  #16181B;   /* the totals rule */
  --series-today: #0369A1;
  --series-shock: #C4351C;
  --ok:       #1F6F4A;
  --warning:  #96620A;
  --serious:  #C4351C;
  --critical: #8C1F10;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --ground: #1A1A19; --ground-sunk: #121212;
    --ink: #F2F3F5; --ink-soft: #A8B0BC; --ink-faint: #767E8B;
    --rule: #2E3135; --rule-strong: #F2F3F5;
    --series-today: #2E90C4; --series-shock: #E05C38;
  }
}
```

Both series palettes were validated for lightness band, chroma floor, colour-vision-deficiency separation, normal-vision separation and contrast. The dark values are **selected steps, not a flip** of the light ones — do not substitute.

**Light is the demo default.** Projectors wash out dark backgrounds in a lit room.

**Type:** IBM Plex Sans, one family, weights 400/500/600. It was designed for technical and financial interfaces and has proper tabular figures.

```
13px  labels, axis
16px  body, plan text
20px  figures in the statement rows
28px  account heading
88px  runway figure (weight 600, letter-spacing -0.02em)
```

**`font-variant-numeric: tabular-nums` on every number.** Without it, digit widths shift as a slider drags and the whole page jitters.

**Avoid:** cards, box-shadows, gradients, border-radius above 4px, ALL-CAPS labels, middle-dot meta strings (`A · B · C`), monospace for data labels, arrows appended to button text, fade-up animations on sections. Structure comes from rules, alignment and whitespace.

---

## 7. Chart

A line chart — the question is "does the balance cross zero, and when."

- **Two series, one y-axis.** Both are dollars; never add a second axis.
- `Today` in `--series-today`, `After shock` in `--series-shock`. 2px lines, markers only at the crossing.
- **Legend present and both lines directly labelled** at their right ends. Identity never rests on colour alone.
- **Zero line** at y=0, 1px dashed, in `--ink-faint` — a reference, so it never wears a series colour.
- **"EI ends" marker:** a vertical annotation at `duration_months`, shown only when the shock has a duration. The kink after it is our differentiator; make it visible.
- **Crossing label:** a dot and "Runs out <Mon YYYY>" where the shocked line first goes negative.
- Grid horizontal only, in `--rule`. No vertical grid.
- Y axis in abbreviated dollars (`$20k`); x labels every 3 months.
- Hover: crosshair with a tooltip giving both balances. Values in ink with a small colour swatch — never coloured text.
- **"Show as table" toggle** beneath the chart rendering the month-by-month figures. Required for accessibility, and useful when a judge asks for exact numbers.

**Update, never recreate.** Keep one chart instance; replace its data and call update. Recreating the canvas reintroduces the flicker we chose Flask to avoid.

---

## 8. Edge cases — where the demo is won

Full-width banners above the statement rows, driven by the engine's flags and notes. Never footnotes.

| Condition | Banner |
|---|---|
| Pensioner **and** the shock includes job loss | "This customer has no employment income, so a layoff shock does not apply. The judges' formula still gives *X* months — here is the shock that does threaten them." |
| Buffer ≤ 0 | "Already overdrawn. Runway is zero under any shock, and step one of the plan is getting back to positive." |
| Median income 0 | "No recorded income, so income-based shocks have no effect. Spending and one-off shocks still apply." |
| Loan status D | "Already behind on loan payments." |
| Short history | "Only *N* months of history, so typical figures are less reliable." |
| Records end before 2025-12 | "Records stop at *YYYY-MM*. The buffer uses this account's own last six months." |

**The pensioner banner matters most.** Roughly one account in six is a pensioner, so there is a real chance a judge lands on one — `61810` in the showcase is exactly this case. Every other team's app will print a confident nonsense number.

Verify each row against a real account from `reports/showcase.md` before you call this done.

---

## 9. Interaction

- Slider input → debounce 120ms → `POST /api/run` → render. Dim output to 60% while in flight; never clear it.
- Preset button → set all sliders to that preset, fire one request.
- Account input accepts Enter. Random fires immediately.
- Reset returns every control to neutral and re-renders the baseline.
- The runway figure recolours by severity **and** carries a word (`Comfortable` / `Tight` / `Serious` / `Critical`). Colour alone is not an encoding.
- Keyboard: sliders reachable by Tab, visible focus ring, arrows adjust.
- `prefers-reduced-motion: reduce` → chart animation duration 0.

**Vendor the chart library and the font files** into `static/vendor/`. The demo must work with Wi-Fi off, and a Google Fonts link will silently fall back to a system font at the worst possible moment.

---

## 10. Build phases

| Phase | Build | Done when |
|---|---|---|
| **U0** | §0 discovery; record the real `run()` output shape | you can paste the actual JSON keys into your notes |
| **U1** | Flask routes, all six, wired to the engine | every route verified with `curl`, including the 404 and 400 paths |
| **U2** | **Unstyled** HTML showing every field end to end | all three requirements visible and correct; no CSS yet |
| **U3** | Layout: sidebar, statement rows, two columns | fits 1366×768 with no scrolling |
| **U4** | Chart with both lines, markers, table toggle | redraws on slider change with no flicker |
| **U5** | Visual system from §6 | matches the tokens; checked light and dark |
| **U6** | Edge-case banners, reset, keyboard, reduced motion | every row of §8 verified against a showcase account |

**U2 before U3.** Ugly and correct first, then styling. Reversing that order is how an evening disappears.

`pytest` stays green throughout. Commit after each phase.

---

## 11. Demo safety checklist

- [ ] Wi-Fi **off**: page loads, every control works
- [ ] Random pressed 30 times: no errors, no blank states
- [ ] All five showcase accounts match `reports/showcase.md` exactly
- [ ] Pensioner 61810 with the job-loss preset: banner appears
- [ ] Negative-buffer 66692: shows 0, no divide-by-zero
- [ ] Account `99999`: clean message, no stack trace
- [ ] Reset returns to exactly the baseline figures
- [ ] Zoom 100%, no horizontal scroll at 1366×768
- [ ] Zero console errors
- [ ] Cold load under 2 seconds
- [ ] `pytest` still 46/46
- [ ] Laptop display sleep disabled

---

## 12. If the UI stalls

The brief accepts "a dashboard, an app, a notebook, an AI agent or anything else." The engine already has a working CLI (`python -m tangerine.engine <id> --shock <preset>`), and `reports/` holds the findings and figures. **That is already a legitimate submission.**

If U3–U5 start eating the evening, stop and spend the time on the pitch script and the demo video instead. Discovery is 35% of the score and the data side already earned it; styling earns none of it directly.
