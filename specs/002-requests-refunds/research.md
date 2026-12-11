# Research: Requests, refunds and credit notes

1. **Database access: SQLAlchemy 2 ORM, `create_all`, no migrations tool.**
   Rationale: one schema version so far; `create_all` plus a reseed is enough locally. Alternatives: Alembic (adds a tool and files with no present need). *shortcut: no migrations; add Alembic before the first schema change on a database that must keep its data.*

2. **Postgres in Docker Compose**, two databases (`trailback`, `trailback_test`) created by an init script.
   Rationale: tests run against the same engine as the app (JSONB, numeric, timestamptz). Alternative: SQLite for tests (different types and locking; would hide bugs).

3. **Test isolation: one seed per session, a rolled-back transaction per test** (SQLAlchemy `join_transaction_mode="create_savepoint"`, the app's session dependency overridden).
   Rationale: seeding takes about a second; rollback keeps tests independent and fast.

4. **The engine is called unchanged.** The service builds engine `Item`s from `components` (with `is_active`, the `policy_id` version's rows, `supplier_has_draft`) and `Booking.earlier_refunds_inr` from earlier decided refunds' final amounts. Rows go in as `Rule`s with `Decimal` values.

5. **Policy version per item.** The seed sets `components.policy_id` to the supplier's active v1 (the first approved version, A5.7). SUP-299 stays null and has no versions, so the engine applies "no policy on file".

6. **Breakdown storage.** The engine `Result` is converted with `dataclasses.asdict`, `Decimal` → string, `datetime`/`date` → ISO, and stored in `refunds.breakdown` (JSONB) with the item start times and the rows shown on the timeline. The API returns the same shape for open (live) and decided (stored) requests, so the screen renders both the same way.

7. **Money over HTTP as strings** (e.g. `"755783"`) so no float rounding; the frontend formats with Indian grouping.

8. **Duplicates.** After seeding (and whenever requests are loaded), requests are scanned in `requested_at` order; a request whose booking and resolved item set (ALL = the booking's items) equals an earlier open or decided request's becomes `duplicate`, with an audit event naming the original.

9. **Flags computed in the service** from the engine result: duplicate, balance due (refund < 0), close to a deadline (a cancelled item's lead time is less than 24 h above its row's cutoff and the next row charges more), possible genuine case (category medical, bereavement or family event), no policy on file, calculation incomplete.

10. **Reason category: keyword rules** — a small ordered dict in `service.py` (e.g. medical: hospital, surgery, doctor, illness, injury; bereavement: passed away, death, funeral; work: work, office, project, client; family event: wedding, family, mother, father; better deal: cheaper, better price, another agency; otherwise change of plans). Saved on first view; edits audited.

11. **Customer explanation: string templates** over the result: one sentence per cancelled item (row quote, charge), then the fee, then the refund, credit note option or balance due.

12. **Credit note number: `CN-<request_id>`** (e.g. `CN-CR-9004`). Rationale: one credit note per request, so it is unique and readable without a sequence. Expiry = decision date + 12 months (same day; 29 Feb → 28 Feb).

13. **Concurrency.** `refunds.request_id` is the primary key, so a second decide on the same request fails with a conflict (409). Request rows are locked `FOR UPDATE` during decide and update.

14. **Frontend: React + Vite + TypeScript, plain `fetch`, React Router, one CSS file.** No state library, no UI kit (design doc B7: plain internal tool). Vitest only for pure helpers (money formatting, tab filtering is server-side). Alternative: a component library (unneeded weight).

15. **CSV export** is served by the API (`/api/requests.csv`) with the list's columns, so the file matches what the screen shows.
