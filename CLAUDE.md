# Trailback: session context

Read this first. Keep it current: update "Status" and "Next" after every finished step (spec, plan, task phase, commit), and before a session gets long.

## Project

Cancellation and refund tool for PickYourTrail's support team: a deterministic engine prices each cancellation request from supplier policies (stored as ordered rows), FX rates and PYT's fee bands; a web app shows the calculation, records the decision, credit note and settlement; supplier policies are drafted by an LLM and approved by a person.
- Stack: Python 3.12, FastAPI, PostgreSQL, React. LLM: OpenAI API (`OPENAI_API_KEY`, never committed), policy extraction only.
- Repo: https://github.com/RaviprasanthR/Trailback (private). `main` + one branch per Spec Kit feature, merged by pull request.

## Sources of truth

- Design: `docs/specs/2026-12-10-refund-tool-design.md` (policies as ordered rows, booking-time policy version, data model, screens, LLM use).
- Data model page: `docs/design/data-model-and-architecture.html` (published privately: https://claude.ai/artifact/WEpnpQhU4vBfZhMhmkaNWQ, slug `ecc7244a-1d0b-44bd-9fb5-d2d63a382ef5`).
- Principles: `.specify/memory/constitution.md` (v2.0.0).
- Sample data: `data/` (private: never publish or send to outside services).
- Expected results: spec 001 golden table; evidence in `analysis/build_cases.py` → `analysis/cases.json`.

## Rules

- Spec Kit per feature: spec → plan → tasks → implement. Test-first (failing test before code).
- Keep it simple: smallest design that works; one user, no roles.
- Commit subjects: `[<branch> - <feature>] If applied this commit will <change>` (skill `commit-format`; hook `.githooks/commit-msg`, enable with `git config core.hooksPath .githooks`). Small logical commits with a short body.
- No secrets in the repo. Artifacts stay private.

## Features

| # | Feature | Branch | State |
|---|---|---|---|
| 001 | Refund engine (pure Python) | `001-refund-engine` | spec, plan, tasks done; implementation next |
| 002 | Requests, refunds, credit notes (API, DB, seed, UI) | — | not started |
| 003 | Supplier and PYT policies (upload, LLM rows, review, approve) | — | not started |

## Status (2026-12-11)

- 001: `specs/001-refund-engine/` has spec.md, plan.md, research.md, data-model.md, contracts/engine-api.md, quickstart.md, tasks.md (T001–T024). No code yet.

## Next

1. `/speckit-implement` for 001, starting at T001 (Setup), then Foundational T003–T007 (types, timing, `backend/seed/policies.json`, test loaders).
2. After US1 (T008–T013): 26/26 golden cases must pass; commit.
3. Then 002, 003, then the full README.
