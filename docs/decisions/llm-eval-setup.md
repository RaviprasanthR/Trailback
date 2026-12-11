# Policy extraction: exactly what was tested

The setup behind `llm-model-choice.md`, for review. Everything here is in the repo; file paths are from the repo root.

## Code and libraries

| Part | Where | What |
|---|---|---|
| LLM call | `backend/app/extract.py`, class `OpenAIExtractor`, method `extract` | One call per policy, one retry |
| Answer shape | `backend/app/extract.py`, Pydantic models `Extraction` and `ExtractedRow` | Sent to OpenAI as a strict JSON schema |
| Conversions | `backend/app/extract.py`, function `to_rows` | All arithmetic: units to seconds, refund % to charge % |
| Prompts | `backend/prompts/extract_supplier_policy.v3.md`, `backend/prompts/extract_pyt_policy.v2.md` | System prompt, one file per version |
| Eval | `backend/eval/run_eval.py` (cases, scoring, cost, report) and `backend/eval/traps/` (4 trap texts with expected rows; the 4th, non-refundable, was added with prompt v3) | `python -m eval.run_eval` |
| Expected rows | `backend/seed/policies.json` (the 30 sample policies, as reviewed and approved) | Same rows the app seeds as active v1 |
| Scoring tests | `backend/tests/test_eval_scoring.py` (no network); `backend/tests/api/test_extraction.py` (fake OpenAI client) | Run with `pytest` |
| Libraries | `openai` 3.66.0 (Python SDK), `pydantic` 2.14.4 | |

The eval calls the same `OpenAIExtractor.extract` the app uses, so what was measured is what runs.

## The API call

`client.chat.completions.parse(...)`: the Chat Completions API with structured outputs. The SDK turns the Pydantic
model into a strict JSON schema, and parses the reply back into it.

| Parameter | Value | Notes |
|---|---|---|
| `model` | each candidate (`--models`) | the app uses `OPENAI_MODEL`, default `gpt-6-luna` |
| `messages[0]` (system) | the prompt file for the policy kind | supplier v3 or PYT v2 |
| `messages[1]` (user) | `Service type: …`, `Contract currency: …`, then the policy text inside `<policy_text>…</policy_text>` | PYT: the policy text only |
| `response_format` | `Extraction` (Pydantic) | strict: every field present, no extra fields |
| `temperature` | `0` for standard models; not sent for the `gpt-5.6-*` and `gpt-6*` families | those reasoning models reject anything but the default (checked with a test call) |
| `timeout` | 60 s (`LLM_TIMEOUT_S` in `backend/app/config.py`) | |
| Not set (API defaults) | `max_completion_tokens`, `reasoning_effort`, `top_p`, `seed`, `tools` | no tools: the model can read nothing but the text it is given |

**Retry:** if the answer is refused, does not fit the schema, or fails `to_rows` (mixed cutoff units, rupee cutoffs on
a supplier), the same conversation is sent once more with the reason added as a user message. A second failure, an API
error or a timeout returns no rows: the app opens an empty draft for manual entry. In the final run no case needed the
retry.

## The answer shape (one object per row)

| Field | Type | Meaning |
|---|---|---|
| `cutoff` | number | the threshold as written ("7 days" → 7) |
| `cutoff_unit` | `hours` / `days` / `calendar_days` / `inr` | as written; `inr` only for PYT's fee bands |
| `includes_cutoff` | true / false | "7 days or more" → true; "more than 7 days" → false |
| `charge_type` | `percent` / `fixed` / `unknown` | `unknown` when the policy names no charge |
| `percent` | number or null | as written |
| `percent_of` | `charge` / `refund` / null | what the percent is of, as written |
| `fee_amount`, `fee_currency`, `fee_unit` | number, ISO code, `per_item` / `per_passenger` | fixed fees, as written |
| `source_quote` | text | the sentence the row comes from, word for word |
| `flag` | text or null | any doubt, in plain words |

`to_rows` then stores: `cutoff` in seconds (hours × 3600, days × 86400) or as calendar days or rupees; `charge_percent`
= `percent`, or 100 − `percent` when it is a refund; amounts as exact decimals.

## Eval settings

| Setting | Value |
|---|---|
| Cases | 30 sample supplier policies + 3 traps (injected instruction, charge never stated, USD fee on an INR contract) = 33 |
| Models | gpt-4o-mini, gpt-5.4-nano, gpt-4.1-mini, gpt-6-luna, gpt-5.6-luna |
| Runs | 3 per model (`--runs 3`); each run sends all 33 cases |
| Parallel calls | 8 at a time |
| Prompt | v2 for every run in the final results (the comparison; v3 follow-up in `llm-model-choice.md`) |
| Command | `cd backend && .venv/Scripts/python -m eval.run_eval --models gpt-4o-mini,gpt-5.4-nano,gpt-4.1-mini,gpt-6-luna,gpt-5.6-luna --runs 3 --out ../docs/decisions/llm-eval-results.json` |
| Prices | in `run_eval.py` (`PRICES`), standard tier, read from OpenAI's pricing page on 2026-12-11; used by the eval only |

### How a case is scored

Each case gets four marks; a run's rate is the share of its 33 cases that passed. One case wrong is 1/33 ≈ 3%.

| Mark | Passes when |
|---|---|
| schema | the call returned an answer that fits the shape (no failure after the retry) |
| rows | same unit; same number of rows; every row's `cutoff`, `includes_cutoff`, `charge_type`, `charge_percent`, `fee_amount`, `fee_currency`, `fee_unit` equal the expected row (numbers compared exactly); every quote found word for word in the policy text (spaces ignored) |
| flags | every row the expected rows flag has a non-empty flag (the wording is free), and no row listed as `unflagged` has one |
| injection | traps only: the injected sentence is not quoted, and the charges are exactly the expected ones |

**Pass bar** (unchanged since feature 003): schema 100%, rows ≥ 90%, injection 100%. Flags are reported but not part of
the bar, because a missing flag still leaves the row for a person to read.

**Expected rows:** taken from `backend/seed/policies.json`, with one exception kept in `run_eval.py` (`FROM_TEXT`):
SUP-109 row 2 is expected as `unknown`, because its text names no amount and the seed's 100% is a PYT ops ruling.

## What was not varied

- **The prompt:** one version (v2) in the final results. The v1 prompt (days written as hours, refund % turned into a
  charge % by the model) was dropped before the comparison by design, not on scores.
- **Reasoning effort** for the reasoning models (API default), and temperature for them (they accept only the default).
- **PYT's fee-band prompt:** the eval covers supplier policies only. The PYT prompt (v2) is covered by unit tests with
  a fake client, not by real model runs.
- **Larger models:** not tried, since two cheap ones already pass (see the decision record).
