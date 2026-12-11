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

## Status (2026-12-11)

- 001 done: `backend/engine/` (types, timing, pricing, checks), `backend/seed/policies.json` (30 suppliers + PYT fee rows, active v1), `backend/tests/` (124 tests; loaders in `tests/conftest.py` read `data/` and the seed). All tasks T001–T024 marked done.
- Run: `cd backend && .venv/Scripts/python -m pytest -q` (venv: `python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]"`).
- Gotcha fixed: subtract datetimes in UTC (same-tzinfo subtraction ignores DST) — `engine/timing.py`.
- 003 done: `app/policies.py` (versions, rows, checks, approve/reject, suppliers), `app/extract.py` (file reading, OpenAI structured call, retry), `prompts/*.v2.md` (numbers copied as written; `to_rows` converts), `eval/` (run_eval + traps; model choice in `docs/decisions/llm-model-choice.md`: gpt-6-luna); screens Suppliers, PolicyReview, PytPolicy. Dev DB recreated and reseeded; it now holds SUP-299 v1 (manual, active) and a rejected SUP-101 v2 from the walkthrough.
- API layout: `app/main.py` holds the login and error handlers only; endpoints are routers in `app/routes/` (`requests.py`: requests and refunds; `policies.py`: suppliers and policy versions).
- Schema changes: no migrations (create_all only). An existing DB needs `ALTER TABLE` or a reset; the dev DB was altered that way (requests lost `reason_category` and `case_note`).
- Gotchas: saving rows deletes the old ones first (flush) because of the (policy, seq) unique key; the chrome-devtools `fill` on a multi-line textarea doesn't fire React's onChange (use a native setter + input event).

## Next

1. Merge `refactor` (one branch for all follow-up changes): the nine code-review fixes; request list search, filters and sorting (`frontend/src/requestFilter.ts`, kept in the URL); customer reply text removed (API, screen, docs); request screen reads Timeline → Items → Calculation (the money panel) → Decision (settlement, final amount, one Reason box: optional, required when the amount differs or the calculation is incomplete) → Audit; reason category, genuine-case panel and `possible_genuine` flag removed; the flag bar above the timeline removed (flags stay on the list); the policy review screen (suppliers and PYT) no longer highlights the selected row's quote in the text.; it shows only a generic "could not extract" warning (model, prompt and error stay in the audit).; rows read back as plain sentences ("Cancelled 72 hours or less before check-in: full charge (100%)"); time after the last row is charged 100% (the "last row must reach the start" check is gone); "Add supplier" removed (suppliers come from the booking system; API, screen, docs); supplier prompt v3 (non-refundable = one 100% row, no flag; eval trap added, 1 run of gpt-6-luna passes) and the inputs say "from" / "including exactly this time".
2. The full README, only when the user says so.
- Local run: Postgres via `docker compose up -d db` (port **55432**); port 8000 is taken here, so `uvicorn app.main:app --port 8010` (no `--reload`: it misses changes on this drive) and `API_URL=http://localhost:8010 npx vite`.
