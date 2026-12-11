# Feature Specification: Refund Engine

**Feature Branch**: `001-refund-engine`

**Created**: 2026-12-10 · **Updated**: 2026-12-11 (policy rows)

**Status**: Draft

**Input**: User description: "001 refund engine: a standalone, deterministic calculation component that, given a cancellation request, its booking, items, payments, FX rates, the policy rows each item was booked under and PYT's fee rows, works out per item the status, the lead time, the policy row that applies and the supplier charge, then the booking totals (paid minus earlier decided refunds, kept, supplier charges, PYT fee, credit note option, refund; negative = balance due), with blocked items reported with reasons instead of guessed. Includes the approval checks for policy rows. Built test-first with test cases from the sample data. No user interface, storage or AI in this feature."

**Implements**: design doc `docs/specs/2026-12-10-refund-tool-design.md` sections A4 (approach), A5 (calculation conventions), B5 (rows and approval checks) and Part C (PYT fee rows).

## User Scenarios & Testing *(mandatory)*

The "user" of this feature is the support agent, through the screens built in feature 002, and the policy reviewer, through feature 003. This feature delivers the answers those screens show.

### User Story 1 - Price a cancellation request (Priority: P1)

A support agent opens a cancellation request. The engine returns, for every item in the booking, whether it is being cancelled, kept or already used. For each cancelled item it returns how long before the service the customer asked, which policy row applied (with the policy sentence), and the supplier charge in rupees. It then returns the booking totals: paid, kept, supplier charges, the credit note option, the PYT fee and the refund.

**Why this priority**: this replaces the 30–40 minute manual calculation that is "wrong both ways". Without it, nothing else in the tool has a number to show.

**Independent Test**: run the engine on the 5 worked examples and the 21 requests from the sample data, and compare every total with the golden results below.

**Acceptance Scenarios**:

1. **Given** worked example 1 (PYT-26102, whole trip, requested 3 Dec 11:00 IST), **When** priced, **Then** supplier charges are ₹65,310, the PYT fee is ₹4,530 and the refund is ₹20,760.
2. **Given** worked example 3 (PYT-26114), **When** priced, **Then** the Patong hotel gets the 50% row (₹15,185), the Krabi hotel gets the "5 to 9 days" 50% row (₹8,910), and the credit note option is ₹39,395.
3. **Given** worked example 4 (PYT-26115, Universal Studios only), **When** priced, **Then** the supplier charge is ₹13,870, the PYT fee is ₹694 (5% of ₹13,870 = ₹693.50, rounded half to even) and the refund is −₹694, reported as a balance due.
4. **Given** CR-9020 (Phi Phi tour, requested 18 Dec 10:30 IST, tour 19 Dec 11:00 Phuket time), **When** priced, **Then** the lead time is 23 hours (not 24.5), the "within 24 hours" row applies and the charge is ₹13,790.
5. **Given** CR-9010 (whole trip, customer already in Thailand), **When** priced, **Then** the outbound flight, Bangkok transfer, Bangkok hotel, food walk and insurance are "used" with no row checked, their value (₹87,700) counts as kept, and only the remaining items are priced.
6. **Given** CR-9014 (includes Krabi Kayak, SUP-299, no policy on file), **When** priced, **Then** the kayak is charged as non-refundable (100%) with the note "no policy on file", and the totals match the golden table.
7. **Given** each of the 26 cases in the golden table, **When** priced, **Then** every total matches the table exactly.

---

### User Story 2 - Explain every number (Priority: P1)

For every line, the agent can see why: the item's status reason, the lead time with both local and IST times, the row applied with its source quote, the rate and date used for any currency conversion, the exact value before rounding, and whether a cap applied.

**Why this priority**: an unexplained number is the problem the tool exists to fix; agents must be able to defend each figure to a customer.

**Independent Test**: for CR-9002 (USD fee on an INR contract), check the breakdown shows "USD 150 × 4 passengers = USD 600 @ 91.4737 (2026-12-01) = ₹54,884"; for worked example 4, check the fee line shows ₹693.50 → ₹694.

**Acceptance Scenarios**:

1. **Given** a fixed-fee item, **When** priced, **Then** the result shows the amount, the quantity basis, the currency, the rate, the rate date (and whether a neighbouring date was used) and the rupee result.
2. **Given** a charge capped at the item price, **When** priced, **Then** the result says it was capped and shows the uncapped figure.
3. **Given** any priced request, **When** the result is produced, **Then** it records the policy version used for each item and for the PYT fee.

