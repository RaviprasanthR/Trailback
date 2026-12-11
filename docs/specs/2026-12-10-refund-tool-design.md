# Cancellation & Refund Tool: Design

Status: agreed direction · updated 2026-12-11 · internal

The reference for spec writing. Part A covers the whole tool. Part B covers supplier policies. Part C covers PYT's own policy. The data model is drawn, with sample rows, on the "Refund tool: data model and architecture" page (`docs/design/data-model-and-architecture.html`).

---

## Part A: The tool

### A1. Why

Today each cancellation takes the support team 30–40 minutes by hand, covering policies, dates, currencies and the fee, and still comes out wrong in both directions. The bar: *the team can trust the number and explain it to the customer.* The credit note is often forgotten. "Genuine case" judgement lives in people's heads.

The tool is **the source of truth for what PYT refunds on a cancellation, and why.**

### A2. Goals, non-goals, anti-goals

Goals
- Price every request in `cancellation_requests.csv` with a single, explained figure.
- Show every step: item status, the policy row applied, the lead time, the FX rate and date, the charge, the fee, the refund, the credit note and any balance due.
- Record the decision per request: calculated refund and credit note, the customer's choice, the final amount (the user may change it, with a mandatory reason), and its settlement. Everything is logged.
- Supplier policies: the AI turns a policy document into rows, a person reviews, edits and approves them, and the engine uses only approved versions.
- PYT's fee bands are rows too, edited and versioned the same way.

Non-goals (out of scope)
- Logins, roles and approval chains. There is **one user**, who logs in with HTTP Basic (name and password from the environment); the name is recorded as actor, creator and approver.
- Payouts, sending email to customers, editing bookings, managing users.
- Reading scanned (image-only) PDFs: no OCR. Files with no readable text are rejected with a message to paste the text instead.

Anti-goals (a failure even if it "works")
- A number that cannot be traced to a policy row, an FX rate and an input.
- The LLM producing or changing money figures.
- Losing history: approved policy versions are never edited, and every change to a refund decision is in the audit log with before and after.
- Silent guesses: every assumption shows as a flag or a note.

### A3. Stack (decided)

Python + FastAPI, Postgres, React. LLM: OpenAI API, key from `OPENAI_API_KEY`, never committed.

### A4. Approach

- **A policy is a short ordered list of rows.** Each row says: "if the request comes more than *cutoff* before the service starts, charge *this*". The cutoff is stored in seconds (or calendar days for date-based policies). All 30 supplier policies in the sample data fit in 1–3 rows each.
- **At upload, the LLM reads the policy and returns the rows.** A person checks them against the text, edits any field, and approves. Approval freezes that version.
- **At booking, each item records the policy version it was booked under** (`components.policy_id`), so a later policy change never alters an old booking's refund.
- **At cancellation, the engine works out the lead time** (service start − request time) and takes the first row the lead time passes. Same inputs, same answer, every time.
- The engine is a plain Python package with no FastAPI, database or network code. Inputs: request, booking + items + payments, the policy rows for each item, PYT's fee rows, FX rates. Output: a calculation (item lines, flags, totals, explanation). The API runs it whenever an open request is opened; it is stored only when the user decides (`refunds.breakdown`).
- The logic of `analysis/build_cases.py` ports into the engine. Its results are the expected values the engine is tested against.

### A5. Calculation conventions

From the worked examples in `data/worked_examples.md` and PYT ops rulings.

