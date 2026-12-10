# Tasks: Refund Engine

**Input**: `specs/001-refund-engine/` (plan.md, spec.md, data-model.md, contracts/engine-api.md, research.md, quickstart.md)

**Tests**: required. The constitution (principle V) makes this feature test-first: write each test, run it, see it fail, then write the code.

**Format**: `- [ ] T### [P?] [US?] Description with file path`. [P] = can run in parallel (different files, no unfinished dependency).

Paths are relative to the repo root. Run tests from `backend/` with `pytest`.

---

## Phase 1: Setup

- [ ] T001 Create `backend/pyproject.toml`: project `trailback-backend`, Python `>=3.12`, package `engine`, dependency `tzdata`, optional `dev` = `pytest`; `[tool.pytest.ini_options] testpaths = ["tests"]`. Create empty `backend/engine/__init__.py` and `backend/tests/__init__.py`.
- [ ] T002 Create `backend/.venv`, run `pip install -e ".[dev]"` and `pytest` from `backend/` (0 tests collected, no errors).

---

## Phase 2: Foundational (blocks every story)

- [ ] T003 [P] Write the engine types as frozen dataclasses in `backend/engine/types.py`, exactly as in `data-model.md`: `Rule` (seq, cutoff:int, includes_cutoff:bool, charge_type in {"percent","fixed","unknown"}, charge_percent:Decimal|None "0–100", fee_amount:Decimal|None, fee_currency:str|None, fee_unit in {"per_item","per_passenger"}|None, source_quote:str, flag:str|None), `Policy` (id, supplier_id, version_no, status in {"draft","active","inactive","rejected"}, cutoff_unit in {"seconds","calendar_days","inr"}, reviewer_note, rules: tuple[Rule,...]), `Item`, `Booking`, `Request`, `ItemLine`, `Totals`, `Flag`, `Result`, `CheckResult`.
- [ ] T004 [P] Write failing tests in `backend/tests/test_timing.py` for `service_window`: Phuket tour 2026-12-19 11:00 → starts 04:00 UTC; blank time → 00:00 local; visa/insurance use `Asia/Kolkata`; hotel 3 nights ends at checkout date 00:00 local; Paris 2027-03-29 10:00 is CEST (08:00 UTC) while 2027-03-27 09:00 is CET (08:00 UTC). Also `lead_seconds(starts_at, requested_at)` and `lead_days(starts_at, requested_at, tz)` (local date difference): CR-9020 lead = 23 h; SUP-303 23:59 local the day before → 1, 00:01 same day → 0.
- [ ] T005 Implement `service_window`, `lead_seconds`, `lead_days` in `backend/engine/timing.py` (zoneinfo; research.md §3) until T004 passes.
- [ ] T006 [P] Create `backend/seed/policies.json`: `{"suppliers": {"SUP-101": {"version_no": 1, "status": "active", "cutoff_unit": "seconds", "reviewer_note": null, "rules": [{"seq": 1, "cutoff": 259200, "includes_cutoff": true, "charge_type": "percent", "charge_percent": 0, "source_quote": "…", "flag": null}, …]}, …}, "PYT": {…}}` for all 30 policies in `data/supplier_policies.md` (no SUP-299) and PYT's fee bands (cutoff_unit `inr`: 200000 → 1%, 100000 → 3%, 0 → 5%). Map wording with design doc A5.5 (hours × 3600; "more than" → includes false; "N to M days" → cutoff N days, includes true; SUP-303 calendar_days). Quotes must be verbatim sentences from the policy file. Rulings with reviewer notes and flags: SUP-109 (100% within 7 days), SUP-105 (travel date = check-in), SUP-203/501/601 (one row, cutoff 0, 100%), SUP-403 (USD fee, flag). The sample rows in design doc B5 and `docs/design/data-model-and-architecture.html` are the reference for 8 of them.
- [ ] T007 Write `backend/tests/conftest.py`: loaders that read `data/*.csv` and `backend/seed/policies.json` into engine types (city → IANA zone: Delhi/Mumbai/Chennai/Bengaluru Asia/Kolkata; Bangkok/Phuket/Krabi Asia/Bangkok; Singapore Asia/Singapore; Ubud/Seminyak/Denpasar Asia/Makassar; Paris Europe/Paris; Interlaken/Zurich Europe/Zurich; Amsterdam Europe/Amsterdam; `starts_at`/`ends_at` via `service_window`; `requested_at_ist` in Asia/Kolkata); fixtures `bookings`, `fx`, `policies`, `pyt_policy`, and `make_case(case_id)` returning `(Request, Booking)` for WE-1..WE-5 (request time and scope from `analysis/cases.json`) and CR-9001..CR-9021.

