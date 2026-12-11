# Trailback

Cancellation and refund tool for PickYourTrail's support team. Work in progress.

- Design: `docs/specs/2026-12-10-refund-tool-design.md`
- Specs: `specs/`
- Sample data: `data/`

Stack: Python, FastAPI, PostgreSQL, React.

## Run it

Needs Docker, Python 3.12 and Node 20+.

```bash
docker compose up -d db                        # Postgres 16 on localhost:55432 (trailback, trailback_test)
cd backend
python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m pytest -q              # engine + API tests (API tests use trailback_test)
.venv/Scripts/python -m app.seed               # load the sample data (safe to rerun)
.venv/Scripts/python -m uvicorn app.main:app   # API on http://localhost:8000/api
cd ../frontend && npm install && npm run dev   # app on http://localhost:5173
```

On macOS/Linux use `.venv/bin/` instead of `.venv/Scripts/`. If port 8000 is taken, run the API with
`--port 8010` and start the frontend with `API_URL=http://localhost:8010 npm run dev`.

Settings (environment): `DATABASE_URL`, `TEST_DATABASE_URL`, `TRAILBACK_USER` (the name recorded on every
decision and audit event; default `Support agent`).

Screens: requests list (live amounts, flags, CSV export) → request screen (timeline, items with policy quotes and
working, money panel, genuine case, customer explanation, decide) → refunds (to pay, to collect, credit notes,
settled).

After cloning, enable the commit message check: `git config core.hooksPath .githooks`