1. **Percentage charges apply to the item's INR sell price** (the support team's convention; reproduces worked examples 1–5).
2. **Fixed fees** are converted at the request date's FX rate. If that date is missing, the **higher** of the nearest earlier and later rates is used. The fee is capped at the item's sell price.
3. **Service start and end.** `components.starts_at` and `ends_at` (timestamptz) are worked out once, when the item is saved, from the service date, local time and the city's IANA timezone (`cities.timezone`), so summer time is handled. A blank time means 00:00 local. Visa and insurance are timed in IST. Hotels end at checkout (service date + nights).
4. **Lead time** = `starts_at` − the request time, in seconds. Deadlines run from **when the customer raised the request**, not when it was processed. For a policy whose `cutoff_unit` is `calendar_days` (SUP-303 only), lead = the service's local date − the request's date in the same timezone, in whole days.
5. **Which row applies.** Rows are read in `seq` order; the first where lead > cutoff, or lead = cutoff and `includes_cutoff` is true, applies. The last row always has cutoff 0 with `includes_cutoff` true, so every request before the start matches a row. Policy wording maps to rows by a fixed table, also given to the LLM:

   | Wording | Row |
   |---|---|
   | "more than N" | cutoff N, `includes_cutoff` false |
   | "N or more", "at least N", "until N", "up to N before" | cutoff N, `includes_cutoff` true |
   | "within N", "less than N" | the next row down (cutoff below N) |
   | "N to M days" | cutoff N days, `includes_cutoff` true (whole days: "5 to 9 days" covers 5.0 up to just under 10) |
   | "same day", "N day(s) before the date" | `cutoff_unit` = `calendar_days` |

   "N days" means N × 24 elapsed hours from the service start.
6. **Item status** comes before any row and is calculated from scope, request time, `starts_at`/`ends_at` and `is_active`:
   - `already_cancelled`: `is_active` is false (a decided refund cancelled it). In neither the cancelled value nor kept. Shown as "already cancelled in CR-xxxx", found from the decided refund whose breakdown lists the item.
   - `keep` (not in scope, still ahead) and `past` (not in scope, already happened): kept.
   - `used` (in scope, request at or after `starts_at`) and `instay` (hotel checked into, checkout ahead): kept, no refund, no row checked. This covers "no-show" and "after departure" clauses.
   - `cancel` (in scope, still ahead): priced by its policy.
7. **Which policy an item uses.**
   - Its `policy_id` version.
   - No `policy_id` and the supplier has **no policy at all** (SUP-299 Krabi Kayak): charged as non-refundable (100%) with a visible note "no policy on file"; the agent can change the final amount with a reason.
   - No `policy_id` and the supplier's only version is a **draft**: the item is **blocked** until it is approved.
8. **PYT fee** is charged on the full value of the cancelled services, using PYT's active fee rows applied as slabs, like income tax: 5% on the first ₹1L, 3% on ₹1L–₹2L, 1% above (₹2,50,000 → ₹8,500). A flat rate per band is not used: it would make the fee drop at each band edge.
9. **Credit note** = paid − kept − supplier charges (PYT fee waived). **Refund** = the same minus the PYT fee. **Paid** = payments minus the final amounts of earlier decided refunds on the same booking, so money is never returned twice. A negative result is shown as a **balance due**, never clamped, and listed under **To collect**; the agent decides whether to collect it (₹0 with a reason waives it). A credit note cannot be negative. Credit notes are valid 12 months (PYT policy; fixed in code).
10. **Duplicates** are found in code: a request on the same booking covering the same items as another open or decided request is marked `duplicate`, the link is written to its audit event, and it is never priced or refunded twice. CR-9005 is a duplicate of CR-9004.
11. **Rulings are policy data, not code**: rows plus a reviewer note. Alpine (SUP-109) 100% within 7 days; Orchard (SUP-105) "travel date" = check-in; visa (SUP-501), insurance (SUP-601) and Universal Studios (SUP-203) always non-refundable (PYT keeps no submission or issuance status); Emirates (SUP-403) USD fee converted as written. An agent can override any one request's final amount with a reason.
12. **Rounding.** All maths is `Decimal`; nothing is rounded mid-calculation. Each item charge and the PYT fee is rounded once to a whole rupee, **half to even** (₹693.50 → ₹694, ₹1,992.50 → ₹1,992), as PYT's worked examples 4 and 5 do. Totals are sums of rounded lines. The breakdown shows the exact value before rounding. Money columns are whole rupees.
13. **Per-passenger fees** multiply by `bookings.travellers`: every traveller is assumed to be on every item (the data has no per-item passenger count).

### A6. Screens

