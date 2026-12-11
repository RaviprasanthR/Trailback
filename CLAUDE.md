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
- Gotchas: saving rows deletes the old ones first (flush) because of the (policy, seq) unique key; the chrome-devtools `fill` on a multi-line textarea doesn't fire React's onChange (use a native setter + input event).

## Next

1. Merge `fix-review-findings` (code review: upload names kept to a base name, extraction off the event loop, rupee rounding, zero-refund reply, empty CSV, paise in the amount box, stale error, copied file, stray file).
2. Merge `request-list-filters` (from `fix-review-findings`): request list search (request, booking, customer), status/flag/settlement filters and column sorting, kept in the URL; logic in `frontend/src/requestFilter.ts`.
3. Merge `remove-customer-reply` (from `request-list-filters`): the customer reply text is gone from the request screen, the API (`explanation` field, `service.explain`) and the docs; the genuine-case card stands alone.
4. Merge `decide-beside-money` (from `remove-customer-reply`): Decide sits to the right of Money and Genuine case (one column on narrow screens); the Reason box shows only when the amount differs from the calculated one or the calculation is incomplete.
5. The full README, only when the user says so.
- Local run: Postgres via `docker compose up -d db` (port **55432**); port 8000 is taken here, so `uvicorn app.main:app --port 8010` (no `--reload`: it misses changes on this drive) and `API_URL=http://localhost:8010 npx vite`.
