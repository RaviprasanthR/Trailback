# Quickstart: Refund Engine

## Prerequisites

Python 3.12. From the repo root:

```bash
cd backend
python -m venv .venv && . .venv/Scripts/activate   # Windows Git Bash; use .venv/bin/activate elsewhere
pip install -e ".[dev]"
```

## Run the checks

```bash
pytest                       # everything
pytest tests/test_golden.py  # the 26 golden cases (SC-001)
```

Expected: all pass; the golden run reports 26 passed.

## Scenarios that prove the feature

| Scenario | Test | Expected |
|---|---|---|
| Worked example 1 | `test_golden.py::WE-1` | charges ₹65,310, fee ₹4,530, refund ₹20,760 |
| Timezone trap | `test_golden.py::CR-9020` | lead 23 h, charge ₹13,790 |
| No policy on file | `test_golden.py::CR-9014` | kayak 100% with note |
| Exactly 24 h, "more than" | `test_boundaries.py` (SUP-404) | fee charged |
| Calendar days | `test_boundaries.py` (SUP-303) | 23:59 day before free, 00:01 same day 100% |
| Draft-only policy | `test_pricing.py` | item blocked, result incomplete |
| Second request | `test_pricing.py` | inactive item excluded, paid reduced |
| Invalid rows | `test_checks.py` | each fails naming the row |

See [contracts/engine-api.md](contracts/engine-api.md) for the functions under test.