1. **Requests list**
   - Columns: request, booking, customer, destination, requested at, scope, status (`open` / `decided` / `duplicate`), amount (live calculated refund while open; `final_amount_inr` once decided), settlement status, flags.
   - Flags: duplicate, balance due, close to a deadline, possible genuine case, no policy on file, calculation incomplete.
2. **Request screen**
   - **Open request:** the calculation is live; nothing is stored until the user decides. **Decided request:** shows the stored `refunds.breakdown` and is never recalculated (its own items are inactive by then).
   - Header: booking facts, payments, request and reason.
   - **Timeline**: one row per item, showing the request moment against each item's service start and the policy cutoffs. Free / partial / full charge, used / in-stay, kept and already cancelled are colour-coded.
   - Item table: status, service start (local and IST), lead time, the row applied with its source quote, FX rate and date, charge, plain-English line.
   - Money panel: paid (payments, minus earlier decided refunds as a separate line), kept, supplier charges, PYT fee (slabs shown), refund, credit note, balance due.
   - **Blocked item** (supplier's policy still in draft, or no FX rate for the fee currency): no charge, only the reason. The totals are marked **calculation incomplete**, and Decide requires a final amount and a reason.
   - **Genuine-case panel**: reason category (medical, bereavement, work, family event, change of plans, better deal, personal reasons), set by keyword rules on the reason text and editable (saved on `cancellation_requests.reason_category`, audited). Context: travel insurance on the booking, the non-refundable amount, whether the customer is mid-trip. The tool never decides goodwill; the user does, by changing the final amount with a reason. An optional note holds anything else the agent learns about the case (saved on `cancellation_requests.case_note`, audited, editable while open).
   - **Decide**: pick the settlement: `credit_note` (PYT fee waived), `bank_transfer`, `upi` or `card_reversal`. The final amount is prefilled with the calculated one; changing it needs a reason (e.g. "Patong waived the hotel charge, ref 4471"). `credit_note` needs a final amount above zero. Saving, in one transaction: writes the `refunds` row with the breakdown, sets the request to `decided`, sets `is_active = false` on each item it cancelled, and writes an audit event. A credit note also creates its `credit_notes` row and is settled at once; a final amount of ₹0 is settled at once. While a refund is still pending, the settlement mode, final amount and reason can be changed (audited, on the stored calculation). Once settled, it is locked.
   - **Duplicate**: shown as "duplicate of CR-xxxx" with no money panel and no Decide.
   - Audit trail: every event on the request, its refund and its credit note.
3. **Refunds**: tabs over `refunds`.
   - **To pay**: not `credit_note`, final amount > 0, pending. Customer, mode, amount, days since decided.
   - **To collect**: final amount < 0, pending.
   - **Credit notes**: rows of `credit_notes`, with amount and expiry.
   - **Settled**: anything marked done.
   - Each tab shows count and total. "Mark settled" (cash modes only) requires a reference and writes an audit event.
4. **Suppliers**: list of suppliers; expanding one shows its policy versions (B2). The `PYT` row is not listed here.
5. **PYT policy**: its fee rows, edited the same way (Part C).

### A7. Data model

Twelve tables. The calculation is **not stored** while a request is open; what is stored is what a person decided (the refund with its calculation snapshot), its settlement, and policy versions. Every change is in `audit_events`.

Reference data (loaded from the sample data)
| Table | Columns |
|---|---|
| `cities` | name (PK), timezone (IANA, e.g. Asia/Bangkok) |
| `bookings` | booking_id, customer, destination, travellers, booking_date, departure_date, return_date, total_value_inr |
| `components` | component_id, booking_id, supplier_id, city, is_active (default true; false once a decided refund cancelled it), type, description, service_date, service_time_local, nights, supplier_cost, supplier_currency, sell_price_inr, policy_id (FK → supplier_policies, nullable: the version it was booked under), starts_at, ends_at |
| `payments` | id, booking_id, payment_date, amount_inr, mode |
| `fx_rates` | (date, currency) → inr_per_unit |

Policies
| Table | Columns |
|---|---|
| `suppliers` | supplier_id, name, service_type, contract_currency. One row is PYT itself (`PYT`, service_type `pyt`, INR). |
| `supplier_policies` | one row per version: id, supplier_id, version_no (unique per supplier), status (`draft` / `active` / `inactive` / `rejected`), cutoff_unit (`seconds` / `calendar_days` / `inr`), source_filename, reviewer_note, created_by, approved_by, approved_at, created_at |
| `policy_rules` | 1–3 rows per version: id, policy_id, seq, cutoff, includes_cutoff, charge_type (`percent` / `fixed` / `unknown`), charge_percent, fee_amount, fee_currency, fee_unit (`per_item` / `per_passenger`), source_quote, flag |

Policy files are kept on local disk; only the filename is stored:
```
storage/policies/SUP-301/v2/siam-transfers-2027.pdf   ← original upload, kept as-is
storage/policies/SUP-301/v2/extracted.txt             ← text read from it; the LLM and the review screen use this
storage/policies/PYT/v1/pyt-cancellation-policy.txt   ← pasted text is saved as a file too
```
*Shortcut: files outside the DB are not tamper-checked; add a `file_hash` column if that matters.*

Requests, refunds, audit
| Table | Columns |
|---|---|
| `cancellation_requests` | request_id, booking_id, requested_at (timestamptz), scope (ALL or component ids), reason, reason_category, case_note, status (`open` / `decided` / `duplicate`) |
| `refunds` | **one row per decided request.** request_id (PK, FK), booking_id, paid_inr, supplier_charges_inr, pyt_fee_inr, calculated_refund_inr, calculated_credit_note_inr, settlement_mode (`credit_note` / `bank_transfer` / `upi` / `card_reversal`), final_amount_inr (negative = customer owes), override_reason, breakdown (JSONB: item lines, flags, policy versions used), settlement_status (`pending` / `settled`), settlement_ref, settled_by, settled_at, created_at |
| `credit_notes` | **one row per credit note.** id (the credit note number), request_id (unique), booking_id, customer (name; the data has no customer id), amount_inr, expires_on (issue + 12 months), created_at. Separate so a future checkout service can read a customer's credit without knowing about refunds. |
| `audit_events` | id, entity, entity_id, action, before (JSONB), after (JSONB), reason, actor, at. Also holds each LLM call: model, prompt version, tokens and the raw reply. |

Example (CR-9010): calculated refund ₹9,099, calculated credit note ₹14,176 → `bank_transfer`, final ₹54,809, override_reason "Patong waived the ₹45,710 hotel charge after call, ref 4471", `pending` → appears under **To pay**.

### A7a. ER diagram

```mermaid
erDiagram
    CITY ||--o{ COMPONENT : "located in"
    BOOKING ||--|{ COMPONENT : contains
    BOOKING ||--o{ PAYMENT : "paid by"
    BOOKING ||--o{ CANCELLATION_REQUEST : requests
    SUPPLIER ||--o{ COMPONENT : supplies
    SUPPLIER ||--o{ SUPPLIER_POLICY : versions
    SUPPLIER_POLICY ||--|{ POLICY_RULE : "has rules"
    SUPPLIER_POLICY |o--o{ COMPONENT : "booked under"
    CANCELLATION_REQUEST ||--o| REFUND : "decided as"
    REFUND ||--o| CREDIT_NOTE : "issued as"

    CITY {
        text name PK
        text timezone "IANA zone"
    }
    BOOKING {
        text booking_id PK
        text customer
        text destination
        int travellers
        date booking_date
        date departure_date
        date return_date
        int total_value_inr
    }
    COMPONENT {
        text component_id PK
        text booking_id FK
        text supplier_id FK
        text city FK
        bool is_active "false once a decided refund cancelled it"
        text type "flight hotel activity transfer visa insurance"
        text description
        date service_date
        time service_time_local "nullable"
        int nights "nullable"
        numeric supplier_cost
        text supplier_currency
        int sell_price_inr
        bigint policy_id FK "nullable; version booked under"
        timestamptz starts_at
        timestamptz ends_at
    }
    PAYMENT {
        bigint id PK
        text booking_id FK
        date payment_date
        int amount_inr
        text mode
    }
    FX_RATE {
        date date PK
        text currency PK
        numeric inr_per_unit
    }
    SUPPLIER {
        text supplier_id PK
        text name
        text service_type
        text contract_currency
    }
    SUPPLIER_POLICY {
        bigint id PK
        text supplier_id FK "PYT for PYT's fee bands"
        int version_no "unique per supplier"
        text status "draft active inactive rejected"
        text cutoff_unit "seconds calendar_days inr"
        text source_filename
        text reviewer_note "required if any row has a flag"
        text created_by
        text approved_by
        timestamptz approved_at
        timestamptz created_at
    }
    POLICY_RULE {
        bigint id PK
        bigint policy_id FK
        int seq
        bigint cutoff
        bool includes_cutoff
        text charge_type "percent fixed unknown"
        numeric charge_percent
        numeric fee_amount
        text fee_currency
        text fee_unit "per_item per_passenger"
        text source_quote
        text flag
    }
    CANCELLATION_REQUEST {
        text request_id PK
        text booking_id FK
        timestamptz requested_at
        text scope "ALL or component ids"
        text reason
        text reason_category
        text case_note
        text status "open decided duplicate"
    }
    REFUND {
        text request_id PK, FK
        text booking_id FK
        int paid_inr
        int supplier_charges_inr
        int pyt_fee_inr
        int calculated_refund_inr
        int calculated_credit_note_inr
        text settlement_mode
        int final_amount_inr "negative = customer owes"
        text override_reason
        jsonb breakdown
        text settlement_status "pending settled"
        text settlement_ref
        text settled_by
        timestamptz settled_at
        timestamptz created_at
    }
    CREDIT_NOTE {
        text id PK
        text request_id FK, UK
        text booking_id FK
        text customer
        int amount_inr
        date expires_on
        timestamptz created_at
    }
    AUDIT_EVENT {
        bigint id PK
        text entity
        text entity_id "no FK by design"
        text action
        jsonb before
        jsonb after
        text reason
        text actor
        timestamptz at
    }
```

Integrity rules the diagram can't show:
- Partial unique index: at most one `active` version per supplier (PYT included). Approving a draft sets it `active` and the previous `active` one `inactive`, in one transaction.
- `active` and `inactive` versions and their `policy_rules` are never edited; a change is a new `draft` version (rows copied). Draft rows are edited in place, each edit audited.
- A new item gets its supplier's `active` version in `policy_id`, which never changes afterwards. Approving a supplier's first version fills `policy_id` on its items that have none.
- `policy_rules` per version: `seq` unique; cutoffs strictly decreasing; the last row cutoff 0 with `includes_cutoff` true.
- `starts_at` and `ends_at` are computed on save from service date, local time and city timezone (A5.3).
- Deciding a refund sets `is_active = false` on every item it cancelled, in the same transaction. A decided request always shows its stored breakdown.
- `refunds.override_reason` is required when `final_amount_inr` differs from the calculated amount for the chosen settlement.
- `settlement_mode = credit_note` only when `final_amount_inr > 0`; then a `credit_notes` row exists with the same amount, written in the same transaction, and the refund is settled on creation.
- `settlement_ref`, `settled_by`, `settled_at` are required when `settlement_status = settled`.
- Every insert or update on `refunds`, `credit_notes`, `cancellation_requests`, `supplier_policies` and `policy_rules` writes an `audit_events` row with before and after.
- `audit_events` and `fx_rates` have no foreign keys.
- Money is whole rupees; rates are numeric.

### A8. LLM use (only here)

- Turning a policy document (supplier or PYT) into rows. The LLM never sees booking amounts, customers or reasons, and never computes money.
- Not used for refund maths or goodwill.

| # | Concern | Decision |
|---|---|---|
| 1 | Input / output | One call per policy version. Input: `extracted.txt`, the supplier's service type and contract currency. Output, via OpenAI structured outputs (strict JSON schema from Pydantic models): a list of rows, each with `cutoff` and `cutoff_unit` as written (hours, days, calendar days or rupees), `includes_cutoff`, `charge_type` (`percent` / `fixed` / `unknown`), `percent` with `percent_of` (`charge` or `refund`, as written), `fee_amount`, `fee_currency`, `fee_unit`, `source_quote`, `flag`. The model copies numbers and does no arithmetic: code turns hours and days into seconds and a refund % into a charge %. |
| 2 | Saying "not stated" | `charge_type = unknown` when the policy gives no charge; `flag` holds any doubt in plain words (e.g. "free period only implied"). The model is told never to guess. |
| 3 | Response validation | Pydantic parse, then the approval checks (B5) run and are shown on the review screen. A parse failure gets **one** retry with the error fed back; a second failure saves an empty draft and shows the error, and the user enters rows by hand. |
| 4 | Determinism | Pinned model id and prompt version, recorded on the call's audit event; temperature 0 where the model accepts it (reasoning models take only the default). Output can vary a little, which is why it is a draft a person approves. Model choice: `docs/decisions/llm-model-choice.md`. |
| 5 | Prompt injection | The policy text goes in a delimited block marked as data; the system prompt says instructions inside it are content. No tools, no DB access. Every row must quote text that exists in the file, so invented rows fail the checks. |
| 6 | Prompt versioning | Prompts live in the repo (`prompts/extract_supplier_policy.v2.md`, `prompts/extract_pyt_policy.v2.md`); a change is a new file. |
| 7 | Usage | Tokens from the API response are written to the call's audit event. |
| 8 | Evaluation | Eval set: the 30 data-pack policies with hand-written expected rows, plus a few traps (an injection line, a missing charge, a USD fee on an INR contract). A script scores schema pass, rows matching expected, flags raised where expected, injection ignored. Run on every prompt or model change; the model is the cheapest one that passes, pinned in config. |
| 9 | PII | Policies are commercial terms; no PII detection is built. *Shortcut: add redaction before the call if uploads could contain personal data.* |
| 10 | Fallback | Missing key, API error or timeout (one retry), or two parse failures: an empty draft opens for manual entry, with the text alongside. Seeded policies are active fixtures, so all requests price with no LLM. |

### A9. Architecture

```mermaid
flowchart LR
    UI["React SPA<br/>requests · request screen · refunds · suppliers · PYT policy"]
    subgraph API["FastAPI"]
        R1["/requests, /refunds"]
        R2["/suppliers, /supplier-policies"]
        RS["Refund service<br/>load inputs → engine → show; on decide save refund + audit"]
        XS["Extraction service<br/>LLM → rows saved as draft"]
        VS["Approval checks<br/>row order · quotes · FX exists · flags answered"]
    end
    ENG["engine (plain Python)<br/>status · lead time · row · FX · fee · totals · explanation"]
    DB[("Postgres")]
    LLM["OpenAI API<br/>(rows from policy text only)"]
    SEED["Seed loader<br/>sample data CSVs + active policy fixtures"]

    UI --> R1 & R2
    R1 --> RS --> ENG
    R2 --> XS --> LLM
    R2 --> VS
    RS & R2 --> DB
    SEED --> DB
```

The engine imports nothing from FastAPI or the database. The approval checks are pure functions in the engine package.

---

## Part B: Supplier policies

Principle: **the AI drafts the rows, a person checks and approves them, the engine runs only approved versions.**

### B1. Workflow

1. Pick a supplier or add one (id, name, service type, contract currency).
2. Upload a PDF, DOCX, TXT or MD file, or paste the text (saved as `.txt`). The text is read into `extracted.txt`. A file with no readable text is rejected with a message to paste it.
3. The LLM returns the rows (A8). They are saved as a new `draft` version, `created_by` = the user. The call is logged in `audit_events`.
4. The review screen shows the text beside editable rows, with the checks and any flags.
5. The user edits rows (each edit audited), then approves or rejects.
6. Approve (only when every check passes): status `active`, `approved_by` and `approved_at` set, the previous active version becomes `inactive`, and the supplier's items with no `policy_id` get this version.
7. Editing an active version creates a new draft with its rows copied.

### B2. Screens

- **Suppliers list** (the only list)
  - One row per supplier: name, id, service type, contract currency, active version (or "none"), draft waiting (if any), updated.
  - A count of drafts waiting for review sits at the top and works as a filter. Other filters: service type, search.
  - Actions: "Add supplier", and per row "New policy version".
  - Expanding a row shows its versions, newest first: version, status, source file, created by, approved by and when, reviewer note. A draft opens the review screen editable; other versions open read-only.
```
┌ Suppliers                          [1 draft waiting]    [+ Add supplier] ┐
│ Search… · Service type ▾                                                 │
├──────────────────────────────────────────────────────────────────────────┤
│ ▸ Siam Transfers  SUP-301  transfer  THB   v1 active     —               │
│ ▾ Alpine Lodge    SUP-109  hotel     EUR   v1 active     v2 draft        │
│     v2  draft     alpine-2027.pdf  ops  11 Dec              [Review]   │
│     v1  active    alpine.txt       ops · approved 10 Dec     [View]     │
│                                             [+ New policy version]       │
└──────────────────────────────────────────────────────────────────────────┘
```
- **Add supplier / new policy version**: supplier fields (when adding), file drop or text area, one button "Extract rules". Progress: Extracting → Checking → Ready, then the review screen.

### B3. Statuses

`draft` → `active` → `inactive`, and `draft` → `rejected`.

| Status | Meaning | Used for pricing? |
|---|---|---|
| `draft` | uploaded, in review | no; items of a supplier with only a draft are blocked |
| `active` | the current approved version | yes; new items get it |
| `inactive` | an older approved version | yes, for items booked under it |
| `rejected` | reviewer said no | never |

A supplier with no versions at all is charged as non-refundable with a note (A5.7).

### B4. Review screen

```
┌ Alpine Lodge Interlaken · SUP-109 · hotel · EUR · v1 · draft ────────────────┐
│ ✕ 2 checks failing: row 2 charge unknown · flags need a reviewer note        │
├───────────────────────────────┬───────────────────────────────────────────────┤
│ SOURCE TEXT                   │ ROWS   (lead = time before check-in)          │
│                               │ # │ more than │ incl │ charge     │ quote │ ⚑ │
│ "Cancellation charges apply   │ 1 │ 168 h     │ ☑    │ 0 %        │  ✓    │ ⚑ free period only implied
│  [within 7 days of arrival]." │ 2 │ 0 h       │ ☑    │ [unknown▾] │  ✓    │ ⚑ amount not stated
│                               │ + Add row                                     │
│  (highlight = selected row)   │ Reads as: "7 days or more before check-in:    │
│                               │ free. Less than 7 days: ?"                    │
├───────────────────────────────┴───────────────────────────────────────────────┤
│ Reviewer note: [100% within 7 days (ops ruling)]       Save · Reject · Approve │
└────────────────────────────────────────────────────────────────────────────────┘
```

- Left: the extracted text, with a link to the original. The selected row's `source_quote` is highlighted by exact match.
- Right: one editable line per row: cutoff (entered in hours or days, stored in seconds), "includes cutoff" checkbox, charge type, percent or fee (amount, currency, per item / per passenger), quote, flag. Under the rows, the policy read back as plain sentences, generated from the rows. **No raw JSON.**
- Checks (B5) show at the top and on the failing row. Approve is disabled until all pass.

### B5. Rows and approval checks

Sample rows for 8 policies are on the data-model page. Two here:

SUP-404 Lufthansa (`cutoff_unit` = seconds)
| seq | cutoff | includes_cutoff | charge | source_quote |
|---|---|---|---|---|
| 1 | 86,400 | false | 0 % | Fully refundable if cancelled more than 24 hours before departure. |
| 2 | 0 | true | EUR 120 per passenger | Within 24 hours of departure: EUR 120 per passenger. |

SUP-109 Alpine Lodge, approved with reviewer note "No amount given; 100% within 7 days (ops ruling)"
| seq | cutoff | includes_cutoff | charge | flag |
|---|---|---|---|---|
| 1 | 604,800 | true | 0 % | free period only implied |
| 2 | 0 | true | 100 % (was `unknown`) | amount not stated |

Approval checks (pure functions, all must pass):

| Check | Example in the data |
|---|---|
| At least one row; cutoffs strictly decreasing; last row cutoff 0 with `includes_cutoff` true | — |
| No `charge_type = unknown`; percent 0–100; a fixed fee has amount > 0, currency and unit | SUP-109 row 2 until set to 100% |
| Every `source_quote` found word for word in `extracted.txt` | catches invented rows |
| FX rates exist for every fee currency other than INR | — |
| A fee in a currency other than the contract currency adds a flag on that row | SUP-403 USD fee on an INR contract |
| Any row with a flag → `reviewer_note` required | SUP-109, SUP-105, SUP-203, SUP-403, SUP-501, SUP-601 |
| `cutoff_unit` is `seconds` or `calendar_days` for suppliers, `inr` for PYT | — |

Policies that need something the rows can't express (per-night fees, "whichever is higher", season dates, pro-rata use) are flagged by the LLM and can only be rejected or rewritten by hand into rows a person confirms faithful. *Shortcut: the row shape covers the sample data; extend it when a real policy needs more.*

### B6. Seed data and demo cases

- All 30 policies in `supplier_policies.md` are seeded as `active` v1 from a checked-in fixture of rows (with the rulings' reviewer notes), so the 21 requests price with no API key. SUP-299 has no policy (non-refundable with a note).
- PYT's fee rows are seeded as `active` v1.
- Every row of `cancellation_requests.csv` is loaded as `open`; CR-9005 is found as a duplicate of CR-9004. The list can be exported as CSV.
- The demo shows: SUP-102 (three rows, "more than" = not inclusive), SUP-104 (72 h back from 15:00), SUP-109 (unknown charge resolved by a note), SUP-301 (fixed fee per transfer), SUP-303 (calendar days), SUP-403 (USD fee on an INR contract, flagged).

### B7. Design direction

A plain internal operations tool. Neutral background, clear type, subtle borders, consistent spacing. Status colours: green active/passing, amber draft/flag, red rejected/failing, grey inactive. No decorative gradients or animation. No raw JSON in the main views.

---

## Part C: PYT policy

PYT's fee bands are `policy_rules` rows under the supplier row `PYT`, with `cutoff_unit = inr`, edited the same way as supplier policies (upload or paste, LLM rows, review, approve, versioned, audited).

| seq | cutoff (₹) | charge |
|---|---|---|
| 1 | 2,00,000 | 1 % |
| 2 | 1,00,000 | 3 % |
| 3 | 0 | 5 % |

- The rows are applied as slabs (A5.8), not first-match: each row's rate applies to the part of the cancelled value above its cutoff and below the previous row's. CR-9004 (₹2,34,550): 34,550 × 1% + 1,00,000 × 3% + 1,00,000 × 5% = ₹8,345.50 → ₹8,346.
- Checks: the B5 row checks, with percentages 0–100 and no fixed fees.
- Each refund's breakdown records the PYT version it used. A change affects only **open** requests; decided refunds keep their stored amount.
- Credit-note rules (fee waived, 12-month validity) are fixed in code from the PYT policy text; only the fee bands are editable.

---

## Decisions

1. **PYT fee:** the fee table in `pyt_cancellation_policy.md`, applied as slabs.
2. **SUP-109:** 100% within 7 days, per ops ruling.
3. **No policy on file:** non-refundable with a visible note; a draft-only policy blocks the item.
4. **Policy version:** the one the item was booked under; data-pack bookings get the first approved version.
5. **LLM:** OpenAI API, model chosen by the eval set (A8 #8) and pinned in config.
6. **Approval record:** `created_by` and `approved_by` on each policy version; `reviewer_note` holds only the ruling text.
