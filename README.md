# Trailback

Trailback is a cancellation and refund tool for PickYourTrail's support team.

When a customer cancels all or part of a trip, the team has to work out what each supplier charges, convert
foreign-currency fees, apply PickYourTrail's own fee and settle the refund. Trailback does that calculation the
same way every time, shows every step of the working, and records the decision.

## What it does

- **Prices every cancellation request.** A plain-Python engine reads each booked item's supplier policy, the
  time left before the service starts, FX rates and PickYourTrail's fee bands. It returns each item's charge, the
  refund, the credit-note option and any balance due. No LLM is involved in pricing.
- **Shows its working.** The request screen has a timeline of items against the request moment, the policy row
  applied with its quote from the policy text, and the calculation line by line.
- **Records the decision.** The agent picks the settlement (credit note, bank transfer, UPI or card reversal) and
  the final amount. Changing the calculated amount needs a reason. The calculation is stored with the decision.
- **Tracks the money.** Refunds to pay, balances to collect, credit notes, and refunds marked settled with a reference.
- **Keeps supplier policies as versioned rows.** Upload or paste a policy; an LLM (OpenAI, optional) drafts the
  rows; a person checks them against the text and approves. Each booked item stays on the policy version it was
  booked under.
- **Audits everything.** Every decision, change, settlement, policy edit and approval is recorded with who and when.

## How it works

```mermaid
flowchart LR
    subgraph Policies
        P1[Policy file or text] --> P2[LLM drafts rows<br/>optional]
        P2 --> P3[Review: rows beside the text,<br/>approval checks, reviewer note]
        P3 --> P4[Approve: active version]
    end

    subgraph Requests
        R1[Cancellation request] --> R2[Engine: item status, lead time,<br/>policy row, FX, PYT fee]
        R2 --> R3[Request screen: timeline,<br/>items, calculation]
        R3 --> R4[Decision: settlement,<br/>final amount, reason]
        R4 --> R5[Refunds: to pay, to collect,<br/>credit notes, settled]
    end

    P4 -- policy rows --> R2
    R4 -. stored calculation and audit .-> DB[(PostgreSQL)]
```

Screens: **Requests** (list with search, filters and CSV export; one screen per request), **Refunds** (to pay, to
collect, credit notes, settled) and **Policies** (a Suppliers tab and a PYT tab, each opening the policy review screen).

## Tech stack

Python 3.12, FastAPI, SQLAlchemy, PostgreSQL 16, React 19 with TypeScript and Vite. OpenAI is used only to draft
policy rows.

```
backend/
  engine/     pricing engine (plain Python: no web, database or network code)
  app/        API, database models, services, policy extraction
  prompts/    versioned LLM prompts
  eval/       extraction eval against the sample policies
  seed/       sample supplier and PYT policy rows
  tests/      engine and API tests
frontend/     React app
data/         sample bookings, requests, payments, FX rates and policy texts
docs/, specs/ design, decisions and feature specs
```

## Run it locally

You need **Git**, **Docker**, **Python 3.12+** and **Node 20+**.

**1. Clone and start the database**

```bash
git clone https://github.com/RaviprasanthR/Trailback.git
cd Trailback
docker compose up -d db        # Postgres 16 on localhost:55432, with databases trailback and trailback_test
```

**2. Set up the backend**

```bash
cd backend
python -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"      # Windows: .venv\Scripts\python
```

Create `backend/.env` with your login (the file is git-ignored):

```
TRAILBACK_USER=agent
TRAILBACK_PASSWORD=choose-a-password
# OPENAI_API_KEY=...        optional: drafts policy rows from uploaded text
```

**3. Load the sample data and start the API**

```bash
.venv/bin/python -m app.seed                     # safe to rerun
.venv/bin/python -m uvicorn app.main:app         # API on http://localhost:8000/api
```

**4. Start the frontend** (in a second terminal)

```bash
cd frontend
npm install
npm run dev                                      # app on http://localhost:5173
```

Open http://localhost:5173 and sign in with the user and password from `backend/.env`.

If port 8000 is taken, start the API with `--port 8010` and the frontend with
`API_URL=http://localhost:8010 npm run dev`.

## Settings

Set these in `backend/.env` as `KEY=value` lines, or in the shell (the shell wins).

| Setting | Needed | What it does |
|---|---|---|
| `TRAILBACK_USER`, `TRAILBACK_PASSWORD` | yes | The one login, asked for by the browser. The name is recorded on every decision and audit event. |
| `OPENAI_API_KEY` | no | Drafts policy rows from uploaded text. Without it, a new policy version opens empty for manual entry. Pricing never needs it. |
| `OPENAI_MODEL` | no | Default `gpt-6-luna`, chosen by the eval (`docs/decisions/llm-model-choice.md`). |
| `DATABASE_URL`, `TEST_DATABASE_URL` | no | Default to the Docker database on port 55432. |
| `STORAGE_DIR` | no | Where uploaded policy files are kept. Default `backend/storage`. |

## Tests

```bash
cd backend && .venv/bin/python -m pytest -q      # engine and API tests (API tests use trailback_test)
cd frontend && npm test                          # frontend unit tests
```

**Extraction eval** (calls OpenAI and sends it the sample policy texts):

```bash
cd backend && .venv/bin/python -m eval.run_eval --models gpt-6-luna --runs 1
```

It scores the 30 sample supplier policies plus four trap texts, prints cost and time, and exits 1 if a run is
below the pass bar.

## Good to know

- **No migrations.** `app.seed` creates any missing tables but never changes existing ones. After pulling a
  schema change, reset the local database and reseed:

  ```bash
  cd backend
  .venv/bin/python -c "from app.db import Base, engine; import app.models; Base.metadata.drop_all(engine); Base.metadata.create_all(engine)"
  .venv/bin/python -m app.seed
  ```
- **Commit messages** follow `[<branch> - <feature>] If applied this commit will <change>`. Turn on the check
  after cloning: `git config core.hooksPath .githooks`.

## Documentation

- Design: `docs/specs/2026-12-10-refund-tool-design.md`
- Data model and architecture: `docs/design/data-model-and-architecture.html`
- Feature specs: `specs/001-refund-engine`, `specs/002-requests-refunds`, `specs/003-supplier-policies`
- LLM model choice and eval setup: `docs/decisions/`
