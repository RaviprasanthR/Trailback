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
| 001 | Refund engine (pure Python) | `001-refund-engine` | implemented: 124 tests pass (26/26 golden); PR #1 open, in review |
| 002 | Requests, refunds, credit notes (API, DB, seed, UI) | `002-requests-refunds` (from 001) | T001–T028 done (US1–US4: list, request screen, decide, refunds queue, genuine case, explanation; 187 backend + 6 frontend tests; quickstart checked in the browser); PR #2 open, stacked on #1 |
| 003 | Supplier and PYT policies (upload, LLM rows, review, approve) | — | not started |

## Status (2026-12-11)

- 001 done: `backend/engine/` (types, timing, pricing, checks), `backend/seed/policies.json` (30 suppliers + PYT fee rows, active v1), `backend/tests/` (124 tests; loaders in `tests/conftest.py` read `data/` and the seed). All tasks T001–T024 marked done.
- Run: `cd backend && .venv/Scripts/python -m pytest -q` (venv: `python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]"`).
- Gotcha fixed: subtract datetimes in UTC (same-tzinfo subtraction ignores DST) — `engine/timing.py`.

## Next

1. 002 is complete: PR #2 (base `001-refund-engine`). Postgres: start Docker Desktop, `docker compose up -d db` (host port **55432**: local Postgres installs hold 5432 and 5433). API tests use `trailback_test`; `tests/api/__init__.py` exists so its conftest doesn't clash. Port 8000 is taken by a Docker container here: run `uvicorn app.main:app --port 8010` and `API_URL=http://localhost:8010 npx vite` (proxy target defaults to 8000).
2. When PR #1 merges, retarget PR #2 to `main` (`gh pr edit 2 --base main`; rebase onto `main` if #1 was squashed).
3. Feature 003 (supplier and PYT policies: upload, LLM rows, review, approve), then the full README.
