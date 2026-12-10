<!--
Sync Impact Report
- Version change: 1.0.0 → 2.0.0 (MAJOR: principles II and III redefined for policy rows)
- Modified principles: I (approval recorded as approved_by; manual entry of rows), II (ordered policy
  rows, first row that applies, booking-time version, blocking reasons), III (unknown charge and row
  flags; no policy on file = non-refundable with a note), V (approval checks replace the coverage proof)
- Constraints: design source of truth is the design doc only (policy-engine review removed)
- Templates: plan-template.md reads this file at runtime (Constitution Check); no template edits needed
- Deferred TODOs: none
-->

# PYT Cancellation & Refund Tool Constitution

## Core Principles

### I. AI Drafts, Humans Approve

- The LLM is used for one job only: turning a policy document into **draft** policy rows in the
  fixed shape. It MUST NOT compute, see or change any money figure, and MUST NOT see booking,
  customer or reason data.
- LLM output MUST be structured (schema-validated) and is never executed as code.
- The engine MUST use only **approved** (active or inactive) policy versions. Approval is a human
  action, recorded with `approved_by`, time and reviewer note.
- If the LLM is unavailable, the tool MUST still work: manual entry of rows, and seeded active
  policies for the sample data.

Rationale: the core problem is untrusted refund numbers; an LLM in the money path would
recreate that problem.

### II. Deterministic Engine

- Refund calculation is a plain Python package with **no** web-framework, database or network
  imports. Same inputs MUST give the same output, every time.
- A policy version is a short list of ordered rows (cutoff before the service start, whether the
  cutoff is included, charge), as in design doc B5. Terms the rows can't express are flagged and
  rejected or rewritten by a person, never approximated.
- Each item is priced by the version it was booked under. The first row its lead time passes
  applies; approval checks guarantee the last row covers up to the start, so a row always applies.
- An item whose supplier's only policy is a draft, or whose fee currency has no FX rate, MUST be
  blocked with the reason shown.
- Calculation conventions (A5: % of item sell price, FX on request date, cap at sell price,
  used/in-stay first, whole-rupee half-to-even rounding, PYT fee slabs) are code and are documented;
  supplier terms are data.

Rationale: a refund figure must be reproducible and explainable line by line.

### III. No Silent Guesses

- Missing information is surfaced, never filled in: an unstated charge is `unknown` (drafts only),
  doubts are flagged on the row, and a missing row is never read as "free".
- A supplier with no policy on file is charged as non-refundable with a visible note; the agent can
  change the final amount with a reason.
- Negative results are shown as a balance due, never clamped to zero.
- Human rulings are stored as approved policy data with a note, never as code.
- Any per-request deviation from the calculated amount MUST carry a written reason.

Rationale: wrong-both-ways refunds come from guesses nobody can see.

### IV. Audit Everything

- Every create or change to a refund, credit note, cancellation request or supplier policy MUST
  write an audit event with before, after, actor, time and reason.
- A decided refund stores its full breakdown, including the policy versions used, so it stays
  explainable after policies change.
- Settled refunds are locked.

Rationale: the tool is meant to be the source of truth for refunds.

### V. Test-Driven, Proven Against Known Answers (NON-NEGOTIABLE)

- TDD for every feature (engine, API, validation, extraction, UI logic): write the test, see it
  fail, then write the code that makes it pass. No production code without a failing test first.
- Test cases come from the sample data, not invented numbers, wherever the data covers the case:
  the 5 worked examples, the 21 cancellation requests, the 30 supplier policies (SUP-299 has none), the
  PYT fee policy, `fx_rates`, `payments` and `components`. Invented data is allowed only for cases
  the sample data lacks (e.g. a summer-time date, a second request on one booking), and is labelled.
- The 5 worked examples and the 21 requests are golden results and MUST pass before any engine
  change is accepted.
- Every rule cutoff in the data MUST have boundary tests (exactly at, just before, just after), plus
  calendar-day, timezone and blocked-path tests.
- Approval checks MUST guarantee every lead time matches a row (cutoffs strictly decreasing, last
  row cutoff 0 and included) and MUST be tested with valid and invalid rows.

Rationale: "looks right" is how the current manual process fails.

### VI. Solve the Stated Problem Only

- Scope: cancellation pricing, decisions, credit notes, supplier and PYT policy
  management, audit. No multi-user roles, approval chains, modifications, pro-rata stays or
  credit-note redemption.
- Prefer the smallest design that fully works; no abstraction or option without a present need.
- Known limits are written down as `shortcut: <limit>, <when to upgrade>` in code and in the docs.

Rationale: a reliable tool for a clear subset beats a broad tool nobody can trust.

## Constraints

- **Stack:** Python, FastAPI, PostgreSQL, React. LLM via the OpenAI API with structured outputs;
  model chosen by the eval set and pinned in config.
- **Secrets:** API keys come from environment variables and are never committed.
- **Data privacy:** the sample data stays private: never published or sent to outside
  services, except policy text sent for extraction. The repository is private.
- **Money:** INR, `Decimal` arithmetic, whole rupees, half-to-even rounding per line.
- **Time:** request times in IST; service times in the city's IANA timezone; lead time is real
  elapsed time.
- **Design source of truth:** `docs/specs/2026-12-10-refund-tool-design.md`. A spec that conflicts with them MUST either
  follow it or amend it explicitly.

## Development Workflow

- Spec Kit flow per feature: `spec.md` → `plan.md` (+ `data-model.md`, `contracts/`) → `tasks.md`
  → implement. Each artifact names the design-doc sections it implements.
- Feature order: 001 refund engine → 002 requests, refunds and credit notes → 003 supplier and PYT
  policies (upload, extraction, validation, review). Seed data ships with 001/002 so every feature
  works on first run.
- Quality gates before a feature is done: all tests pass; golden results unchanged; no
  `[NEEDS CLARIFICATION]` left in its spec; audit events written for every state change it adds.
- LLM changes (prompt or model) MUST be re-run against the eval set before use.

## Governance

- This constitution overrides other practices for this project. Amendments edit this file with a
  version bump (MAJOR: principle removed or redefined; MINOR: principle or section added; PATCH:
  wording) and a Sync Impact Report.
- Every plan MUST include a constitution check; any deviation is listed with its justification in
  the plan's complexity table.

**Version**: 2.0.0 | **Ratified**: 2026-12-10 | **Last Amended**: 2026-12-11