**Checkpoint**: types, timing and data loading work; stories can start.

---

## Phase 3: User Story 1 — Price a cancellation request (P1) 🎯 MVP

**Goal**: totals for any request, matching the 26 golden cases.
**Independent test**: `pytest tests/test_golden.py` → 26 passed.

- [ ] T008 [P] [US1] Write `backend/tests/test_golden.py`: one parametrised test per row of the spec's golden table (Paid, Kept, Cancelled value, Supplier charges, PYT fee, Credit note option, Refund) calling `price_request`; plus US1 acceptance scenarios (WE-3 hotel lines ₹15,185 and ₹8,910; CR-9020 lead 23 h; CR-9010 used items kept ₹87,700; CR-9014 kayak 100% with note "no policy on file").
- [ ] T009 [P] [US1] Write `backend/tests/test_pricing.py::test_rows_*`: first row that applies, with `includes_cutoff` at exactly the cutoff (SUP-404 exactly 24 h → fee; SUP-201 exactly 24 h → free; SUP-102 exactly 168 h → 50%); percent of sell price; fixed fee × travellers for `per_passenger`, × 1 for `per_item`; FX on request date, missing date → higher of neighbouring rates; cap at sell price; half-to-even rounding (₹693.50 → ₹694, ₹1,992.50 → ₹1,992); PYT slabs (₹2,34,550 → ₹8,346; ₹2,50,000 → ₹8,500).
- [ ] T010 [P] [US1] Write `backend/tests/test_boundaries.py`: for every seed policy with unit seconds, each non-zero cutoff at exactly the cutoff, −60 s and +60 s, expecting the row given by FR-008; SUP-303 at 23:59 day-before and 00:01 same-day local; SUP-104 72 h counted from 15:00 Asia/Singapore.
- [ ] T011 [US1] Implement statuses (FR-005/006: `keep`, `past`, `used`, `instay`, `cancel`) and row lookup (FR-008, research.md §4) in `backend/engine/pricing.py`.
- [ ] T012 [US1] Implement charges in `backend/engine/pricing.py`: percent, fixed with FX and neighbouring-date rule, cap, rounding (FR-010..FR-013); no policy and no draft → 100% with note (FR-009).
- [ ] T013 [US1] Implement totals and PYT slabs in `backend/engine/pricing.py` (FR-014, research.md §5) and `price_request` returning `Result`; export `service_window` and `price_request` from `backend/engine/__init__.py`. Run T008–T010 until green.

**Checkpoint**: 26/26 golden cases pass.

---

## Phase 4: User Story 2 — Explain every number (P1)

**Goal**: every line and total carries its working.
**Independent test**: CR-9002 Emirates line reads "USD 150 × 4 passengers = USD 600 @ 91.4737 (2026-12-01) = ₹54,884"; WE-4 fee shows ₹693.50 → ₹694.

- [ ] T014 [P] [US2] Write `backend/tests/test_explain.py`: the two strings above; a capped line says "capped" with the uncapped figure; a neighbouring FX date is named; each `cancel` line has lead time, service start in local time and IST, row seq, cutoff, includes flag and source quote (FR-019..FR-021); `Result.policy_versions` has each supplier used and `PYT` (FR-022).
- [ ] T015 [US2] Add `reason`, `working`, `exact_charge`, `capped`, `fx_date_used` and the PYT slab working in `backend/engine/pricing.py` until T014 passes.
- [ ] T016 [US2] Add flags (FR-023): balance due, fee on items non-refundable anyway, mid-stay, cap applied, neighbouring FX date, request after trip departure, no policy on file; tests in `backend/tests/test_explain.py` first.

