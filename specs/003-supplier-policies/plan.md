# Implementation Plan: Supplier and PYT policies

**Branch**: `003-supplier-policies` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/003-supplier-policies/spec.md`

## Summary

Policy versions become editable in the app. A new version starts from an uploaded file or pasted text: the text is read (pypdf, python-docx, or as-is), one OpenAI structured-output call drafts the rows, and the draft opens in a review screen with the text, the rows, the engine's `check_policy` results and a plain-sentence read-back. Approve activates it (previous active → inactive, unlinked items linked) in one transaction; reject needs a reason. PYT's fee bands use the same screens. Every step is audited; the extraction call's model, prompt version, tokens and cost go on its audit event. An eval command scores the extraction against the seeded rows plus trap texts.

## Technical Context

**Language/Version**: Python 3.12; TypeScript 5 (React 19, Vite)

**Primary Dependencies**: as 002, plus `openai` (structured outputs with Pydantic), `pypdf`, `python-docx`, `python-multipart` (uploads). Frontend: no new packages.

**Storage**: PostgreSQL (002 schema + `supplier_policies.source_text`, a one-draft-per-supplier index). Uploaded originals on disk under `backend/storage/policies/<version id>/` (gitignored).

**Testing**: pytest against `trailback_test` with a fake extractor injected through a FastAPI dependency (no network in tests); Vitest for the cutoff unit helpers.

**Target Platform**: local machine, as 002

**Project Type**: web application (`backend/` + `frontend/`)

**Performance Goals**: review screen and checks under 300 ms; extraction bounded by the LLM (timeout 60 s, one retry)

**Constraints**: the LLM sees only policy text, service type and contract currency (constitution I); `OPENAI_API_KEY` from the environment only; without a key the tool works (manual rows, seeded policies); no migrations tool (a schema change means recreating the local database and reseeding)

**Scale/Scope**: 31 suppliers + PYT, a handful of versions each; 4 screens, ~12 endpoints

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Check | Status |
|---|---|---|
| I. AI drafts, humans approve | LLM only drafts rows from policy text into a fixed schema; output is a `draft`; only a person's approve makes it active; engine uses active/inactive only (unchanged in 002); manual entry when the LLM is unavailable. | Pass |
| II. Deterministic engine | `check_policy` and `price_request` unchanged; approval effects are data changes the engine reads. | Pass |
| III. No silent guesses | `unknown` charge and flags from the LLM; flags need a reviewer note; invented rows fail the quote check; extraction failures shown, not hidden. | Pass |
| IV. Audit everything | Extraction, row saves, note changes, approve, reject, copy, supplier added: audit events with before/after, actor; extraction cost on its event. | Pass |
| V. Test-first, known answers | API tests first with a fake extractor; the seeded rows of the 30 data-pack policies are the eval's expected answers. | Pass |
| VI. Solve the stated problem only | Whole-row-set saves (no per-cell endpoints), no OCR, no PII redaction (shortcut noted), no prompt UI, no multi-user locking. | Pass |

Post-design re-check: passes.

## Project Structure

### Documentation (this feature)

```text
specs/003-supplier-policies/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── http-api.md
└── tasks.md            # next: /speckit-tasks
```

### Source Code (repository root)

```text
prompts/
├── extract_supplier_policy.v3.md   # v1, v2 superseded
└── extract_pyt_policy.v2.md
backend/
├── app/
│   ├── config.py        # + OPENAI_MODEL, price table, STORAGE_DIR
│   ├── models.py        # + source_text, one-draft index
│   ├── seed.py          # + source text per seeded version
│   ├── extract.py       # file → text; LLM schema, prompt, call, retry, cost (Extractor)
│   ├── policies.py      # versions: create, copy, save rows, note, check, approve, reject; suppliers
│   └── main.py          # + supplier and policy routes
├── eval/
│   ├── run_eval.py      # python -m eval.run_eval
│   └── traps/           # injection, missing charge, foreign-currency fee
├── storage/             # uploaded originals (gitignored)
└── tests/api/
    ├── test_suppliers.py
    ├── test_policy_review.py
    └── test_extraction.py
frontend/src/
├── Suppliers.tsx        # list, filters, drafts count, expand versions, new version
├── PolicyReview.tsx     # text + rows + checks + read-back; approve / reject; used for PYT too
├── PytPolicy.tsx        # PYT active rows and versions
└── cutoff.ts (+ test)   # seconds/days ↔ hours/days input
```

**Structure Decision**: same web application. Policy logic gets its own module (`policies.py`) beside the refund `service.py`; LLM and file reading in `extract.py` so tests swap one dependency.
