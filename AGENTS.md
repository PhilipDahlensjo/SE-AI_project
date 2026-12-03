# AGENTS.md

# Part 1: Project context – EnergyPilot

## What it is
EnergyPilot is a proactive agentic home energy optimizer. The resident states an intent
("laundry done by 07:00, keep the cost low") and the agent schedules flexible appliances
(washing machine, dryer, dishwasher, one climate device) to the cheapest suitable hours.
It predicts electricity prices and household usage, proposes a schedule that the resident accepts or changes,
and explains every decision. The course presentation is on **Dec. 4, 2026**, and the final demo
for LG is on **Dec. 11, 2026**.

## Two courses, one project
- **CSE406 Software Engineering** (Hanyang University, group "EnergyPilot"): the whole system.
  Members: Emil Ljungdell (Customer), Philip Dahlensjö (User), Jasmin Hansson (Software developer),
  Filip Kadmark (Development manager).
- **ITE351 AI & Applications** (Group 12, AI + SE): a sub-project of the SE system, the forecasting part.
  Members: Filip Kadmark, Philip Dahlensjö, Jasmin Hansson, Lucas Roy-Picard.
- The member lists differ by one person (Emil is SE only, Lucas is AI only). Keep this in mind
  when writing author lists for each course.

## Key design rules
- The language model is optional and only reads free-text intents (R2, a Could). It **never decides start
  times**. A deterministic scheduler calculates them, so the result is testable. Explanations are text
  templates filled with numbers from the scheduler.
- Every plan is checked against hard rules (deadlines, quiet hours, safety) before it runs.
  Status Nov. 30: the scheduler checks the deadline and quiet hours. The maximum household load
  from the spec (R5) is not implemented yet.
- Manual override by the user always wins.
- The demo simulates appliance runs and can use historical wholesale prices. The forecast supplies price
  estimates. The R5 scheduler compares valid start times on a 15-minute grid and picks the lowest-cost
  run. For each slot, cost is the price per kWh × appliance power in kW × 0.25 hours. A run that
  crosses an hour boundary uses the corresponding hourly rate for each slot. Results estimate costs
  under the demo scenario.

## AI course part (ITE351)
- The AI course project compares methods for forecasting the next day's electricity prices
  and uses those forecasts to schedule appliances and estimate savings.
- Price data: South Korean wholesale System Marginal Price (SMP) from KPX/EPSIS, in
  `ai/convert_kpx.py` and `ai/data/kpx/prices_15min.csv` (`start`, `price` in KRW/kWh) on `main`.
  The file ends on Dec. 2, 2026. The demo uses today's date in Korea and forecasts across the gap after
  the last price (`app/forecast.py`). The tests use a copy cut after Nov. 16, so new prices don't break them.
  The CSV covers January 2024 to December 2026. The converter copies each observed hourly rate into its
  four quarter-hour slots for the scheduler. Use hourly observations to forecast the next 24 hours and
  repeat each forecast value across its four scheduler slots.
- Model candidates: Chronos-2 is the suggested first pretrained model to test, with TimesFM 2.5 and
  Moirai 2.0 R Small as alternatives. Use chronological backtests against the same hour yesterday and
  the same hour last week. Compare mean absolute error in KRW/kWh and evaluate the cost of the
  recommended appliance runs using actual KPX prices. Model selection is pending.
- The repo README is the course blog. Progress is reported there.

## SE course deliverables
- A. Proposal/Requirements: done (Oct. 23/30).
- B. Specification: submitted (Nov. 6 / Nov. 13). Written in LaTeX (IEEE template) in `main.tex`
  at the repo root (A, B, C and D in one document, compiled to `EnergyPilot_reports.pdf`).
  Contains: updated intro/requirements, III. Development environment (platform, language and why,
  cost estimate, versions/OS/hardware, commercial cloud such as AWS/GCP is a bonus, existing
  software/algorithms with references, task distribution), IV. Specifications (for each
  requirement: implementation at pseudocode level, diagrams recommended).
- C. Design and D. Implementation: submitted together on Dec. 4 in the same `main.tex`, as V. Architecture
  Design & Implementation (architecture figure `docs/architecture.pdf`, directory table with owners, one
  subsection per module, testing, implementation status) and VI. Use Cases (five, with screenshots from `docs/images/`).
- E. Presentation (Dec. 4), LG demo (Dec. 11), user guide (`docs/user-guide.md`), VIII. Discussion (at least 200 words).
  Final paper on LMS by Dec. 14, 23:59.
- Rebuild the PDF after changing `main.tex` and commit both. The output must be named `EnergyPilot_reports.pdf`:
  `pdflatex -jobname=EnergyPilot_reports main.tex` (run twice), or `tectonic -X compile main.tex` and rename `main.pdf`.
- The professor asked us **not** to split requirements into FR/NFR at this stage. `main.tex` uses
  one list, R1–R9, and section IV has one specification per requirement with the same numbering.
  R4 (price and usage forecasting) is the AI course part, so it is a Must. `main.tex` is the source of truth for
  the requirements; keep this file in sync if they change.

## Work split (agreed Nov. 12, can change)
Requirement numbers R1–R9 refer to `main.tex`. Each person owns their part and writes its tests.

