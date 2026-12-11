# Tasks: Requests, refunds and credit notes

**Input**: `specs/002-requests-refunds/` (spec, plan, research, data-model, contracts/http-api.md, quickstart)
**Tests**: required (constitution V): each test task comes before its code and must fail first.
**Paths**: backend under `backend/`, frontend under `frontend/`.

## Phase 1: Setup

- [X] T001 Add `docker-compose.yml` (postgres:16, user/password `trailback`, port 55432 on the host) and `docker/initdb.sql` creating databases `trailback` and `trailback_test`
- [X] T002 Add fastapi, sqlalchemy>=2, psycopg[binary], uvicorn to `backend/pyproject.toml` dependencies, httpx to dev, `packages = ["engine", "app"]`; reinstall the venv
- [X] T003 [P] Scaffold `frontend/` with Vite React TypeScript (`package.json`, `vite.config.ts` proxying `/api` → `http://localhost:8000`, `index.html`, `src/main.tsx`), React Router, Vitest

## Phase 2: Foundational

- [X] T004 `backend/app/config.py`: `DATABASE_URL`, `TEST_DATABASE_URL`, `TRAILBACK_USER` from env with the quickstart defaults
- [X] T005 `backend/app/db.py`: SQLAlchemy engine, `SessionLocal`, `Base`, `get_session` dependency
- [X] T006 `backend/app/models.py`: the 12 tables with the constraints in data-model.md (check constraints for every enum: status "draft/active/inactive/rejected", cutoff_unit "seconds/calendar_days/inr", charge_type "percent/fixed/unknown", fee_unit "per_item/per_passenger", request status "open/decided/duplicate", settlement_mode "credit_note/bank_transfer/upi/card_reversal", settlement_status "pending/settled"; partial unique index: one active policy per supplier; `refunds.request_id` PK; `credit_notes.request_id` unique)
- [X] T007 `backend/tests/api/conftest.py`: create_all on `trailback_test`, seed once per session, per-test connection + transaction rolled back (`join_transaction_mode="create_savepoint"`), `client` fixture overriding `get_session`; skip API tests with a clear message if the database is unreachable
- [X] T008 Test `backend/tests/api/test_seed.py`: counts (50 bookings, 21 requests, 31 suppliers incl. PYT, 31 active policies), every component has `starts_at`, SUP-299 items have null `policy_id`, others link to their supplier's v1, CR-9005 is `duplicate` with an audit event naming CR-9004, reseed changes nothing
- [X] T009 `backend/app/seed.py` (`python -m app.seed`): load cities (CITY_TZ map), bookings, components (service_window from engine), payments, fx_rates, suppliers, policies + rules from `backend/seed/policies.json`, requests as open (requested_at IST); idempotent (skip if loaded); run the duplicate scan (research 8) — makes T008 pass
- [X] T010 Move the city → timezone map to one place (`backend/app/seed.py`) and import it from `backend/tests/conftest.py`

## Phase 3: User Story 1 — every open request priced and explained (P1) 🎯 MVP

**Independent test**: seeded DB; list and each request match the golden table.

- [X] T011 [US1] Test `backend/tests/api/test_requests.py`: list has 21 rows; each open request's `amount` equals the 001 golden refund (import `GOLDEN` from `tests/test_golden.py`); CR-9005 duplicate with null calculation and `duplicate_of` CR-9004; CR-9002 Emirates working text and refund "755783"; CR-9020 balance due flag; CR-9014 `no_policy` flag; CSV export has a header and 21 rows; 404 for an unknown id
- [X] T012 [US1] `backend/app/service.py`: `load_inputs(session, request_id)` → engine Request, Booking (items with is_active, policy rows of `policy_id`, `supplier_has_draft`; `earlier_refunds_inr` from decided refunds), PYT active policy, fx map; `calculate()` → breakdown dict (research 6, money as strings, lines + starts_at/ends_at/timezone/type/rules); `list_flags()` (research 9); `already cancelled in CR-xxxx` lookup from stored breakdowns
- [X] T013 [US1] `backend/app/main.py`: `GET /api/requests`, `GET /api/requests.csv`, `GET /api/requests/{id}`, `GET /api/config` per contracts/http-api.md; plain error messages — makes T011 pass
- [ ] T014 [P] [US1] Test then code `frontend/src/format.ts` + `format.test.ts`: `rupees("234550")` → "₹2,34,550", negatives "−₹690", `lead()` text
- [ ] T015 [US1] `frontend/src/api.ts` (fetch wrapper, errors shown as messages) and `frontend/src/RequestsList.tsx`: table with the list columns, flag chips, CSV export link, row → request screen
- [ ] T016 [US1] `frontend/src/RequestScreen.tsx`: header (booking, payments, request, reason), timeline (one row per item: request moment vs start and cutoffs, colour by charge/status), item table (status, start local + IST, lead, row + quote, FX, charge, working), money panel, blocked items + "calculation incomplete", duplicate view, audit trail; `frontend/src/styles.css` per design doc B7

