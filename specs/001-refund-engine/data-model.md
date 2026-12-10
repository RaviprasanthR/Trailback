# Data Model: Refund Engine

Plain frozen dataclasses in `engine/types.py`. Money and rates are `Decimal`; times are timezone-aware `datetime`.

## Inputs

**Rule** (one policy row)
| Field | Type | Notes |
|---|---|---|
| seq | int | read order |
| cutoff | int | seconds, calendar days, or rupees (PYT) |
| includes_cutoff | bool | lead = cutoff applies to this row |
| charge_type | `percent` \| `fixed` \| `unknown` | `unknown` only in drafts |
| charge_percent | Decimal \| None | 0–100 |
| fee_amount, fee_currency, fee_unit | Decimal, str, `per_item` \| `per_passenger` \| None | fixed fees |
| source_quote | str | |
| flag | str \| None | |

**Policy** (one version): `id`, `supplier_id`, `version_no`, `status` (`draft` / `active` / `inactive` / `rejected`), `cutoff_unit` (`seconds` / `calendar_days` / `inr`), `reviewer_note`, `rules: tuple[Rule, ...]`.

**Item**: `component_id`, `type`, `description`, `supplier_id`, `city`, `timezone`, `sell_price_inr` (Decimal), `starts_at`, `ends_at`, `is_active`, `policy: Policy | None`, `supplier_has_draft: bool`.

**Booking**: `booking_id`, `travellers`, `departure_date`, `items`, `payments_total_inr`, `earlier_refunds_inr` (sum of final amounts of earlier decided refunds).

**Request**: `request_id`, `requested_at` (aware, IST), `scope` (`"ALL"` or a frozenset of component ids).

**FxRates**: mapping `(date, currency) → Decimal`.

**PYT policy**: a `Policy` with `cutoff_unit = inr`.

## Outputs

**ItemLine**
| Field | Notes |
|---|---|
| component_id, status | `already_cancelled` / `keep` / `past` / `used` / `instay` / `cancel` |
| reason | plain-words status reason |
| lead_seconds, lead_days | `cancel` only |
| policy_id, version_no, rule_seq | row applied |
| charge_inr | rounded Decimal; None when blocked |
| working | e.g. "50% of ₹30,370 = ₹15,185" or "EUR 120 × 2 @ 103.0677 (2026-12-03) = ₹24,736.25 → ₹24,736" |
| exact_charge | before rounding |
| capped, fx_date_used | |
| blocked_reason | None, or the reason |
| note | e.g. "no policy on file: charged as non-refundable" |

**Totals**: `paid`, `kept`, `cancelled_value`, `supplier_charges`, `pyt_fee` (+ slab working), `credit_note_option`, `refund`, `balance_due` (positive amount owed, or 0).

**Result**: `request_id`, `lines`, `totals`, `flags` (list of `{code, message}`), `incomplete: bool`, `policy_versions` (`{supplier_id: version_no}` incl. `PYT`).

**CheckResult**: `ok: bool`, `failures: list[{seq | None, message}]`, `added_flags: list[{seq, flag}]`.

## Rules (from the spec)

- Status order: `is_active` false → `already_cancelled`; out of scope → `keep` / `past`; request ≥ `starts_at` → `used`, or `instay` for a hotel with request < `ends_at`; else `cancel` (FR-005).
- No policy: supplier has a draft → blocked; otherwise 100% with note (FR-009).
- Checks: FR-016 to FR-018.
