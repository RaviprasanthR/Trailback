# Quickstart: Requests, refunds and credit notes

Prerequisites: Docker, Python 3.12, Node 20+.

```bash
docker compose up -d db                       # Postgres 16 with trailback and trailback_test
cd backend
python -m venv .venv && .venv/Scripts/python -m pip install -e ".[dev]"
.venv/Scripts/python -m pytest -q             # engine + API tests (API tests use trailback_test)
.venv/Scripts/python -m app.seed              # load sample data into trailback (safe to rerun)
.venv/Scripts/uvicorn app.main:app --reload   # http://localhost:8000/api
cd ../frontend && npm install && npm run dev  # http://localhost:5173
```

Environment: `DATABASE_URL` (default `postgresql+psycopg://trailback:trailback@localhost:55432/trailback`), `TEST_DATABASE_URL`, `TRAILBACK_USER` (default `Support agent`).

## Validation scenarios

| Scenario | Expected |
|---|---|
| Open the list | 21 requests; CR-9005 `duplicate`; amounts equal the spec 001 golden refunds |
| Open CR-9002 | Emirates USD fee working; PYT fee slabs; refund ₹7,55,783 |
| Open CR-9020 | Balance due ₹690; flag "fee on non-refundable" |
| Decide CR-9010: bank transfer, ₹54,809, reason | Decided; refund under To pay; its cancelled items inactive; audit event |
| Decide CR-9004: credit note | Final prefilled ₹1,23,002; credit note CN-CR-9004 expiring in 12 months; Settled tab |
| Mark the CR-9010 refund settled with ref | Moves to Settled; locked |
| Export CSV | File with the list's columns |