## Phase 4: User Story 2 — decide and record the settlement (P1)

**Independent test**: decide CR-9010 and CR-9004 via the API; check refund, items, credit note, audit.

- [ ] T017 [US2] Test `backend/tests/api/test_decide.py`: CR-9010 bank transfer 54809 with reason → decided, refund stores calculated 9099/14176, final, reason, breakdown; its cancel items inactive; audit event; CR-9010 changed amount without reason → 400; CR-9004 credit note → final default 123002, credit note `CN-CR-9004` expiring decision date + 12 months, settled; credit note with 0 → 400; deciding twice → 409; deciding CR-9005 → 409; decided request GET returns stored breakdown even after an FX row is changed; PATCH pending refund audited with before/after; PATCH settled → 409; second request on a booking (labelled invented) sees `already_cancelled` and reduced paid
- [ ] T018 [US2] `backend/app/service.py`: `decide()`, `update_refund()` (lock request `FOR UPDATE`, validation per data-model rules, one transaction, audit events with actor from config) — makes T017 pass
- [ ] T019 [US2] `backend/app/main.py`: `POST /api/requests/{id}/decide`, `PATCH /api/refunds/{id}`
- [ ] T020 [US2] `frontend/src/RequestScreen.tsx`: Decide panel (mode, final amount prefilled by mode, reason required when changed or incomplete, server errors shown), decided view (stored breakdown, refund details, edit while pending)

## Phase 5: User Story 3 — refunds queue (P2)

- [ ] T021 [US3] Test `backend/tests/api/test_refunds.py`: after decisions, each tab's rows, count and total; settle without ref → 400; settle a credit note → 400; settle with ref → settled, audit event, appears under Settled; settle again → 409
- [ ] T022 [US3] `backend/app/service.py` `refunds_tab()`, `settle()`; `backend/app/main.py` `GET /api/refunds`, `POST /api/refunds/{id}/settle` — makes T021 pass
- [ ] T023 [US3] `frontend/src/Refunds.tsx`: four tabs with count and total, Mark settled with reference

## Phase 6: User Story 4 — genuine cases and customer explanation (P3)

- [ ] T024 [US4] Tests in `backend/tests/api/test_requests.py`: keyword categories on the sample reasons (one per category present in the data), `possible_genuine` flag, PATCH category audited, context (insurance on booking, non-refundable amount, mid-trip), explanation amounts equal the totals
- [ ] T025 [US4] `backend/app/service.py` `categorise()`, `explain()`, context; `backend/app/main.py` `PATCH /api/requests/{id}/category`; category saved on first view — makes T024 pass
- [ ] T026 [US4] `frontend/src/RequestScreen.tsx`: genuine-case panel (editable category, context) and the customer explanation with a copy button

## Phase 7: Polish

- [ ] T027 Run the quickstart end to end (compose, seed, API, frontend) and check every validation scenario in the browser
- [ ] T028 Update `README.md` (run steps) and `CLAUDE.md` (status, next); full test run green

## Dependencies

Setup → Foundational (T004–T010) → US1 → US2 → US3; US4 needs only US1. Backend tests before backend code in every story; frontend tasks follow their story's API.

## Parallel opportunities

T003 alongside T001–T002; T014 alongside T012–T013; US4 backend (T024–T025) alongside US2/US3 frontend.

## Implementation strategy

MVP = Phases 1–3 (priced, explained list and screen). Then US2 (decisions), US3 (queue), US4 (judgement aids), Polish. Commit per phase.
