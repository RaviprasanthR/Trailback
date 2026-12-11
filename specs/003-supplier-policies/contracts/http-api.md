# HTTP API (additions)

Base path `/api`; errors `{"detail": "<plain message>"}` with 400 / 404 / 409 as in 002. Cutoffs are in the stored unit (seconds, calendar days or rupees); the screen converts hours/days for input.

| Method & path | Purpose | Body / result |
|---|---|---|
| `GET /suppliers?q=&type=&drafts=true` | List (FR-015); PYT excluded | `{drafts_waiting, rows:[{supplier_id, name, service_type, contract_currency, active:{id, version_no}\|null, draft:{id, version_no}\|null, updated_at}]}` |
| `POST /suppliers` | Add (FR-016) | `{supplier_id, name, service_type, contract_currency}` → supplier; 409 duplicate id; 400 blank field |
| `GET /suppliers/{id}/policies` | Versions, newest first (also `PYT`) | `[{id, version_no, status, source_filename, created_by, created_at, approved_by, approved_at, reviewer_note, cost_usd}]` |
| `POST /suppliers/{id}/policies` | New version (FR-004–008) | multipart: `file` **or** `text`; → policy detail (draft). 400 no readable text / bad type / too big; 409 a draft exists |
| `POST /policies/{id}/copy` | Edit an active/inactive version (FR-013) | → new draft detail; 409 a draft exists |
| `GET /policies/{id}` | Review screen | `{id, supplier:{...}, version_no, status, cutoff_unit, source_text, source_filename, has_file, reviewer_note, created_by, approved_by, approved_at, rows:[{seq, cutoff, includes_cutoff, charge_type, charge_percent, fee_amount, fee_currency, fee_unit, source_quote, flag, label, quote_found}], checks:{ok, failures:[{seq, message}]}, extraction:{model, prompt_version, cost_usd, outcome, error}\|null, audit:[events]}` |
| `PUT /policies/{id}/rows` | Save rows (draft) | `{cutoff_unit, rows:[...]}` → detail; 409 not a draft; 400 bad value |
| `PATCH /policies/{id}` | Reviewer note (draft) | `{reviewer_note}` → detail |
| `POST /policies/{id}/approve` | Approve (FR-010/011) | → detail; 400 with the failing checks; 409 not a draft |
| `POST /policies/{id}/reject` | Reject (FR-012) | `{reason}` → detail; 400 blank reason; 409 not a draft |
| `GET /policies/{id}/file` | Original upload | file download; 404 when pasted or seeded |
