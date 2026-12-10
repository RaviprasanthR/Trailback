# Implementation Plan: Refund Engine

**Branch**: `001-refund-engine` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/001-refund-engine/spec.md`

## Summary

A pure Python package, `engine`, that prices a cancellation request: item status, lead time, the first policy row that applies, the charge, then totals (paid, kept, supplier charges, PYT fee slabs, credit note option, refund or balance due), with an explanation for every figure and blocked items instead of guesses. It also holds the approval checks for policy rows and the function that works out an item's service start and end. No web, database or LLM code. Built test-first against the 26 golden cases and the sample data's policies, written as rows in a checked-in fixture that later features also seed from.

## Technical Context

**Language/Version**: Python 3.12

**Primary Dependencies**: standard library only (`decimal`, `zoneinfo`, `dataclasses`, `datetime`); `tzdata` on Windows, where `zoneinfo` has no system database. Tests: `pytest`.

**Storage**: N/A (inputs are plain objects; the test loader reads the sample data CSVs and the policy fixture)

**Testing**: pytest; golden tests over the 26 cases, boundary tests per cutoff, checks tests with valid and invalid rows

**Target Platform**: any Python 3.12; imported by the FastAPI backend in feature 002

**Project Type**: library inside `backend/`

**Performance Goals**: all 26 cases priced in under 1 s (SC-007); measured ~3 µs per item in the prototype

**Constraints**: deterministic (same inputs → same output); `Decimal` only for money and rates; no imports of web, DB or network modules

**Scale/Scope**: 30 supplier policies + PYT fee rows; 26 golden cases; ~430 items in the sample data

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Status |
|---|---|---|
| I. AI drafts, humans approve | No LLM in this feature. The engine reads only approved rows (statuses resolved by the caller); `unknown` charges fail the checks. | Pass |
| II. Deterministic engine | Pure functions, no I/O; ordered rows, first row that applies; blocking for draft-only policy, missing FX rate, no row. | Pass |
| III. No silent guesses | Blocked items carry a reason; negative totals reported as balance due; no-policy items charged 100% with a visible note. | Pass |
| IV. Audit everything | No state changes here; the result records the policy versions used so feature 002 can store it. | Pass (N/A) |
| V. Test-first, known answers | Every module starts from a failing test; golden cases, cutoff boundaries, calendar days, timezones, blocked paths, checks. | Pass |
| VI. Solve the stated problem only | Four modules, standard library only, no plugin points. | Pass |

Post-design re-check: still passes; no violations, so no complexity table.

## Project Structure

### Documentation (this feature)

```text
specs/001-refund-engine/
├── plan.md              # this file
├── research.md          # decisions behind the design
├── data-model.md        # engine input and output types
├── quickstart.md        # how to run and check it
├── contracts/
│   └── engine-api.md    # the public functions
└── tasks.md             # next: /speckit-tasks
```

### Source Code (repository root)

```text
backend/
├── pyproject.toml            # package + pytest config; deps: tzdata; dev: pytest
├── engine/
│   ├── __init__.py           # public API (contracts/engine-api.md)
│   ├── types.py              # dataclasses: Item, Booking, Request, Policy, Rule, Result, ...
│   ├── timing.py             # service_window(), lead time (seconds / calendar days)
│   ├── pricing.py            # price_request(): status, row, charge, FX, PYT slabs, totals, flags
│   └── checks.py             # check_policy(): approval checks
├── seed/
│   └── policies.json         # 30 supplier policies + PYT fee rows (active v1, with reviewer notes)
└── tests/
    ├── conftest.py           # loads data CSVs + seed/policies.json into engine types
    ├── test_timing.py
    ├── test_pricing.py       # rows, charges, FX, rounding, blocking, second request
    ├── test_boundaries.py    # every cutoff: at, −1 min, +1 min
    ├── test_checks.py
    └── test_golden.py        # 26 cases vs the spec's golden table
```

**Structure Decision**: one `backend/` project, because features 002 and 003 add the FastAPI app and seed loader beside `engine/`. The engine is a top-level package so the API imports it and it imports nothing back. `seed/policies.json` is shared: tests use it now, the seed loader in 002 writes it to Postgres.

## Complexity Tracking

None.
