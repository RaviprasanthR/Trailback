# Trailback

Cancellation and refund tool for PickYourTrail's support team. A deterministic engine prices each cancellation
request from supplier policies (stored as ordered rows), FX rates and PYT's fee bands. The web app shows the
calculation, records the decision, credit note and settlement. Supplier policies are drafted by an LLM and approved
by a person. Setup for people is in `README.md`.

## Stack and layout

Python 3.12, FastAPI, SQLAlchemy 2, PostgreSQL 16 (Docker), React 19 + TypeScript + Vite. OpenAI is used only to
draft policy rows.

- `backend/engine/`: pricing engine, plain Python (no FastAPI, database or network code). Types, timing, pricing, checks.
- `backend/app/`: `main.py` (login and error handlers), `routes/` (`requests.py`: requests and refunds; `policies.py`:
  suppliers and policy versions), `service.py` (requests, decisions, refunds), `policies.py` (versions, rows, checks,
  approve/reject), `extract.py` (file reading, OpenAI structured call, retry), `seed.py`, `models.py`, `config.py`.
- `backend/prompts/`: versioned prompts; a change is a new file (supplier v3, PYT v2 in use).
- `backend/eval/`: extraction eval (`python -m eval.run_eval`; calls OpenAI, costs money: run only when asked).
- `backend/seed/policies.json`: the sample policies as rows. `data/`: sample bookings, requests, payments, FX, policy texts.
- `frontend/src/`: one file per screen (`RequestsList`, `RequestScreen`, `Refunds`, `Suppliers`, `PytPolicy`, `PolicyReview`).
- `specs/NNN-*/`: Spec Kit feature specs, plans and tasks. `docs/`: design, data model, decisions.

## Commands

Use `.venv/bin/` on macOS/Linux, `.venv/Scripts/` on Windows.

```bash
docker compose up -d db                            # Postgres on localhost:55432 (trailback, trailback_test)
cd backend && .venv/bin/python -m app.seed         # creates missing tables, loads sample data once (idempotent)
.venv/bin/python -m uvicorn app.main:app           # API on :8000 (frontend: API_URL=http://localhost:<port> if not 8000)
.venv/bin/python -m pytest -q                      # engine + API tests
cd frontend && npm run dev                         # app on :5173, proxies /api to the API
npx tsc -b && npm test                             # type check + frontend tests
```

## Rules

- Test-first: write the failing test, watch it fail, then the code. Run the backend tests and `tsc -b` before committing.
- Keep it simple: the smallest change that works; one user, no roles.
- New features follow Spec Kit: spec → plan → tasks → implement, in `specs/`. Keep specs and `docs/` in step with code changes.
- Work on a branch and merge to `main` by pull request; never commit straight to `main`.
- Commit subjects: `[<branch> - <feature>] If applied this commit will <change>`, short body (hook `.githooks/commit-msg`;
  enable with `git config core.hooksPath .githooks`).
- No secrets in the repo. Settings come from `backend/.env` (git-ignored): never read, print or commit it.
- `data/` is private sample data: never publish it or send it to outside services. The one exception: policy text is
  sent to OpenAI for extraction (the app and the eval).
- Pricing never uses the LLM. Rulings are policy data (rows plus a reviewer note), not code.
- Neutral wording in anything committed: describe the product, not how or for whom it was built.

## Domain notes

- A policy is ordered rows; the first row where lead > cutoff (or = cutoff and `includes_cutoff`) applies. The last
  row must have cutoff 0, included (approval check). PYT's rows are fee slabs on the value cancelled (`cutoff_unit = inr`).
- Each booked item keeps the policy version active when it was booked; approving a new version only links items that
  had none. The PYT fee uses the active PYT version at the time of calculation.
- An open request is recalculated on every view; deciding stores the calculation in `refunds.breakdown` for good.

## Gotchas

- Subtract datetimes in UTC (same-tzinfo subtraction ignores DST): `engine/timing.py`.
- No migrations: `app.seed` only creates missing tables. After changing a model, an existing database needs
  `ALTER TABLE` or a reset (`Base.metadata.drop_all` / `create_all`, then `app.seed`).
- Two databases on purpose: API tests drop and recreate `trailback_test`; the app uses `trailback`.
- Saving policy rows deletes the old ones first (flush) because of the (policy, seq) unique key.
- On some drives file watching misses changes: run uvicorn without `--reload`, and restart Vite after frontend edits.
