# Trailback: session context

Read this first. Keep it current: update "Status" and "Next" after every finished step (spec, plan, task phase, commit), and before a session gets long.

## Project

Cancellation and refund tool for PickYourTrail's support team: a deterministic engine prices each cancellation request from supplier policies (stored as ordered rows), FX rates and PYT's fee bands; a web app shows the calculation, records the decision, credit note and settlement; supplier policies are drafted by an LLM and approved by a person.
- Stack: Python 3.12, FastAPI, PostgreSQL, React. LLM: OpenAI API (`OPENAI_API_KEY`, never committed), policy extraction only.
- Repo: https://github.com/RaviprasanthR/Trailback (private). `main` + one branch per Spec Kit feature, merged by pull request.

## Sources of truth

- Design: `docs/specs/2026-12-10-refund-tool-design.md` (policies as ordered rows, booking-time policy version, data model, screens, LLM use).
- Data model page: `docs/design/data-model-and-architecture.html` (published privately: https://claude.ai/artifact/WEpnpQhU4vBfZhMhmkaNWQ, slug `ecc7244a-1d0b-44bd-9fb5-d2d63a382ef5`).
- Principles: `.specify/memory/constitution.md` (v2.0.0).
- Sample data: `data/` (private: never publish or send to outside services).
- Expected results: spec 001 golden table; evidence in `analysis/build_cases.py` → `analysis/cases.json`.

## Rules

- Spec Kit per feature: spec → plan → tasks → implement. Test-first (failing test before code).
- Keep it simple: smallest design that works; one user, no roles.
- Commit subjects: `[<branch> - <feature>] If applied this commit will <change>` (skill `commit-format`; hook `.githooks/commit-msg`, enable with `git config core.hooksPath .githooks`). Small logical commits with a short body.
- No secrets in the repo. Artifacts stay private.

## Features

| # | Feature | Branch | State |
|---|---|---|---|
| 001 | Refund engine (pure Python) | `001-refund-engine` | merged (PR #1) |
| 002 | Requests, refunds, credit notes (API, DB, seed, UI) | `002-requests-refunds` | merged (PR #2): 187 backend + 6 frontend tests |
| 003 | Supplier and PYT policies (upload, LLM rows, review, approve) | `003-supplier-policies` (from main) | merged (PR #3) |

## Status (2026-12-12)

- 001 done: `backend/engine/` (types, timing, pricing, checks), `backend/seed/policies.json` (30 suppliers + PYT fee rows, active v1), `backend/tests/` (124 tests; loaders in `tests/conftest.py` read `data/` and the seed). All tasks T001–T024 marked done.
- Run: `cd backend && .venv/Scripts/python -m pytest -q` (venv: `python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]"`).
- Gotcha fixed: subtract datetimes in UTC (same-tzinfo subtraction ignores DST) — `engine/timing.py`.
- 003 done: `app/policies.py` (versions, rows, checks, approve/reject, suppliers), `app/extract.py` (file reading, OpenAI structured call, retry), `prompts/*.v2.md` (numbers copied as written; `to_rows` converts), `eval/` (run_eval + traps; model choice in `docs/decisions/llm-model-choice.md`: gpt-6-luna); screens Suppliers, PolicyReview, PytPolicy. Dev DB recreated and reseeded; it now holds SUP-299 v1 (manual, active) and a rejected SUP-101 v2 from the walkthrough.
- API layout: `app/main.py` holds the login and error handlers only; endpoints are routers in `app/routes/` (`requests.py`: requests and refunds; `policies.py`: suppliers and policy versions).
- Schema changes: no migrations (create_all only). An existing DB needs `ALTER TABLE` or a reset; the dev DB was altered that way (requests lost `reason_category` and `case_note`).
- Gotchas: saving rows deletes the old ones first (flush) because of the (policy, seq) unique key; the chrome-devtools `fill` on a multi-line textarea doesn't fire React's onChange (use a native setter + input event).
- `refactor` merged (PR #9), one branch for all follow-up changes:
   - requests: the nine code-review fixes; list search, filters and sorting (`frontend/src/requestFilter.ts`, kept in the URL); customer reply text, reason category, genuine-case panel, `possible_genuine` flag and the flag bar removed; the screen reads Timeline → Items → Calculation → Decision (one Reason box: optional, required when the amount differs or the calculation is incomplete) → Audit; engine notes (after departure, mid-stay, fee on non-refundable, neighbouring FX rate) listed under the Calculation.
   - policies: no quote highlight on the review screen; a generic "could not extract" warning only (model, prompt and error stay in the audit); rows read back as plain sentences with full ranges ("Cancelled more than 72 hours before check-in: 0% charge"), inputs say "more than" or "from" (with "including exactly this time"); the last row must still reach the start; one "Policies" menu with Suppliers and PYT tabs (`/policies/suppliers`, `/policies/pyt`); "Add supplier" removed (suppliers come from the booking system); supplier prompt v3 (non-refundable = one 100% row, no flag; eval trap added, 1 run of gpt-6-luna passes).

## Next

1. Merge `repo-updates` (general repo changes): README rewritten (what it is, what it does, flow diagram, clone-and-run commands, settings, tests).
- Local run: Postgres via `docker compose up -d db` (port **55432**); port 8000 is taken here, so `uvicorn app.main:app --port 8010` (no `--reload`: it misses changes on this drive) and `API_URL=http://localhost:8010 npx vite` (Vite also misses file changes here: restart it after a frontend change).
