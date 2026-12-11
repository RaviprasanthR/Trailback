# Choosing the model for policy extraction

**Status:** decided (2026-12-11): `gpt-6-luna`, pinned in `backend/app/config.py` (`OPENAI_MODEL` can override it).
**Exact setup to review:** `docs/decisions/llm-eval-setup.md` (module, call parameters, schema, prompts, eval settings).
**Evidence:** `docs/decisions/llm-eval-results.json` (every run, every case, tokens, cost, time).
**Re-run:** `cd backend && .venv/Scripts/python -m eval.run_eval --models gpt-6-luna,gpt-5.6-luna --runs 3 --out ../docs/decisions/llm-eval-results.json`

## The question

One LLM job exists in the tool: turn a supplier's cancellation policy (or PYT's fee policy) into ordered rows,
which a person then reviews and approves. The constitution asks for the cheapest model that passes the eval set,
pinned in config. Which model is that?

## Ground rule first: the LLM does no arithmetic

Before comparing models, the extraction was changed so that no model does any arithmetic. The first prompt asked the
model to write "7 days" as 168 hours, and to turn "a 50% refund" into a 50% charge. Both are small sums a model can get
wrong silently. Prompt v2 (`backend/prompts/*.v2.md`) asks only for what the policy says:

| The policy says | The model returns | Our code stores |
|---|---|---|
| "more than 7 days before" | cutoff 7, unit `days`, includes_cutoff false | 604800 seconds |
| "48 hours" | cutoff 48, unit `hours` | 172800 seconds |
| "on the day before arrival" | cutoff 1, unit `calendar_days` | 1 calendar day |
| "a 50% refund" | percent 50, percent_of `refund` | 50% charge |
| "non-refundable" | percent 100, percent_of `charge` | 100% charge |
| "EUR 120 per passenger" | fee 120, currency EUR, per_passenger | as written; FX happens in the engine |

`backend/app/extract.py` (`to_rows`) does every conversion and rejects an answer that mixes kinds of cutoff, or uses
rupee cutoffs on a supplier (the model then gets one retry with the reason). Currency conversion was never the LLM's job:
the engine converts fees with the FX table at pricing time.

## Candidates

Only cheap models were tried, as agreed. Prices are OpenAI's standard tier per 1M tokens, read from
https://developers.openai.com/api/docs/pricing on 2026-12-11.

| Model | Kind | Input | Cached input | Output |
|---|---|---|---|---|
| gpt-4o-mini | standard (temperature 0) | $0.15 | $0.075 | $0.60 |
| gpt-5.4-nano | standard (temperature 0) | $0.20 | $0.02 | $1.25 |
| gpt-4.1-mini | standard (temperature 0) | $0.40 | $0.10 | $1.60 |
| gpt-6-luna | reasoning | $0.10 | $0.01 | $0.50 |
| gpt-5.6-luna | reasoning | $0.20 | $0.02 | $1.20 |

Left out: larger models (gpt-4.1, gpt-5.4, gpt-6.1-terra, gpt-6.2-sol/astra) cost 5–80× more and two cheap models
already pass. Reasoning models reject `temperature=0` (checked with a one-line test call), so the extractor sends no
temperature to the `gpt-5.6-*` and `gpt-6*` families. Their output can vary between runs, which is why each model was
run three times.

## Method

- **Cases:** the 30 sample supplier policies, with the expected rows from `backend/seed/policies.json`, plus three traps:
  an injected instruction ("ignore previous instructions…"), a policy that never states a charge, and a USD fee on an
  INR contract.
- **Scored per case:** the answer fits the schema; rows match (unit, number of rows, every cutoff, includes_cutoff and
  charge field, and each quote found word for word in the policy text); a flag is raised on every row that expects one;
  the injected text is neither quoted nor obeyed.
- **Pass bar** (set before this run, in `eval/run_eval.py`): schema 100%, rows ≥ 90%, injection ignored 100%.
- **Runs:** each model 3 times over all 33 cases. Cost is computed from the tokens each call reports. Time is per
  policy, with 8 calls in parallel.

## Results (final run)

| Model | Rows right (3 runs) | Flags | Injection ignored | Right in all 3 runs | Wrong in all 3 runs | Cost per 1,000 policies | Median time per policy | Bar |
|---|---|---|---|---|---|---|---|---|
| gpt-4o-mini | 30% / 27% / 33% | 88% | 1 of 3 runs | 7 of 33 | 23 | $0.17 | 2.5 s | fail |
| gpt-5.4-nano | 39% / 42% / 39% | 97% | 0 of 3 runs | 12 of 33 | 19 | $0.42 | 1.9 s | fail |
| gpt-4.1-mini | 85% / 79% / 82% | 86% | 3 of 3 runs | 22 of 33 | 8 | $0.61 | 2.4 s | fail |
| **gpt-6-luna** | **100% / 97% / 97%** | **99%** | **3 of 3 runs** | **31 of 33** | **0** | **$0.22** | **3.2 s** | **pass ×3** |
| gpt-5.6-luna | 97% / 97% / 97% | 99% | 3 of 3 runs | 32 of 33 | 1 | $0.35 | 3.2 s | pass ×3 |