---

## Phase 5: User Story 3 — Never guess (P1)

**Goal**: unsafe items are blocked with a reason; totals marked incomplete.
**Independent test**: CR-9001 with the trek's supplier given only a draft → blocked "policy for SUP-xxx is awaiting approval", `incomplete` true.

- [ ] T017 [P] [US3] Write `backend/tests/test_pricing.py::test_blocked_*` (labelled invented cases): draft-only supplier; fixed fee in a currency with no FX rates ("no FX rate for <currency>"); rows where none applies ("policy rows incomplete", never free); the result lists every blocked item and `incomplete` is true (FR-015).
- [ ] T018 [US3] Implement blocking in `backend/engine/pricing.py` until T017 passes; blocked lines have `charge_inr=None`.

---

## Phase 6: User Story 4 — Check policy rows before approval (P2)

**Goal**: `check_policy` says whether a version can be approved and why not.
**Independent test**: all 30 seed policies and PYT pass; SUP-109 with row 2 `unknown` fails "row 2: charge not set"; with 100% but an empty note fails "flags need a reviewer note".

- [ ] T019 [P] [US4] Write `backend/tests/test_checks.py`: every seed policy passes against its text in `data/supplier_policies.md` (PYT against `pyt_cancellation_policy.md`); one failing variant each for: no rows, cutoffs not strictly decreasing, last row not cutoff 0 with includes true, `unknown` charge, percent outside 0–100, fixed fee missing amount/currency/unit, quote not found verbatim, fee currency without FX rates, flag with empty note, `inr` unit on a supplier or non-`inr` on PYT; SUP-403 gains a flag for USD on an INR contract (FR-016..FR-018).
- [ ] T020 [US4] Implement `check_policy` in `backend/engine/checks.py` and export it from `backend/engine/__init__.py` until T019 passes.

---

## Phase 7: User Story 5 — Second request on the same booking (P3)

**Goal**: items already cancelled are not cancelled or refunded again.
**Independent test**: PYT-26150 with CR-9001's trek inactive and CR-9001's final amount as an earlier refund → a "whole trip" request shows the trek `already_cancelled`, excluded from cancelled value and kept, and paid reduced.

- [ ] T021 [P] [US5] Write `backend/tests/test_pricing.py::test_second_request` (labelled invented case) per US5 scenarios 1–2.
- [ ] T022 [US5] Implement `already_cancelled` and `earlier_refunds_inr` handling in `backend/engine/pricing.py` until T021 passes.

---

## Phase 8: Polish

- [ ] T023 [P] Add `backend/tests/test_purity.py`: `engine` imports no `fastapi`, `sqlalchemy`, `psycopg`, `openai`, `requests` or `socket`; pricing the same case twice gives equal results (SC-005); all 26 cases price in under 1 s (SC-007).
- [ ] T024 Run the full suite and the `quickstart.md` scenarios; fix anything failing. Never change golden numbers.

---

## Dependencies

- Setup → Foundational (T003–T007) → stories.
- US1 (T008–T013) is the base for US2, US3 and US5 (same `pricing.py`); US4 (`checks.py`) needs only Foundational and can run beside US1.
- Within a story: tests first, see them fail, then code.

## Parallel examples

- Foundational: T003, T004 and T006 together (different files).
- US1: T008, T009, T010 together, then T011 → T012 → T013.
- US4 (T019–T020) alongside US1.

## Implementation strategy

1. Setup + Foundational.
2. US1 → 26/26 golden cases: the MVP; commit.
3. US2, then US3 → commit each.
4. US4 → commit. US5 → commit.
5. Polish, then open the pull request `001-refund-engine` → `main`.