| Person | Part | Requirements |
|---|---|---|
| Jasmin Hansson | Streamlit app, SQLite database, forms for appliances and intents, override | R1, R2, R7 |
| Filip Kadmark | Scheduler (picks the cheapest allowed start time), explanations, replanning | R5, R6, R9 |
| Emil Ljungdell | Electricity prices (synthetic tariff, price file) and savings report | R3, R8 |
| Philip Dahlensjö + Lucas Roy-Picard | Price and usage forecasting, data analysis, AI course blog | R4 |

- Emil is SE only, so he does not own AI course parts. Lucas is AI only, so his work stays in `ai/`.
- Shared interfaces between the parts (forecast format, `Intent`, `Run`) are agreed by the group
  first and written here before anyone builds on them. Don't change a shared interface without asking.
- When you work on a task, stay inside your own part. If a change is needed in someone else's part,
  say so and ask instead of editing it.

## Repository and workflow
- One shared GitHub repo for both courses: `SE-AI_project`.
- Docs: `README.md` (AI course blog), `main.tex` + `EnergyPilot_reports.pdf` (SE documents), `AGENTS.md`
  (`CLAUDE.md` only imports this file, so edit `AGENTS.md`). Don't move `main.tex` without asking the group.
- Code (status Nov. 26):
  - `app.py` – Streamlit demo page laid out like a phone app (R1/R2/R7, replaced the first page in #57).
    Home shows the price now, the cheapest 2 hours in the next 12 and the appliances (add or remove them there).
    Plan: pick appliance, run time, earliest start and deadline (the next time it comes, so 23:00 → 07:00 is
    overnight), see the cheapest start, cost, saving, price bars and explanation, then Accept. Log: the accepted
    runs (saved in SQLite, kept after a reload) with the total saving; move or cancel a run there.
    Cancelled runs are kept in the database with status "Cancelled" but hidden in the log.
  - `app/db.py` – `add_device(name, type, power_w, cycle_min)`, `delete_device(name)` and `list_devices()` (Jasmin, R1, #44).
    SQLite file `energypilot.db` in the repo root (not committed), with a `device` table that starts with the
    three demo appliances. The last appliance cannot be deleted. `list_devices()` returns `{name: (cycle_min, power_kw)}`.
    `save_run(run)` and `list_runs()` keep the decision log in a `run` table with the same fields as the run dicts
    on the page (saving a run with the same # replaces it). The `Run` format is a shared interface (R8, R9).
  - `app/override.py` – `cancel(run)`, `move(run, new_start, prices, runs)` and `clash(run, runs)` (Jasmin, R7, #29).
    A move is checked against the deadline, quiet hours and the same appliance's other runs. Changed runs get
    Manual = "Yes"; replanning (R9) must not change them.
  - `app/prices.py` – `load_prices(day=None)` (Emil, R3): 48 h from midnight, made-up day from `app/prices.csv` used twice.
    Not used by the demo page since #24.
  - `app/scheduler.py` – `cheapest_start(prices, duration_slots, deadline, quiet=None)` (Filip, R5).
  - `app/report.py` – `run_cost(...)` and `savings(prices, start, earliest, duration_slots, power_kw)` (Emil, R8).
  - `app/explanation.py` – `explain(appliance, prices, start, earliest, duration_slots, power_kw)` (Filip, R6),
    built on `savings()`.
  - `ai/convert_kpx.py` + `ai/data/kpx/` – KPX prices (Philip, R4 data).
  - `ai/baseline.py`, `ai/chronos_2.py` – price forecasts (Philip and Lucas, R4).
  - `app/forecast.py` – `load_forecast()` and `load_actual()` (Filip, #24). Uses
    `ai/data/kpx/forecast_2026-11-16.csv` (Chronos-2) if it exists, otherwise same hour last week.
  - `tests/` – pytest tests for each module, plus `test_app.py` that runs the demo page.
  - Not built yet: simulated appliance start/stop (R1/R5), maximum load (R5), usage forecast (R4), replanning (R9).
- Shared interfaces (in use, don't change without asking):
  - Price table: pandas DataFrame with columns `start` (timestamp) and `price` (KRW/kWh), one row per
    15-minute slot, sorted by time.
  - `cheapest_start(...)` returns `(start, cost)` for the cheapest run that ends by `deadline`, or `None`.
    `cost` is for 1 kW; the caller multiplies by the appliance's power.
  - `savings(...)` returns `{"cost", "base_cost", "saving_pct"}`. The baseline is starting at `earliest`.
  - Forecasts (R4) must come back in the same price table format so the scheduler can use them directly.
- Stack (decided in B, Nov. 5): Python 3.12 only, Streamlit (+ Altair for the chart) for the interface,
  SQLite (one file) for data, pandas/NumPy, `chronos-forecasting` for R4, pytest. No login, no Docker,
  no separate frontend or API server; cloud is an optional bonus. Ask the group before adding anything else.
  There is no `requirements.txt` yet.
- Run: `streamlit run app.py` for the demo, `pytest` for all tests (from the repo root).
- Work on a branch and open a pull request. Never push directly to `main`. Another member reviews.
- Tasks are tracked as GitHub Issues. Discussions happen in Slack, but decisions are written into the repo.
- All members use Claude Pro. Each member must be able to explain their own part at the demo.

---

# Part 2: Coding guidelines (from Andrej Karpathy, suggested by the professor)

Source: https://github.com/multica-ai/andrej-karpathy-skills/blob/main/CLAUDE.md

Behavioral guidelines to reduce common LLM coding mistakes. Merge with project-specific instructions as needed.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

## 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

## 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

## 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

## 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

---

**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.
