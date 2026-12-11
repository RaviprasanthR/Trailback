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

Settings (environment): `DATABASE_URL`, `TEST_DATABASE_URL`, `TRAILBACK_USER` and `TRAILBACK_PASSWORD` (required:
the one login, asked for by the browser on every API call; the name is recorded on every decision and audit event), `OPENAI_API_KEY` (optional: drafts policy rows from
uploaded text; without it a new version opens empty for manual entry, and pricing never needs it),
`OPENAI_MODEL` (default `gpt-6-luna`, chosen by the eval), `STORAGE_DIR` (uploaded policy files; default `backend/storage`).
Set them in the shell or as `KEY=value` lines in `backend/.env` (git-ignored; the shell wins).

The schema is created at startup, without migrations. After pulling a schema change, recreate the local
database and reseed:
`.venv/Scripts/python -c "from app.db import Base, engine; import app.models; Base.metadata.drop_all(engine); Base.metadata.create_all(engine)"`
then `.venv/Scripts/python -m app.seed`.

Extraction eval (calls the real model; sends the sample policy texts to OpenAI):
`.venv/Scripts/python -m eval.run_eval [--models a,b] [--runs N] [--out results.json]` scores the 30 sample
policies plus three traps (prompt injection, missing charge, foreign-currency fee) per model and run, prints cost,
time and why each failed case failed, and exits 1 if any run is below the thresholds (schema 100 %, rows 90 %,
injection 100 %). How the model was chosen: `docs/decisions/llm-model-choice.md`.

Screens: requests list (live amounts, flags, CSV export) → request screen (timeline, items with policy quotes and
working, money panel, genuine case, customer explanation, decide) → refunds (to pay, to collect, credit notes,
settled) → suppliers (drafts waiting, versions, add supplier, upload or paste a new version) → policy review
(text beside editable rows, approval checks, flags and note, approve, reject, edit as new version) → PYT policy
(fee bands, versions).

After cloning, enable the commit message check: `git config core.hooksPath .githooks`
