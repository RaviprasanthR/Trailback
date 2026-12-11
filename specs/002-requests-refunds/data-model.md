# Data model: Requests, refunds and credit notes

Tables as in design doc A7 (the reference). Types and constraints below are what the models enforce.

## Reference data (seeded from `data/`)

| Table | Key columns and constraints |
|---|---|
| `cities` | `name` PK, `timezone` text not null (IANA) |
| `bookings` | `booking_id` PK; customer, destination, `travellers` int > 0, booking/departure/return dates, `total_value_inr` numeric(12,2) |
| `components` | `component_id` PK; `booking_id` FK; `supplier_id` FK; `city` FK → cities; `is_active` bool not null default true; type, description, `service_date`, `service_time_local` time null, `nights` int null, `supplier_cost` numeric, `supplier_currency`, `sell_price_inr` numeric(12,2); `policy_id` FK → supplier_policies null; `starts_at`, `ends_at` timestamptz not null |
| `payments` | `id` PK; `booking_id` FK; `payment_date`, `amount_inr` numeric(12,2), `mode` |
| `fx_rates` | PK (`date`, `currency`); `inr_per_unit` numeric(14,6) |

## Policies (seeded from `backend/seed/policies.json`; managed in feature 003)

| Table | Key columns and constraints |
|---|---|
| `suppliers` | `supplier_id` PK; name, `service_type`, `contract_currency`. Includes `PYT`. |
| `supplier_policies` | `id` PK; `supplier_id` FK; `version_no` (unique with supplier_id); `status` in draft/active/inactive/rejected; at most one active per supplier (partial unique index); `cutoff_unit` in seconds/calendar_days/inr; `source_filename`, `reviewer_note`, `created_by`, `approved_by`, `approved_at`, `created_at` |
| `policy_rules` | `id` PK; `policy_id` FK; `seq` (unique with policy_id); `cutoff` bigint ≥ 0; `includes_cutoff` bool; `charge_type` in percent/fixed/unknown; `charge_percent` numeric(5,2) null; `fee_amount` numeric(12,2) null; `fee_currency` null; `fee_unit` in per_item/per_passenger null; `source_quote` text; `flag` text null |

## Requests, refunds, audit

| Table | Key columns and constraints |
|---|---|
| `cancellation_requests` | `request_id` PK; `booking_id` FK; `requested_at` timestamptz; `scope` text ("ALL" or comma-separated ids); `reason` text; `reason_category` null; `case_note` text null (agent's note, audited); `status` in open/decided/duplicate, default open |
| `refunds` | `request_id` PK FK (one per request); `booking_id` FK; `paid_inr`, `supplier_charges_inr`, `pyt_fee_inr`, `calculated_refund_inr`, `calculated_credit_note_inr` numeric(12,2); `settlement_mode` in credit_note/bank_transfer/upi/card_reversal; `final_amount_inr` numeric(12,2) (negative = customer owes); `override_reason` null; `breakdown` JSONB not null; `settlement_status` in pending/settled; `settlement_ref`, `settled_by`, `settled_at` null; `created_at` |
| `credit_notes` | `id` PK (`CN-<request_id>`); `request_id` unique FK; `booking_id` FK; `customer`; `amount_inr` numeric(12,2) > 0; `expires_on` date; `created_at` |
| `audit_events` | `id` PK; `entity` (request/refund/credit_note/policy); `entity_id`; `action`; `before`, `after` JSONB null; `reason` null; `actor` not null; `at` timestamptz default now |

## Rules (enforced in the service, tested)

- Decide only an `open` request. `final_amount_inr ≠ calculated amount` or calculation incomplete → `override_reason` required (non-blank). `credit_note` → final > 0; the calculated amount for credit note is `calculated_credit_note_inr`, otherwise `calculated_refund_inr`.
- Decide writes, in one transaction: refund, request → decided, `is_active = false` on its `cancel` lines' items, credit note when `credit_note`, settled at once when `credit_note` or final = 0, audit events.
- Update (mode, final, reason) only while `pending`; audited with before and after; the calculation fields and breakdown never change.
- Settle: cash modes only, `pending` only, non-blank reference; sets `settled_by` = config user, `settled_at` = now.

## State transitions

```
request:  open ──decide──▶ decided          open ──duplicate scan──▶ duplicate
refund:   pending ──settle (ref)──▶ settled   (credit_note or final 0: settled on decide)
```

## Breakdown JSON (stored on decide, returned live while open)

`{ request_id, requested_at, lines: [ItemLine fields + starts_at, ends_at, timezone, type, rules: [{seq, cutoff, includes_cutoff, label}]], totals: {Totals fields}, flags: [{code, message, component_id}], incomplete, policy_versions }` — money as strings.