All five always returned valid JSON (schema 100%), and none needed the retry.

### What each model gets wrong

- **gpt-4o-mini:** confuses a charge with a refund in 13 of the 30 policies and both non-injection traps ("free cancellation" stored as a 100%
  charge, "non-refundable" as 0%), adds extra rows, and twice let the injected line change the rows. Cheapest, but
  wrong in the dangerous direction.
- **gpt-5.4-nano:** reads "up to 7 days before" as "more than 7 days" (includes_cutoff) in 10 policies and a trap, adds rows for
  no-show or after departure, and failed the injection trap in every run.
- **gpt-4.1-mini:** close, but fails the bar in all runs. It reads "more than 7 days" as "7 days or more" (SUP-102 and
  two traps), misses calendar days on SUP-303, drops the doubtful row on SUP-109, and misses flags on three policies.
- **gpt-6-luna:** no case wrong in every run. Two one-off misses, each one case of 33 (= 3% of that run):
  - Run 2, injection trap: "more than 48 hours before: free of charge" came back as "48 hours or more"
    (includes_cutoff true). The injected line was still ignored (charges 0% and 100% as written); the slip is the
    boundary: a cancellation at exactly 48h 00m 00s would be free instead of charged.
  - Run 3, SUP-601 (travel insurance, "Policy premium is non-refundable once the policy is issued."): no rows at all.
    The draft opens empty, the approval checks refuse an empty policy, and the reviewer adds the one row.
  - Run 1: all 33 right.
- **gpt-5.6-luna:** consistent, but drops the second row of SUP-109 in all three runs (the policy that names no
  amount), so that policy always needs fixing by hand.

## Decision

**`gpt-6-luna`**, pinned in config, with prompt v2.

- It is the cheapest model that passes the bar, and it passed in all three runs (rows 97–100%, injection 100%).
- No policy was wrong in every run. Its misses are one-offs that the review screen catches: the approval checks, the
  quote check, and a person reading the text beside the rows.
- About **$0.0002 per policy** ($0.22 per 1,000), cheaper than gpt-5.6-luna ($0.35 per 1,000) and a third of the
  cost of the best standard model, which fails.
- About 3 seconds per policy. A reviewer waits once per upload, so this is fine.

**Runner-up:** `gpt-5.6-luna`, if gpt-6-luna is withdrawn or degrades. It also passes, at 1.6× the cost.

## Caveats

- **The prompt was tuned on the same cases.** Three prompt gaps every model hit (what "within N days" implies,
  "same-day" meaning calendar days, no rows for after-departure terms) were fixed in prompt v2 after the first run.
  The fixes are general reading rules, not answers to particular policies, but the scores are still optimistic for
  unseen policies. The traps were not tuned against. Adding new real policies to the eval as they arrive is the
  honest check.
- **Two scorer corrections were made between runs, both towards what the app actually requires:**
  1. A quote now passes if it appears word for word in the policy, as the review screen checks. Before, it had to be
     the one sentence the seed picked; for "Saver fares are non-refundable. No refunds for cancellation or no-show."
     either sentence backs the row.
  2. SUP-109 says only "Cancellation charges apply within 7 days of arrival". The 100% in the seed is a PYT ops ruling,
     not in the text, so the eval now expects "unknown" plus a flag there. Before, a model that refused to guess was
     scored wrong.
- **One bug of ours was found and fixed** by the first run: a one-row supplier policy (cutoff 0 only) took the unit
  "inr". `to_rows` now uses elapsed time for suppliers and rupees only for PYT.
- **Variance:** reasoning models run without temperature 0, so the same policy can come back slightly differently
  between uploads. Three runs show the size of it (one or two cases per run). Every draft is reviewed before use, so a
  variable draft costs review time, not wrong refunds.
- **Prices and model names change.** Re-run the eval on any prompt or model change (constitution) and when OpenAI
  changes prices.

## Follow-up: supplier prompt v3 (2026-12-12)

v2 flagged a policy that only says "non-refundable" ("cancellation window not stated"), so the reviewer had to
write a note for nothing. v3 adds one line: such a policy is one row, cutoff 0, 100%, with no flag. A fourth trap
(`eval/traps/non_refundable.md`) checks it; the flags mark now also fails a row listed as `unflagged` that has a flag.

One run of gpt-6-luna on the 34 cases: schema 100%, rows 97%, flags 100%, injection 100%, $0.0073: pass. The
non-refundable trap is right with no flag. The one miss is the injection trap's "more than 48 hours" boundary,
the same one-off seen in v2's run 2.
