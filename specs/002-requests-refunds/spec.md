# Feature Specification: Requests, refunds and credit notes

**Feature Branch**: `002-requests-refunds`
**Created**: 2026-12-11
**Status**: Draft
**Input**: The support team's working tool around the refund engine (feature 001): stored data, the requests list, the request screen with its decision, and the refunds and credit notes that follow. Design doc A5–A7, A9, B6.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - See every open request priced and explained (Priority: P1)

The support agent opens the tool and sees all cancellation requests with their status, a live refund amount and flags. Opening one shows the booking, a timeline of the items against the request moment, each item's status, the policy row applied with its quote, the lead time, any FX rate, the charge, and a money panel with paid, kept, supplier charges, PYT fee, refund, credit note option and any balance due.

**Why this priority**: This replaces the 30–40 minute manual calculation; it is useful even before decisions are recorded.

**Independent Test**: Load the sample data, open the list and each of the 21 requests; every amount matches the spec 001 golden table.

**Acceptance Scenarios**:

1. **Given** the sample data is loaded, **When** the agent opens the list, **Then** 21 requests appear: 20 `open` and CR-9005 `duplicate` (of CR-9004), each open one with its live refund amount and flags.
2. **Given** CR-9002, **When** the agent opens it, **Then** the Emirates line shows "USD 150 × 4 passengers = USD 600 @ 91.4737 (2026-12-01)", the PYT fee shows its slabs, and the refund is ₹7,55,783.
3. **Given** CR-9020 (everything cancelled is non-refundable), **When** opened, **Then** the money panel shows a balance due of ₹690, never ₹0.
4. **Given** CR-9005, **When** opened, **Then** it shows "duplicate of CR-9004" with no money panel and no Decide.
5. **Given** the list, **When** the agent exports it, **Then** a CSV with the list columns downloads.

---

### User Story 2 - Decide a request and record the settlement (Priority: P1)

The agent picks a settlement (credit note, bank transfer, UPI or card reversal), keeps or changes the final amount (a change needs a reason), and saves. The decision stores the calculation as it was, cancels the items it covered, creates the credit note when chosen, and is logged.

**Why this priority**: Without a recorded decision the tool is only a calculator; the credit note is the step most often forgotten today.

**Independent Test**: Decide CR-9010 as bank transfer with an override, and CR-9004 as credit note; check the stored refund, inactive items, credit note row and audit events.

**Acceptance Scenarios**:

1. **Given** open CR-9010 (calculated refund ₹9,099), **When** the agent chooses bank transfer, final ₹54,809 with reason "Patong waived the ₹45,710 hotel charge after call, ref 4471", **Then** the request becomes `decided`, a refund row stores the calculated and final amounts, the reason and the full breakdown, its cancelled items become inactive, and an audit event records it.
2. **Given** open CR-9004, **When** the agent chooses credit note, **Then** the final amount is prefilled with the credit note option ₹1,23,002 (PYT fee waived), a credit note row is created with expiry 12 months from today, and the refund is settled at once.
3. **Given** a changed final amount with no reason, **When** saving, **Then** the save is refused with a message.
4. **Given** credit note with a final amount of ₹0 or less, **When** saving, **Then** it is refused.
5. **Given** a decided request, **When** reopened later (even after policy or FX changes), **Then** it shows the stored breakdown, not a recalculation.
6. **Given** a decided, still pending refund, **When** the agent changes the mode, final amount or reason, **Then** the change is saved on the stored calculation and audited with before and after; once settled, it cannot be changed.

---

### User Story 3 - Work the refunds queue (Priority: P2)

The agent sees refunds in tabs: To pay, To collect, Credit notes, Settled, each with count and total, and marks cash refunds or collections settled with a reference.

**Why this priority**: Closes the loop from decision to money moving; depends on US2.

**Independent Test**: After deciding a few requests, check each tab's rows, counts and totals; mark one settled with a reference and see it move to Settled.

**Acceptance Scenarios**:

1. **Given** a decided bank-transfer refund of ₹54,809 pending, **When** the agent opens Refunds, **Then** it is under To pay with customer, mode, amount and days since decided.
2. **Given** a decided refund with a negative final amount, **Then** it is under To collect.
3. **Given** a To pay row, **When** the agent marks it settled without a reference, **Then** it is refused; with a reference, it moves to Settled and an audit event is written.
4. **Given** a decided credit note, **Then** it appears under Credit notes with amount and expiry, and under Settled.

---

### User Story 4 - Judge genuine cases with context (Priority: P3)

The request screen shows a reason category from keyword rules on the reason text (medical, bereavement, work, family event, change of plans, better deal), editable and audited, plus context: travel insurance on the booking, the non-refundable amount, whether the customer is mid-trip. It also shows a customer explanation generated from the calculation.

**Why this priority**: Supports goodwill judgement and customer replies; the money is already right without it.

**Independent Test**: Open requests whose reasons mention a hospital, a death, work and a cheaper deal; check the category; change one and see the audit event; check the explanation's figures equal the money panel.

**Acceptance Scenarios**:

1. **Given** a reason mentioning "hospital" or "surgery", **Then** the category is medical and the list flags "possible genuine case".
2. **Given** the agent changes the category, **Then** it is saved and audited.
3. **Given** any open request, **Then** the customer explanation's amounts equal the money panel's exactly.

---

### Edge Cases

- A blocked item (supplier policy in draft, or no FX rate): no charge, the reason shown, totals marked "calculation incomplete", and Decide requires a final amount and a reason.
- A second request on a booking with an earlier decided refund: items already cancelled show "already cancelled in CR-xxxx", and paid is reduced by the earlier final amount.
- A request covering the same items as an already decided request is a duplicate and cannot be decided.
- Two saves of the same decision at once: only one refund row per request can exist; the second save fails cleanly.
- Supplier with no policy (SUP-299): charged as non-refundable with the note "no policy on file".
- Final amount ₹0: allowed with a reason (waives a balance due) and settled at once.

