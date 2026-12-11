# Feature Specification: Supplier and PYT policies

**Feature Branch**: `003-supplier-policies`
**Created**: 2026-12-11
**Status**: Draft
**Input**: The support team manages supplier cancellation policies and PYT's own fee bands as versioned, ordered rows: upload or paste a policy, let the LLM draft the rows, review them beside the text with the approval checks, approve or reject. Design doc Part B, Part C, A8.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Review, edit and approve a policy version (Priority: P1)

The reviewer opens a draft policy version: the policy text on one side, its rows on the other (cutoff in hours or days, whether the cutoff itself is included, charge, the quote from the text, any flag), the approval checks at the top and the policy read back as plain sentences. They fix rows, add a reviewer note where a flag needs a ruling, and approve. The version becomes active; the previous active version becomes inactive; the supplier's items that had no policy now use it. Or they reject it with a reason.

**Why this priority**: Approval is the safety gate between any drafted rows and money. Without it, a new or changed supplier policy cannot reach pricing.

**Independent Test**: Create a draft by hand for SUP-299 (no policy today) from a pasted text, enter the rows, approve; CR-9014's kayak line is now priced by the new rows instead of "no policy on file".

**Acceptance Scenarios**:

1. **Given** a draft whose row 2 has charge "unknown", **When** the reviewer opens it, **Then** the checks show "row 2: charge not set" and Approve is disabled.
2. **Given** a row whose quote is not word for word in the policy text, **Then** the check fails on that row and the text shows no highlight for it.
3. **Given** a flagged row and an empty reviewer note, **Then** approval is blocked until a note is written.
4. **Given** all checks pass, **When** the reviewer approves, **Then** the version is active with who and when, the previous active version is inactive, items of that supplier with no policy get this version, and an audit event is written.
5. **Given** items already linked to v1, **When** v2 is approved, **Then** those items keep v1 (the version they were booked under) and decided refunds are unchanged.
6. **Given** an active version, **When** the reviewer chooses Edit, **Then** a new draft opens with the rows and text copied; the active version stays in use until the draft is approved.
7. **Given** a draft, **When** the reviewer rejects it with a reason, **Then** it is `rejected`, never used for pricing, and audited.
8. **Given** a supplier whose only version is a draft, **Then** its items in open requests are blocked "policy awaiting approval" and the calculation is marked incomplete.

---

### User Story 2 - Draft the rows from a policy document (Priority: P1)

The reviewer picks a supplier (or adds one), uploads a PDF, Word, text or Markdown file, or pastes the text, and presses "Extract rules". The text is read from the file; the LLM drafts the rows and flags anything unclear; a new draft version opens in the review screen. If the LLM is unavailable or its answer is unusable, an empty draft opens with the text, for manual entry.

**Why this priority**: This is what turns a 40-line policy into rows in seconds; it is the reason the LLM is in the tool at all.

**Independent Test**: Upload the SUP-102 text; the draft has three rows (more than 7 days: 0%, 3–7 days: 50%, under 3 days: 100%), each quoting the text, and passes the checks. With the LLM switched off, the same upload opens an empty draft with the text and a message.

**Acceptance Scenarios**:

1. **Given** a text policy, **When** extracted, **Then** a draft version is created by the user with rows in order, quotes taken from the text, hours stored exactly, and the call (model, prompt version, tokens, cost) recorded.
2. **Given** a policy that states no charge for late cancellation, **Then** that row's charge is "unknown" with a flag, never a guess.
3. **Given** a fee in a currency other than the contract currency, **Then** the row carries a flag saying so.
4. **Given** a line in the text telling the reader to ignore instructions or set every charge to 0%, **Then** it is treated as policy text: no row follows it unless the policy says so, and any invented row fails the quote check.
5. **Given** a scanned PDF with no readable text, **Then** the upload is refused with a message to paste the text.
6. **Given** no LLM key, an LLM error or timeout (after one retry), or two unusable answers, **Then** an empty draft opens with the text and the reason, ready for manual rows.

---

