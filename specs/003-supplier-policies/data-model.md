# Data model: Supplier and PYT policies

Builds on the 002 tables (`specs/002-requests-refunds/data-model.md`). Changes only:

| Table | Change |
|---|---|
| `supplier_policies` | + `source_text` text not null (the extracted or pasted policy text; seeded: the data-pack section). + partial unique index `one_draft_policy` on `supplier_id` where `status = 'draft'`. `source_filename` = uploaded name, `pasted.txt`, or `data-pack` for seeded versions. |
| `audit_events` | no change; new `entity = 'policy'` / `'supplier'` actions below. |

Files: `backend/storage/policies/<policy id>/<source_filename>` holds an uploaded original (not for pasted or seeded versions).

## Audit actions

| entity | action | before / after |
|---|---|---|
| supplier | `added` | — / supplier fields |
| policy | `created` | — / {version_no, source_filename, copied_from?} |
| policy | `extracted` | — / {model, prompt_version, input_tokens, output_tokens, cost_usd, outcome: ok \| failed \| skipped, error?, attempts} |
| policy | `rows_saved` | {cutoff_unit, rows} / {cutoff_unit, rows} |
| policy | `note_changed` | {reviewer_note} / {reviewer_note} |
| policy | `approved` | {status: draft} / {status: active, replaced: previous id?, items_linked: n} |
| policy | `rejected` | {status: draft} / {status: rejected}; `reason` set |

## Rules (service, tested)

- Only a `draft` can change rows, note, cutoff unit, or be approved/rejected (else 409).
- One draft per supplier (index); new version or copy while one exists → 409 naming it.
- Cutoff unit: `seconds` or `calendar_days` for suppliers, `inr` for PYT (also a check).
- Saving rows: `seq` renumbered 1..n in the given order; values validated by type (400 on a bad value); checks then run; `added_flags` written to the row's `flag` if it is empty.
- Approve: only when `check_policy(...).ok`; previous active → inactive; `components.policy_id` set where null for that supplier; one transaction.
- Reject: non-blank reason.
- Copy (Edit an active/inactive version): new draft `version_no = max + 1`, same rows, cutoff unit, source text and file name, `copied_from` on the audit event.
- Version numbers: `max(version_no) + 1` per supplier.

## State transitions

```
draft ──approve (checks pass)──▶ active ──(next version approved)──▶ inactive
draft ──reject (reason)──▶ rejected
active/inactive ──edit──▶ new draft (copy)
```
