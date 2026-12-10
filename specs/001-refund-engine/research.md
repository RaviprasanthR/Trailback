# Research: Refund Engine

No open questions remained in the spec; these are the technical decisions behind the plan.

## 1. Timezones

- **Decision**: `zoneinfo` with IANA names per city (e.g. `Asia/Bangkok`, `Europe/Paris`); add `tzdata` as a dependency.
- **Rationale**: handles summer time (the Paris 29 Mar 2027 case) without code; standard library. Windows has no system tz database, hence `tzdata`.
- **Alternatives**: fixed UTC offsets as in the prototype (wrong across DST changes); `pytz` (extra dependency, awkward API).

## 2. Money

- **Decision**: `Decimal` everywhere; round once per item charge and once for the PYT fee with `ROUND_HALF_EVEN` to whole rupees; totals are sums of rounded lines.
- **Rationale**: reproduces worked examples 4 and 5 (₹693.50 → ₹694, ₹1,992.50 → ₹1,992); floats would drift.
- **Alternatives**: integer paise (needs the same rounding rule anyway, less readable).

## 3. Service start and end

- **Decision**: `service_window(...)` returns `starts_at` = service date + local time (blank → 00:00) in the city's zone, IST for visa and insurance; hotels end at the checkout date (service date + nights) 00:00 local, other items end at `starts_at`.
- **Rationale**: matches the prototype's `instay` rule (checkout date after the request's local date ⇔ request before checkout 00:00). Computed once on save in feature 002; the engine receives the values.
- **Alternatives**: computing at pricing time from raw fields (repeats work, and the DB couldn't index it).

## 4. Row lookup

- **Decision**: loop over rows in `seq` order; return the first where `lead > cutoff or (lead == cutoff and includes_cutoff)`.
- **Rationale**: 1–3 rows per policy; a loop is clearer than bisect and costs microseconds. Checked equal to the stored-deadline approach on 840,763 request times (0 differences, 10 Dec).
- **Alternatives**: precomputed deadlines per item (rejected in design: grows with bookings, needs a table).

## 5. PYT fee slabs

- **Decision**: rows sorted by cutoff descending; for each row, `max(0, min(value, previous_cutoff) − cutoff) × percent`, with no upper bound for the first row.
- **Rationale**: the same rows table as suppliers, read as slabs. CR-9004: ₹8,345.50 → ₹8,346.

## 6. Policy fixture

- **Decision**: `backend/seed/policies.json`: one entry per supplier (and `PYT`): `version_no`, `cutoff_unit`, `reviewer_note` and rows with their source quotes. Built once from the row conversion verified on 10 Dec (all 26 cases, 0 mismatches) and checked in. The policy text in `data/supplier_policies.md` is the quote source for the checks.
- **Rationale**: one source for tests now and for seeding Postgres in feature 002; no API key needed.

## 7. Golden data

- **Decision**: inputs (request time, scope) for WE-1..WE-5 and CR-9001..CR-9021 come from the sample data and `analysis/cases.json`; expected totals are the spec's golden table, copied into `tests/test_golden.py` as a parametrised table.
- **Rationale**: the spec is the contract; the prototype is the evidence.

## 8. Engine and caller

- **Decision**: the caller resolves which policy version applies to each item (by `policy_id`, or none) and passes whether the supplier has a draft. The engine never looks policies up.
- **Rationale**: keeps the engine free of storage logic; the rules (draft blocks, no policy → 100%) stay testable in the engine.