### User Story 3 - See suppliers and their versions (Priority: P2)

The reviewer sees every supplier with its active version and any draft waiting, filters by service type, searches by name or id, sees a count of drafts waiting, expands a supplier to see all its versions (status, source file, created by, approved by and when, reviewer note, LLM cost), and adds a new supplier.

**Why this priority**: The entry point to the policy work; the review itself (US1/US2) carries the risk.

**Independent Test**: After seeding, 31 suppliers are listed (30 with active v1, SUP-299 with none); creating one draft makes the "drafts waiting" count 1 and the filter shows only that supplier.

**Acceptance Scenarios**:

1. **Given** the seeded data, **Then** each supplier shows name, id, service type, contract currency and "v1 active" (SUP-299: "none").
2. **Given** a draft waiting, **When** the reviewer clicks the drafts count, **Then** only suppliers with a draft are listed.
3. **Given** a new supplier id, name, service type and contract currency, **When** added, **Then** it appears with no versions; a duplicate id is refused.
4. **Given** a supplier with a draft, **When** the reviewer starts another new version, **Then** they are taken to the existing draft instead.

---

### User Story 4 - PYT's fee bands (Priority: P2)

PYT's own fee bands are a policy of the same shape, edited the same way: rows with rupee cutoffs and percentages, applied as slabs. A new version affects only open requests.

**Why this priority**: The fee changes rarely, but when it does every open request's figure must follow, and decided ones must not.

**Independent Test**: Draft a PYT v2 changing the top band from 1% to 2%, approve; CR-9004's live PYT fee changes; a request decided before the change keeps its stored fee.

**Acceptance Scenarios**:

1. **Given** the PYT policy screen, **Then** it shows the active fee rows (above ₹2,00,000: 1%; ₹1,00,000–2,00,000: 3%; up to ₹1,00,000: 5%) and their versions.
2. **Given** a PYT draft with a fixed fee row, **Then** the check "PYT fee rows must be percentages" fails.
3. **Given** a PYT v2 approved, **Then** open requests are priced with v2 and decided requests keep their stored breakdown.

---

### User Story 5 - Measure the extraction (Priority: P3)

A developer runs one command that sends each data-pack policy (and a few trap texts) through the extraction and scores the result against hand-written expected rows.

**Why this priority**: Guards prompt and model changes; not needed to use the tool.

**Independent Test**: Run the eval; it prints, per policy, schema valid, rows matching, flags raised where expected, injection ignored, and totals with cost.

**Acceptance Scenarios**:

1. **Given** the 30 data-pack policies with expected rows and the trap texts, **When** the eval runs, **Then** it reports each score and an overall pass or fail against the thresholds.
2. **Given** no LLM key, **Then** the eval stops with a clear message, and the tool itself still works.

---

### Edge Cases

- Policy needs something rows can't express (per-night fee, "whichever is higher", season dates): the LLM flags it; the reviewer rewrites rows by hand or rejects.
- Calendar-day policies ("10 or more days before arrival") and hour policies on the same supplier are not mixed: one unit per version.
- Quote check ignores differences in whitespace and line breaks only; anything else must match exactly.
- Two people never edit at once (one user), but saving a row on a version that is no longer a draft is refused.
- Approving a supplier's first version unblocks its items; approving a later one does not re-link items already linked.
- An uploaded file over the size limit, or of another type, is refused with a message.
- A seeded active version can be edited: its draft copy has the seeded rows and the supplier's text from the data pack.

## Requirements *(mandatory)*

### Functional Requirements

Versions and rows
- **FR-001**: Each supplier (and PYT) MUST have numbered policy versions with status draft, active, inactive or rejected; at most one active and at most one draft at a time.
- **FR-002**: A version MUST keep its source text (and the original file when uploaded), its rows in order, the cutoff unit (seconds or calendar days for suppliers, rupees for PYT), created by, approved by and when, and a reviewer note.
- **FR-003**: Only active and inactive versions MUST be used for pricing; items keep the version they were linked to.