---

### User Story 3 - Never guess (Priority: P1)

When the engine cannot price an item safely, it blocks that item and says why, instead of inventing a charge. The totals are marked incomplete.

**Why this priority**: a silent guess is worse than no answer; this is the reliability promise of the tool.

**Independent Test** (labelled invented case): price CR-9001 with the trek's supplier having only a draft policy and no `policy_id` on the item; the trek is blocked with reason "policy for SUP-xxx is awaiting approval", and the result is marked incomplete.

**Acceptance Scenarios**:

1. **Given** an item with no policy version whose supplier has only a draft, **When** priced, **Then** the item is blocked: "policy for SUP-xxx is awaiting approval".
2. **Given** a fixed fee in a currency with no FX rates at all, **When** priced, **Then** the item is blocked: "no FX rate for <currency>".
3. **Given** policy rows where no row applies (only possible if rows skipped the approval checks), **When** priced, **Then** the item is blocked: "policy rows incomplete"; never treated as free.
4. **Given** any blocked item, **When** totals are produced, **Then** the result is flagged "calculation incomplete" and lists every blocked item with its reason.

---

### User Story 4 - Check policy rows before approval (Priority: P2)

A policy reviewer (feature 003) checks a version's rows before approving it. The checks say whether it can be approved and, if not, exactly what is wrong.

**Why this priority**: the engine is only as good as the rows it is given; the checks are what make "every lead time matches a row" true for approved versions.

**Independent Test**: check all 30 data-pack policies as rows (all pass); check the SUP-109 draft with row 2 `unknown` (fails: "row 2: charge not set"); check SUP-109 with row 2 at 100% but no reviewer note (fails: "flags need a reviewer note").

**Acceptance Scenarios**:

1. **Given** rows whose cutoffs are not strictly decreasing, **When** checked, **Then** it fails and names the rows.
2. **Given** rows whose last cutoff is not 0 with `includes_cutoff` true, **When** checked, **Then** it fails: "last row must cover up to the start".
3. **Given** a row with `charge_type = unknown`, **When** checked, **Then** it fails until it is a percent or fixed charge.
4. **Given** a row whose source quote is not found word for word in the policy text, **When** checked, **Then** it fails and names the row.
5. **Given** a fixed fee in a currency with no FX rates, **When** checked, **Then** it fails.
6. **Given** a fixed fee whose currency differs from the supplier's contract currency (SUP-403), **When** checked, **Then** a flag is added to that row.
7. **Given** any row with a flag and an empty reviewer note, **When** checked, **Then** it fails.

---

### User Story 5 - Second request on the same booking (Priority: P3)

If part of a booking was already cancelled by an earlier decided request, a later request on the same booking does not cancel or refund those items again, and money already refunded is taken off what was paid.

**Why this priority**: not in the sample data today, but without it a second request would refund twice.

**Independent Test** (labelled invented case): mark CR-9001's trek inactive and record CR-9001's final amount as an earlier refund, then price a "whole trip" request on PYT-26150; the trek is "already cancelled", excluded from cancelled value and kept, and paid is reduced by CR-9001's final amount.

**Acceptance Scenarios**:

1. **Given** an inactive item, **When** a new request is priced, **Then** its status is "already cancelled" and it is in neither the cancelled value nor kept.
2. **Given** earlier decided refunds on the booking, **When** a new request is priced, **Then** paid = payments − those refunds' final amounts.

---

### Edge Cases

- **Exactly at a cutoff:** "at least 24 hours" (SUP-201, `includes_cutoff` true) applies at exactly 24 h; "more than 24 hours" (SUP-404, false) does not, so exactly 24 h pays the fee.
- **"More than 7 days" vs "between 7 and 3 days" (SUP-102):** exactly 168 h gets the 50% row.
- **Whole-day bands (SUP-103, SUP-108):** 9.5 days gets the "5 to 9 days" row.
- **Calendar-day policy (SUP-303):** 23:59 local the day before is free; 00:01 local on the transfer day is charged in full.
- **Fixed check-in time (SUP-104):** the item's start is 15:00 Singapore time, so 72 hours count back from it.
- **Summer time (labelled invented case):** 48 h before 29 Mar 2027 10:00 Paris is 27 Mar 09:00 CET (08:00 UTC).
- **Request at or after the service start:** the item is "used", no row is checked, and there is no refund for it. This covers "no-show" clauses.
- **Hotel already checked into, checkout ahead:** "in stay": treated as used, and flagged.
- **Missing FX date:** the higher of the nearest earlier and later rates is used, and the result says so.
- **Fixed fee above the item price:** capped at the item price, and flagged.
- **Charge ending in exactly .50:** rounded half to even (₹693.50 → ₹694; ₹1,992.50 → ₹1,992).
- **Customer paid only an advance (CR-9007, CR-9011, CR-9018):** the refund can be well below zero; it is shown as a balance due, never clamped.
- **PYT fee on items that were non-refundable anyway (CR-9012, CR-9020, worked example 4):** a small balance due results. This is reported, not hidden.
- **Duplicate requests (CR-9004/9005):** the engine prices whatever it is given; detecting duplicates belongs to feature 002.

