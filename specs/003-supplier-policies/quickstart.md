# Quickstart: Supplier and PYT policies

Prerequisites: as 002 (README "Run it"). The schema gains a column: recreate the local database once, then reseed.

```bash
cd backend
.venv/Scripts/python -m pip install -e ".[dev]"       # + openai, pypdf, python-docx, python-multipart
.venv/Scripts/python -m pytest -q                     # API tests use a fake extractor: no key, no network
.venv/Scripts/python -c "from app.db import Base, engine; import app.models; Base.metadata.drop_all(engine)"
.venv/Scripts/python -m app.seed
OPENAI_API_KEY=... .venv/Scripts/python -m uvicorn app.main:app   # key optional: without it, drafts open empty
.venv/Scripts/python -m eval.run_eval                 # needs OPENAI_API_KEY; scores extraction on the data pack
```

Environment: `OPENAI_API_KEY` (optional), `OPENAI_MODEL` (default `gpt-4.1-mini` until the eval pins one).

## Validation scenarios

| Scenario | Expected |
|---|---|
| Open Suppliers | 31 suppliers; SUP-299 "none"; drafts waiting 0 |
| New version for SUP-299, paste a two-line policy, no key | Empty draft with the text and the "Could not extract the rules" warning; add rows by hand; checks pass; approve; CR-9014's kayak line is priced by the rows |
| Same with a key | Rows drafted with quotes; extraction cost shown on the version |
| Edit SUP-109 v1 | Draft v2 with the seeded rows; drafts waiting 1; SUP-109 items still priced by v1 |
| Set a row's charge to unknown | "row n: charge not set"; Approve disabled |
| Reject the draft with a reason | Status rejected; audit event |
| PYT policy: edit, top band 2 %, approve | CR-9004's PYT fee changes; a decided request keeps its stored fee |
| Upload a scanned PDF | Refused: no readable text, paste it instead |