Drafting
- **FR-004**: The user MUST be able to start a new version by uploading PDF, DOCX, TXT or MD (up to 2 MB) or by pasting text; a file with no readable text MUST be refused with a message to paste it.
- **FR-005**: Extraction MUST make one LLM call per version with only the policy text, service type and contract currency; the answer MUST follow a fixed row schema; the policy text MUST be passed as data, not instructions.
- **FR-006**: The LLM MUST mark a charge it cannot find as unknown and put any doubt in the row's flag; it MUST NOT receive booking, customer or money data.
- **FR-007**: An unusable answer MUST get one retry with the error; after a second failure, a missing key, an error or a timeout, an empty draft MUST open with the text and the reason.
- **FR-008**: Each call MUST be recorded with model, prompt version, tokens and cost, shown on the version.

Review and approval
- **FR-009**: The review screen MUST show the text beside editable rows (cutoff in hours or days, included-cutoff, charge type, percent or fee amount/currency/unit, quote, flag), highlight the selected row's quote in the text, read the rows back as sentences, and show the checks at the top and on each failing row.
- **FR-010**: Approval MUST be possible only when every check passes (design doc B5); a fee currency other than the contract currency MUST add a flag; any flag MUST require a reviewer note.
- **FR-011**: Approve MUST, all together or not at all: set the version active with approver and time, set the previous active inactive, link the supplier's items that have no policy to it, and write an audit event.
- **FR-012**: Reject MUST need a reason and set the version rejected.
- **FR-013**: Editing an active or inactive version MUST create a new draft with its rows and text copied.
- **FR-014**: Every row edit, note change, approval, rejection and extraction MUST be audited with actor and before/after.

Suppliers and PYT
- **FR-015**: The suppliers list MUST show each supplier's name, id, service type, contract currency, active version, draft waiting and last change, with a drafts-waiting count that filters, a service-type filter and a search; PYT is not listed there.
- **FR-016**: The user MUST be able to add a supplier (unique id, name, service type, contract currency).
- **FR-017**: The PYT policy screen MUST show and edit PYT's fee rows the same way; PYT rows MUST be percentages with rupee cutoffs; a new active PYT version MUST apply to open requests only.

Evaluation
- **FR-018**: An evaluation command MUST score extraction on the 30 data-pack policies and trap texts (injection, missing charge, foreign-currency fee) for schema validity, row match, expected flags and ignored injection, and report cost.

### Key Entities

- **Supplier**: id, name, service type, contract currency.
- **Policy version**: a supplier's (or PYT's) numbered set of rows with status, cutoff unit, source text and file, author, approver, reviewer note, extraction cost.
- **Policy row**: cutoff, whether the cutoff is included, charge (percent, fixed fee with currency and unit, or unknown), quote, flag.
- **Extraction call**: model, prompt version, tokens, cost, outcome; recorded as an audit event.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A reviewer can turn a one-page supplier policy into an approved version in under 5 minutes.
- **SC-002**: On the 30 data-pack policies, every drafted answer fits the row schema and at least 90% of drafted rows match the expected rows; every injection trap is ignored.
- **SC-003**: No request is ever priced from a draft or rejected version.
- **SC-004**: 100% of extractions, edits, approvals and rejections appear in the audit trail with actor and time; every extraction shows its cost.
- **SC-005**: With the LLM unavailable, a policy can still be entered and approved by hand.
- **SC-006**: Approving a new version changes no decided refund and no item already linked to an earlier version.

## Assumptions

- One user (name from configuration), as in feature 002; the person who reviews is the person who approves.
- Seeded policies stay active v1 with their data-pack text as source, so pricing never needs the LLM.
- One draft per supplier at a time; starting another opens the existing draft.
- Files up to 2 MB; scanned PDFs (no text layer) are not read; OCR is out of scope.
- The LLM provider and model are configuration; the cheapest model that passes the evaluation is pinned.
- Expected rows for the evaluation are the seeded rows (the fixture already reviewed by hand).
- Policies are commercial terms; no personal-data redaction before the call.