## Requirements *(mandatory)*

### Functional Requirements

**Inputs and outputs**

- **FR-001**: The engine MUST take as input: the request (time, scope: whole trip or listed items), the booking (travellers, items with `is_active`, `starts_at`, `ends_at` and their policy version's rows, payments), whether each item's supplier has a draft policy, FX rates, PYT's fee rows, and the final amounts of earlier decided refunds on the booking.
- **FR-002**: The engine MUST NOT read or write storage, call any network service, or depend on the user interface. Identical inputs MUST give identical outputs.
- **FR-003**: The output MUST contain one line per booking item and the booking totals, and every figure MUST carry its explanation (FR-019 to FR-022).
- **FR-004**: The engine MUST provide the function that works out an item's `starts_at` and `ends_at` from service date, local time (blank = 00:00) and the city's IANA timezone; visa and insurance use IST; hotels end at service date + nights.

**Item status (before any row)**

- **FR-005**: Each item MUST get exactly one status: `already_cancelled` (`is_active` false), `keep` (not in scope, still ahead), `past` (not in scope, already happened), `used` (in scope, request at or after `starts_at`), `instay` (hotel checked into before the request, checkout still ahead), or `cancel` (in scope, still ahead).
- **FR-006**: Only `cancel` items are priced by policy rows. `keep`, `past`, `used` and `instay` items count as kept. `already_cancelled` items count as neither cancelled nor kept.

**Lead time and row**

- **FR-007**: Lead time MUST be `starts_at` − request time in seconds. For a policy with `cutoff_unit = calendar_days`, it MUST be the service's local date − the request's local date (same timezone), in whole days.
- **FR-008**: Rows MUST be read in `seq` order; the first row where lead > cutoff, or lead = cutoff and `includes_cutoff` is true, applies.
- **FR-009**: An item with no policy version MUST be charged 100% with the note "no policy on file" if its supplier has no policy at all, and blocked (FR-015) if its supplier has only a draft.

**Charges**

- **FR-010**: A `percent` charge MUST be that percent of the item's rupee sell price.
- **FR-011**: A `fixed` charge MUST be amount × quantity × rate, where quantity is 1 for `per_item` or the booking's travellers for `per_passenger`. The rate is the fee currency's rupee rate on the request date (IST); if that date is missing, the higher of the nearest earlier and later rates; INR needs no rate.
- **FR-012**: A charge MUST NOT exceed the item's sell price; a capped charge is flagged.
- **FR-013**: All arithmetic MUST be exact decimal. Each item charge and the PYT fee MUST be rounded once to whole rupees, half to even. Totals MUST be sums of the rounded lines.

**Totals**

- **FR-014**: Totals MUST be:
  - cancelled value = sum of `cancel` item prices
  - kept = sum of `keep`, `past`, `used`, `instay` item prices
  - supplier charges = sum of `cancel` item charges
  - paid = sum of payments − final amounts of earlier decided refunds on the booking
  - credit note option = paid − kept − supplier charges
  - PYT fee = PYT's fee rows applied as slabs on the cancelled value: each row's percent applies to the part of the value above its cutoff and below the previous row's cutoff (seeded: 1% above ₹2,00,000, 3% from ₹1,00,000, 5% up to ₹1,00,000)
  - refund = credit note option − PYT fee
  - A negative refund or credit note option MUST be reported as a balance due, never changed to zero.

**Blocking**

- **FR-015**: An item MUST be blocked, with no charge and a stated reason, when: its supplier's only policy is a draft; its fixed fee's currency has no FX rates; or no row applies. When any item is blocked, the result MUST be flagged "calculation incomplete" and the supplier charges, credit note option and refund MUST NOT be presented as final.

**Approval checks**

- **FR-016**: The checks MUST fail, naming the row, when: there are no rows; cutoffs are not strictly decreasing by `seq`; the last row is not cutoff 0 with `includes_cutoff` true; a row has `charge_type = unknown`; a percent is outside 0–100; a fixed fee lacks a positive amount, currency or unit; a source quote is not found word for word in the policy text; a fee currency has no FX rates; any row has a flag and the reviewer note is empty; `cutoff_unit` is `inr` for a supplier, or not `inr` for PYT.
- **FR-017**: The checks MUST add a flag to a row whose fee currency differs from the supplier's contract currency.
- **FR-018**: PYT's fee rows MUST pass the same checks, with percent charges only.

**Explanations**

- **FR-019**: Each item line MUST state its status and the reason in plain words.
- **FR-020**: Each `cancel` line MUST state the lead time, the service start in local time and IST, the row applied (seq, cutoff, whether it includes the cutoff) and its source quote.
- **FR-021**: Each charge MUST show the working: the percent and base, or amount × quantity × rate (rate date, and whether a neighbouring date was used), the exact value before rounding, the rounded value, and any cap.
- **FR-022**: The result MUST record the policy version used per item and for the PYT fee, so a stored decision stays explainable after policies change.

**Flags**

- **FR-023**: The result MUST raise flags for: balance due; PYT fee charged on items that were non-refundable anyway; a guest mid-stay; a cap applied; a neighbouring FX date used; a request made after the trip's departure date; an item with no policy on file.

### Key Entities

- **Cancellation request**: id, booking, time asked, scope (whole trip or a list of items), reason.
- **Booking**: id, travellers, items, payments; final amounts of earlier decided refunds, if any.
- **Item**: id, type (flight, hotel, transfer, activity, visa, insurance), supplier, city, service date and local time, nights (hotels), rupee sell price, `is_active`, `starts_at`, `ends_at`, policy version.
- **City**: name and IANA timezone.
- **FX rate**: date, currency, rupees per unit.
- **Policy version**: supplier, version number, status, `cutoff_unit` (seconds, calendar days or rupees), reviewer note, and its rows.
- **Policy row**: seq, cutoff, includes cutoff, charge type (percent, fixed, unknown), percent, fee amount, currency and unit, source quote, flag.
- **Engine result**: item lines (status, lead time, row, charge, explanation, block reason), totals, flags, "incomplete" marker, policy versions used.
- **Check result**: can approve yes/no; each failure with the row and a plain message; flags added.

### Golden results (from the sample data)

Every case must match exactly. WE-1 to WE-5 are the worked examples in `data/worked_examples.md`. CR-9005 is a duplicate of CR-9004; the engine prices it the same, and duplicate detection is in feature 002.

| Case | Booking | Paid | Kept | Cancelled value | Supplier charges | PYT fee | Credit note option | Refund |
|---|---|---|---|---|---|---|---|---|
| WE-1 | PYT-26102 | 90,600 | 0 | 90,600 | 65,310 | 4,530 | 25,290 | 20,760 |
| WE-2 | PYT-26108 | 161,580 | 115,760 | 45,820 | 0 | 2,291 | 45,820 | 43,529 |
| WE-3 | PYT-26114 | 94,810 | 0 | 94,810 | 55,415 | 4,740 | 39,395 | 34,655 |
| WE-4 | PYT-26115 | 198,290 | 184,420 | 13,870 | 13,870 | 694 | 0 | -694 |
| WE-5 | PYT-26121 | 100,640 | 60,790 | 39,850 | 0 | 1,992 | 39,850 | 37,858 |
| CR-9001 | PYT-26150 | 150,210 | 136,530 | 13,680 | 0 | 684 | 13,680 | 12,996 |
| CR-9002 | PYT-26106 | 912,840 | 0 | 912,840 | 141,929 | 15,128 | 770,911 | 755,783 |
| CR-9003 | PYT-26111 | 452,430 | 0 | 452,430 | 93,640 | 10,524 | 358,790 | 348,266 |
| CR-9004 | PYT-26122 | 234,550 | 0 | 234,550 | 111,548 | 8,346 | 123,002 | 114,656 |
| CR-9005 | PYT-26122 | 234,550 | 0 | 234,550 | 111,548 | 8,346 | 123,002 | 114,656 |
| CR-9006 | PYT-26112 | 216,120 | 0 | 216,120 | 44,183 | 8,161 | 171,937 | 163,776 |
| CR-9007 | PYT-26129 | 94,990 | 0 | 379,960 | 172,624 | 9,800 | -77,634 | -87,434 |
| CR-9008 | PYT-26131 | 75,940 | 0 | 189,860 | 40,560 | 7,696 | 35,380 | 27,684 |
| CR-9009 | PYT-26109 | 170,460 | 0 | 170,460 | 115,610 | 7,114 | 54,850 | 47,736 |
| CR-9010 | PYT-26107 | 190,260 | 87,700 | 102,560 | 88,384 | 5,077 | 14,176 | 9,099 |
| CR-9011 | PYT-26125 | 104,330 | 0 | 347,780 | 225,995 | 9,478 | -121,665 | -131,143 |
| CR-9012 | PYT-26148 | 449,230 | 432,900 | 16,330 | 16,330 | 816 | 0 | -816 |
| CR-9013 | PYT-26118 | 473,030 | 0 | 473,030 | 117,928 | 10,730 | 355,102 | 344,372 |
| CR-9014 | PYT-26133 | 196,120 | 0 | 196,120 | 74,090 | 7,884 | 122,030 | 114,146 |
| CR-9015 | PYT-26124 | 278,480 | 0 | 278,480 | 76,150 | 8,785 | 202,330 | 193,545 |
| CR-9016 | PYT-26128 | 174,130 | 0 | 174,130 | 136,419 | 7,224 | 37,711 | 30,487 |
| CR-9017 | PYT-26141 | 377,120 | 330,110 | 47,010 | 0 | 2,350 | 47,010 | 44,660 |
| CR-9018 | PYT-26135 | 137,750 | 0 | 459,160 | 162,115 | 10,592 | -24,365 | -34,957 |
| CR-9019 | PYT-26142 | 507,550 | 0 | 507,550 | 226,672 | 11,076 | 280,878 | 269,802 |
| CR-9020 | PYT-26117 | 181,310 | 167,520 | 13,790 | 13,790 | 690 | 0 | -690 |
| CR-9021 | PYT-26149 | 547,270 | 0 | 547,270 | 105,439 | 11,473 | 441,831 | 430,358 |

Source: the prototype (`analysis/build_cases.py`), which reproduces worked examples 1–5 exactly; the 30 policies written as rows reproduce every item charge in all 26 cases (checked 10 Dec, 0 mismatches).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: All 26 golden cases (5 worked examples, 21 requests) match to the rupee on every total.
- **SC-002**: Every cutoff in the 30 supplier policies has passing tests exactly at, 1 minute before and 1 minute after the cutoff.
- **SC-003**: 100% of priced lines carry an explanation: a status reason, or a row, quote and working.
- **SC-004**: In blocked-path tests, 0 items receive a charge when they should be blocked, and every blocked item states its reason.
- **SC-005**: The same request priced twice gives identical results.
- **SC-006**: All 30 data-pack policies as rows (with their rulings' reviewer notes) and PYT's fee rows pass the approval checks, and each seeded invalid variant (cutoffs out of order, last row not 0, unknown charge, quote not found, missing FX rate, flag without note) fails with a message naming the row.
- **SC-007**: Pricing all 26 cases takes under 1 second in total, so an agent sees the answer instantly.

## Assumptions

- Percentages apply to the item's rupee sell price (payments are per booking, not per item).
- "N days" in a policy means N × 24 elapsed hours from the service start; "N to M days" bands are whole days. Wording maps to rows by the table in design doc A5.5.
- Per-passenger fees use the booking's traveller count for every item (the data has no per-item passenger count).
- Visa and insurance services are timed in IST; a blank service time is 00:00 local.
- Rulings are policy rows plus a reviewer note: SUP-109 100% within 7 days; SUP-105 "travel date" = check-in; SUP-501, SUP-601 and SUP-203 always non-refundable; SUP-403 USD fee converted as written. SUP-299 has no policy and is charged as non-refundable.
- The seeded PYT fee rows are the sample data's fee table, applied as slabs; credit notes waive the fee.
- Requests with no earlier decided refunds on the booking are the norm; the second-request and draft-policy cases use labelled invented scenarios.
- Storing results, detecting duplicates, overrides and settlement belong to feature 002; policy upload, AI extraction and the review screen belong to feature 003.
- TDD per the constitution: each requirement gets a failing test from data-pack cases before the code that satisfies it.
