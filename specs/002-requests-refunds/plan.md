# Implementation Plan: Requests, refunds and credit notes

**Branch**: `002-requests-refunds` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/002-requests-refunds/spec.md`

## Summary

A FastAPI backend over Postgres and a small React app around the 001 engine. A seed command loads the sample data and the seeded policy rows, links each item to its policy version, and marks duplicates. The API prices open requests live with the engine, stores a decision (refund row with the full breakdown, inactive items, credit note, audit event) in one transaction, and serves the refunds queue. The React app has three screens: requests list, request screen, refunds.

## Technical Context

**Language/Version**: Python 3.12; TypeScript 5 (React 19, Vite)

**Primary Dependencies**: FastAPI, SQLAlchemy 2, psycopg 3, uvicorn; the 001 `engine` package as-is. Frontend: React, React Router, Vite; no UI library. Tests: pytest + FastAPI TestClient (httpx); Vitest for the frontend's few pure helpers.

**Storage**: PostgreSQL 16 in Docker (`docker compose up -d db`). Schema from SQLAlchemy models via `create_all`; no migrations tool.

**Testing**: pytest against a real Postgres test database (`trailback_test`), seeded once per session; each test runs inside a transaction that is rolled back.

**Target Platform**: local machine (Windows/macOS/Linux) with Docker and Node 20+

**Project Type**: web application (`backend/` + `frontend/`)

**Performance Goals**: list of 21 requests priced live in under 1 s; request screen under 300 ms

**Constraints**: one user, name from config (`TRAILBACK_USER`); `DATABASE_URL` from env; money as `Decimal`/`numeric`, sent to the browser as strings; nothing stored while a request is open

**Scale/Scope**: 50 bookings, ~430 items, 21 requests, 30 suppliers; 3 screens, ~10 endpoints

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Status |
|---|---|---|
| I. AI drafts, humans approve | No LLM here. Only active/inactive policy versions are passed to the engine; draft-only suppliers block their items. | Pass |
| II. Deterministic engine | The engine is called unchanged; the service only loads inputs and stores outputs. Decided requests show the stored breakdown. | Pass |
| III. No silent guesses | Blocked items and "calculation incomplete" shown; negative results stay negative (To collect); any final amount different from the calculated one, or on an incomplete calculation, needs a reason. | Pass |
| IV. Audit everything | Every decision, change, category edit, settlement and duplicate mark writes `audit_events` (before, after, actor, time, reason) in the same transaction. Settled refunds locked. | Pass |
| V. Test-first, known answers | API tests first, using the 21 sample requests and the golden amounts; invented cases labelled. | Pass |
| VI. Solve the stated problem only | Three backend modules beyond models, three screens, no auth, no migrations tool, no state library. | Pass |

Post-design re-check: passes; no complexity table needed.

## Project Structure

### Documentation (this feature)

```text
specs/002-requests-refunds/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── http-api.md
└── tasks.md            # next: /speckit-tasks
```

### Source Code (repository root)

```text
docker-compose.yml               # postgres:16, databases trailback and trailback_test
backend/
├── pyproject.toml               # + fastapi, sqlalchemy, psycopg[binary], uvicorn; dev: httpx
├── engine/                      # feature 001, unchanged
├── app/
│   ├── config.py                # DATABASE_URL, TRAILBACK_USER
│   ├── db.py                    # SQLAlchemy engine, session, Base
│   ├── models.py                # the 12 tables (data-model.md)
│   ├── seed.py                  # python -m app.seed: load data/ + seed/policies.json, mark duplicates
│   ├── service.py               # load inputs → engine; flags, category, explanation; decide, update, settle
│   └── main.py                  # FastAPI routes (contracts/http-api.md)
└── tests/
    ├── (001 engine tests)
    └── api/
        ├── conftest.py          # test DB, seed once, rollback per test, TestClient
        ├── test_seed.py
        ├── test_requests.py
        ├── test_decide.py
        └── test_refunds.py
frontend/
├── package.json, vite.config.ts (proxy /api → :8000), index.html
└── src/
    ├── main.tsx, api.ts, format.ts (+ format.test.ts)
    ├── RequestsList.tsx
    ├── RequestScreen.tsx        # header, timeline, items, money, genuine case, explanation, decide, audit
    ├── Refunds.tsx
    └── styles.css
```

**Structure Decision**: web application. The engine stays a sibling package so it never imports the app; the app imports the engine.