## Requirements *(mandatory)*

### Functional Requirements

Data and seed
- **FR-001**: The system MUST store bookings, items, payments, FX rates, cities with timezones, suppliers, policy versions with rows, cancellation requests, refunds, credit notes and audit events as in design doc A7.
- **FR-002**: A seed step MUST load the sample data, the seeded policy rows as active version 1 (and PYT's fee rows), link each item to its supplier's version, compute each item's start and end, and load every cancellation request as `open`; running it again MUST NOT duplicate data.
- **FR-003**: After seeding, duplicate detection MUST mark a request `duplicate` when another open or decided request on the same booking covers the same items, keeping the earliest as the original, and record the link in an audit event.

Requests list
- **FR-004**: The list MUST show request, booking, customer, destination, requested at, scope, status, amount (live calculated refund while open; final amount once decided), settlement status and flags.
- **FR-005**: Flags MUST include: duplicate, balance due, close to a deadline (an item's lead time was within 24 hours of a cutoff that would have charged more), possible genuine case, no policy on file, calculation incomplete.
- **FR-006**: The list MUST export as CSV with the same columns.

Request screen
- **FR-007**: An open request MUST be priced live by the engine each time it is opened; nothing is stored until a decision.
- **FR-008**: A decided request MUST show its stored breakdown and never be recalculated.
- **FR-009**: The screen MUST show booking facts, payments, request and reason; a timeline of items against the request moment; the item table (status, start in local time and IST, lead time, row and quote, FX rate and date, charge, plain-English line); the money panel (paid with earlier refunds as a separate line, kept, supplier charges, PYT fee with slabs, refund, credit note option, balance due); flags; and the audit trail.
- **FR-010**: A duplicate MUST show "duplicate of CR-xxxx" with no money panel and no Decide.
- **FR-011**: The reason category MUST be set by keyword rules when first shown, be editable, and each change MUST be audited.
- **FR-012**: The customer explanation MUST be built from templates out of the calculation, without an LLM, so its numbers always match.

Deciding
- **FR-013**: Decide MUST take a settlement mode (`credit_note`, `bank_transfer`, `upi`, `card_reversal`) and a final amount prefilled with the calculated refund (or the credit note option for `credit_note`); a final amount different from the calculated one MUST have a reason.
- **FR-014**: `credit_note` MUST need a final amount above zero. A calculation marked incomplete MUST need a reason whatever the amount.
- **FR-015**: Saving MUST, in one transaction: write the refund row with the calculated figures, final amount, reason and full breakdown (lines, flags, policy versions); set the request to `decided`; set each item it cancelled inactive; write an audit event; for `credit_note`, create the credit note (number, customer, amount, expiry 12 months from the decision date) and mark the refund settled; for a final amount of ₹0, mark it settled.
- **FR-016**: While pending, mode, final amount and reason MAY be changed on the stored calculation, audited with before and after; settled refunds MUST be locked.
- **FR-017**: A request MUST have at most one refund; a duplicate or decided request MUST NOT be decided again.

Refunds
- **FR-018**: The Refunds screen MUST show tabs To pay (not credit note, final > 0, pending), To collect (final < 0, pending), Credit notes, Settled, each with count and total; To pay shows days since decided.
- **FR-019**: Mark settled MUST apply to cash modes only, need a reference, record who and when, and write an audit event.

General
- **FR-020**: The actor on every audit event, decision and settlement MUST be the single user's name from configuration; there are no logins or roles.
- **FR-021**: Money MUST be shown as whole rupees with Indian grouping; the exact pre-rounding values appear only in the working.
- **FR-022**: Errors (invalid input, conflict, not found) MUST be shown to the user as plain messages; nothing is half-saved.

### Key Entities

- **Cancellation request**: a customer's ask to cancel all or some items of a booking at a moment; has a reason, a reason category and a status (open / decided / duplicate).
- **Refund**: the single decision on a request: calculated figures, settlement mode, final amount, override reason, the stored breakdown, and its settlement (pending / settled with a reference).
- **Credit note**: issued when the settlement is a credit note; number, customer, amount, expiry.
- **Audit event**: who changed what, when, before and after, and why.
- Booking, item, payment, FX rate, supplier, policy version and rows: reference data from the sample data and the seed (feature 001 types).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: All 21 requests are listed after seeding; the 20 non-duplicate requests show amounts that match the spec 001 golden table exactly.
- **SC-002**: An agent can open a request, see why every rupee is charged and decide it in under 3 minutes (against 30–40 today).
- **SC-003**: 100% of decisions, overrides, category changes and settlements appear in the audit trail with actor, time and before/after.
- **SC-004**: A decided request shows the same figures before and after a policy or FX change.
- **SC-005**: No request can be refunded twice: duplicates and decided requests cannot be decided, and an item cancelled by a decided refund is never charged or refunded again.
- **SC-006**: Every credit-note decision creates exactly one credit note with a 12-month expiry.

## Assumptions

- One user; their name comes from configuration. No logins, roles or approval chains.
- Supplier policy upload, LLM extraction, review and approval are feature 003; here policies come only from the seed.
- Payouts, customer emails and booking edits are out of scope; "settled" is the agent's record that money moved, with a reference.
- Request times in the sample data are IST.
- Credit note numbers are generated by the system (e.g. CN- plus a sequence).
- "Close to a deadline" uses a 24-hour window; it is a hint for a careful check, not a rule.
- Reason keyword rules are a short fixed list in code, easy to extend.
