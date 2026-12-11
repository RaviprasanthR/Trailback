# HTTP API

Base path `/api`. JSON; money as strings of whole rupees (`"755783"`, `"-690"`), exact values in `working` text. Errors: `{"detail": "<plain message>"}` with 400 (invalid input), 404 (not found), 409 (conflict: not open, already decided, settled, duplicate).

| Method & path | Purpose | Body / result |
|---|---|---|
| `GET /requests` | List (FR-004/005) | `[{request_id, booking_id, customer, destination, requested_at, scope, status, amount, settlement_status, flags:[code]}]` |
| `GET /requests.csv` | Export (FR-006) | `text/csv`, same columns, flags joined by `;` |
| `GET /requests/{id}` | Request screen | `{request, booking:{facts, payments}, status, duplicate_of, calculation: breakdown \| null, decided: bool, refund \| null, reason_category, case_note, context:{has_insurance, non_refundable_inr, mid_trip}, flags, audit:[events]}` — `calculation` is live while open, stored once decided, null for a duplicate |
| `PATCH /requests/{id}/category` | Edit category (FR-011) | `{reason_category}` → updated request; audited |
| `PATCH /requests/{id}/note` | Edit the case note | `{note}` (≤ 2000 chars; blank clears it) → updated request; audited; 409 once decided |
| `POST /requests/{id}/decide` | Decide (FR-013–017) | `{settlement_mode, final_amount_inr, override_reason?}` → refund; 409 if not open |
| `PATCH /refunds/{id}` | Change pending refund (FR-016) | `{settlement_mode?, final_amount_inr?, override_reason?}` → refund; 409 if settled |
| `POST /refunds/{id}/settle` | Mark settled (FR-019) | `{settlement_ref}` → refund; 400 for credit note or blank ref; 409 if settled |
| `GET /refunds?tab=to_pay\|to_collect\|credit_notes\|settled` | Queue (FR-018) | `{count, total, rows:[{request_id, customer, mode, amount, days_since_decided, expires_on?, settlement_ref?}]}` |
| `GET /config` | User name for the header | `{user}` |

Decide validation (400): unknown mode; changed amount or incomplete calculation without a reason; credit note with final ≤ 0.
