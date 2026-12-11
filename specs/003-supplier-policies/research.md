# Research: Supplier and PYT policies

1. **LLM call: OpenAI Chat Completions `parse` with a Pydantic response model**, temperature 0, model from config (`OPENAI_MODEL`), timeout 60 s.
   Rationale: strict JSON schema from the same Pydantic models that validate it (design A8 #1); the SDK returns the parsed object or a refusal. Alternatives: function calling (same schema, more plumbing); free text + parsing (no guarantee).

2. **Schema in human units.** The model returns `cutoff_unit` in `hours | calendar_days | inr` and each row's `cutoff` in that unit; the service converts hours × 3600 to seconds. Every field is present (strict mode), nullable where unused: `cutoff, includes_cutoff, charge_type (percent|fixed|unknown), charge_percent, fee_amount, fee_currency, fee_unit (per_item|per_passenger), source_quote, flag`.
   Rationale: models read "48 hours" more reliably than they multiply; storage stays in seconds.

3. **Retry and fallback (A8 #3, #10).** Parse failure or refusal → one retry with the error appended; API error or timeout → one retry; then an empty draft with `extraction_error` on the audit event; the review screen shows only "Could not extract the rules from this policy. Please enter them manually." No key → empty draft at once, same warning.

4. **Prompt injection (A8 #5).** System prompt from `prompts/<name>.v<N>.md` (supplier v3, PYT v2); the policy text goes in the user message inside `<policy_text>` delimiters, described as data; no tools. Invented rows fail the quote check anyway.

5. **Prompt versioning.** Version = the prompt file's stem (e.g. `extract_supplier_policy.v1`), recorded on every call; a change is a new file.

6. **Cost.** `usage.prompt_tokens` / `completion_tokens` × a small price table in `config.py` (USD per million tokens, per model) → `cost_usd` on the audit event; the version shows the sum of its extraction events. *shortcut: prices are hand-entered; update the table when the pinned model or its price changes.*

7. **Model choice.** Default `gpt-4.1-mini`, to be confirmed by the eval (the cheapest model that passes is pinned). Without a key here, the eval is run by whoever has one; the tool does not depend on it.

8. **Testability: an `Extractor` dependency.** `extract.get_extractor()` is a FastAPI dependency returning the OpenAI-backed extractor (or `None` without a key); tests override it with a fake that returns canned rows, raises, or returns invalid output. No network in tests.

9. **File reading.** `.pdf` → pypdf text of all pages; `.docx` → python-docx paragraphs and table cells; `.txt`/`.md` → UTF-8 (BOM stripped). Empty text after stripping → 400 "no readable text; paste it instead". Limit 2 MB. Original saved to `storage/policies/<id>/<filename>`; pasted text saved as `pasted.txt` (source_filename). Alternatives: unstructured/textract (heavy).

10. **Source text in the database** (`supplier_policies.source_text`), the file on disk. Rationale: checks, the review screen and the eval need the text with the version; the original is only for download. Seeded versions take their section of `data/supplier_policies.md` (the same text the 001 tests check quotes against) and PYT the whole `pyt_cancellation_policy.md`.

11. **Row saves: whole set per save** (`PUT /policies/{id}/rows`), audited with the rows before and after. Rationale: the screen edits a small table; one endpoint, one audit event per save. Alternative: per-row endpoints (more code, same audit value).

12. **Checks.** `engine.check_policy(policy, source_text, contract_currency, fx_currencies)` on every read and save of a draft; `added_flags` (fee currency ≠ contract currency) are written onto the rows at save time so a reviewer note becomes required. `describe_rule` gives the read-back; rows with charge `unknown` read "charge not set".

13. **Approve.** In one transaction: lock the supplier's versions, previous active → inactive (flush first: partial unique index), draft → active with `approved_by`/`approved_at`, `UPDATE components SET policy_id = :id WHERE supplier_id = :s AND policy_id IS NULL`, audit. Items already linked keep their version (A5.7). PYT: no items; `calculate()` already reads the active PYT version, so open requests follow and decided ones keep their stored breakdown.

14. **One draft per supplier**: a partial unique index (`status = 'draft'`); creating a second → 409 naming the draft, and the UI shows "Review draft" instead of "New version".

15. **Eval.** `python -m eval.run_eval`: for each of the 30 policies in `data/supplier_policies.md` plus `eval/traps/*.md` (each with its expected rows in a sidecar JSON), call the real extractor and score: schema valid; rows equal to expected (cutoff in seconds/days, included, charge type and amount, currency, unit; quotes compared after whitespace normalisation); expected flags present; injection ignored (no row quoting the injected line, charges unchanged). Thresholds: schema 100 %, rows ≥ 90 %, injection 100 %. Prints a table and total cost; exits 1 on failure. The data-pack text is sent to OpenAI (allowed: constitution, Constraints).
