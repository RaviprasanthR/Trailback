"""US1: drafts reviewed, edited, approved or rejected; only approved versions price requests."""
from sqlalchemy import select

from app.models import AuditEvent, Component, Refund

KAYAK_TEXT = ("Free cancellation up to 24 hours before the tour.\n"
              "Within 24 hours of the tour: 100% charge.")
KAYAK_ROWS = [
    {"cutoff": 86400, "includes_cutoff": False, "charge_type": "percent", "charge_percent": 0,
     "source_quote": "Free cancellation up to 24 hours before the tour."},
    {"cutoff": 0, "includes_cutoff": True, "charge_type": "percent", "charge_percent": 100,
     "source_quote": "Within 24 hours of the tour: 100% charge."},
]


def new_draft(client, supplier="SUP-299", text=KAYAK_TEXT):
    res = client.post(f"/api/suppliers/{supplier}/policies", data={"text": text})
    assert res.status_code == 200, res.text
    return res.json()


def save(client, pid, rows, unit="seconds"):
    return client.put(f"/api/policies/{pid}/rows", json={"cutoff_unit": unit, "rows": rows})


def failures(detail):
    return [f["message"] for f in detail["checks"]["failures"]]


def kayak_line(client):
    calc = client.get("/api/requests/CR-9014").json()["calculation"]
    return calc, next(l for l in calc["lines"] if l["supplier_id"] == "SUP-299")


def actions(session, pid):
    return [e.action for e in session.scalars(select(AuditEvent).where(
        AuditEvent.entity == "policy", AuditEvent.entity_id == str(pid)).order_by(AuditEvent.id))]


def test_manual_draft_approved_prices_the_kayak(client, session):
    draft = new_draft(client)
    assert (draft["status"], draft["version_no"], draft["rows"]) == ("draft", 1, [])
    assert draft["source_text"] == KAYAK_TEXT and draft["extraction"]["outcome"] == "skipped"
    assert "no rows" in failures(draft)
    calc, line = kayak_line(client)  # a draft-only supplier blocks its items
    assert line["blocked_reason"] and calc["incomplete"]

    saved = save(client, draft["id"], KAYAK_ROWS).json()
    assert saved["checks"]["ok"] and [r["seq"] for r in saved["rows"]] == [1, 2]
    assert all(r["quote_found"] for r in saved["rows"]) and saved["rows"][1]["label"].endswith("full charge (100%)")

    approved = client.post(f"/api/policies/{draft['id']}/approve").json()
    assert approved["status"] == "active" and approved["approved_by"] == "agent"
    linked = session.scalars(select(Component.policy_id).where(Component.supplier_id == "SUP-299")).all()
    assert linked and set(linked) == {draft["id"]}
    calc, line = kayak_line(client)
    assert line["rule_seq"] is not None and line["note"] is None and not calc["incomplete"]
    assert "no_policy" not in client.get("/api/requests/CR-9014").json()["flags"]
    assert actions(session, draft["id"]) == ["created", "extracted", "rows_saved", "approved"]


def test_unknown_charge_blocks_approval(client):
    draft = new_draft(client)
    rows = [KAYAK_ROWS[0], {**KAYAK_ROWS[1], "charge_type": "unknown", "charge_percent": None}]
    detail = save(client, draft["id"], rows).json()
    assert "row 2: charge not set" in failures(detail) and detail["rows"][1]["label"].endswith("charge not set")
    res = client.post(f"/api/policies/{draft['id']}/approve")
    assert res.status_code == 400 and "charge not set" in res.json()["detail"]


def test_quote_must_be_in_the_text(client):
    draft = new_draft(client)
    detail = save(client, draft["id"], [KAYAK_ROWS[0], {**KAYAK_ROWS[1], "source_quote": "No refunds, ever."}]).json()
    assert detail["rows"][1]["quote_found"] is False and "row 2: quote not found in the policy text" in failures(detail)


def test_flag_needs_a_reviewer_note(client, session):
    draft = new_draft(client)
    detail = save(client, draft["id"], [{**KAYAK_ROWS[0], "flag": "free period only implied"}, KAYAK_ROWS[1]]).json()
    assert "flags need a reviewer note" in failures(detail)
    detail = client.patch(f"/api/policies/{draft['id']}", json={"reviewer_note": "Confirmed with supplier"}).json()
    assert detail["checks"]["ok"] and "note_changed" in actions(session, draft["id"])


def test_rows_saved_event_keeps_before_and_after(client, session):
    draft = new_draft(client)
    save(client, draft["id"], KAYAK_ROWS)
    event = session.scalars(select(AuditEvent).where(AuditEvent.entity_id == str(draft["id"]),
                                                     AuditEvent.action == "rows_saved")).one()
    assert event.before["rows"] == [] and len(event.after["rows"]) == 2


def test_bad_row_value_is_refused(client):
    draft = new_draft(client)
    assert save(client, draft["id"], [{**KAYAK_ROWS[0], "charge_type": "maybe"}]).status_code == 400
    assert save(client, draft["id"], KAYAK_ROWS, unit="inr").status_code == 400  # rupee cutoffs are PYT's


def sup102_v1(session):
    from app.models import SupplierPolicy
    return session.scalars(select(SupplierPolicy).where(SupplierPolicy.supplier_id == "SUP-102")).one()


def test_copy_then_approve_keeps_items_on_their_version(client, session):
    v1 = sup102_v1(session)
    client.post("/api/requests/CR-9010/decide", json={"settlement_mode": "upi", "final_amount_inr": "9099"})
    before = session.get(Refund, "CR-9010").breakdown

    draft = client.post(f"/api/policies/{v1.id}/copy").json()
    assert (draft["version_no"], len(draft["rows"]), draft["source_text"]) == (2, 3, v1.source_text)
    assert client.post(f"/api/policies/{v1.id}/copy").status_code == 409  # one draft at a time
    assert client.get("/api/suppliers/SUP-102/policies").json()[0]["status"] == "draft"

    approved = client.post(f"/api/policies/{draft['id']}/approve").json()
    assert approved["status"] == "active" and client.get(f"/api/policies/{v1.id}").json()["status"] == "inactive"
    assert set(session.scalars(select(Component.policy_id).where(Component.supplier_id == "SUP-102"))) == {v1.id}
    assert session.get(Refund, "CR-9010").breakdown == before


def test_reject_needs_a_reason_and_locks_the_version(client, session):
    draft = new_draft(client)
    assert client.post(f"/api/policies/{draft['id']}/reject", json={"reason": " "}).status_code == 400
    rejected = client.post(f"/api/policies/{draft['id']}/reject", json={"reason": "wrong supplier"}).json()
    assert rejected["status"] == "rejected"
    assert save(client, draft["id"], KAYAK_ROWS).status_code == 409
    assert client.post(f"/api/policies/{draft['id']}/approve").status_code == 409
    event = session.scalars(select(AuditEvent).where(AuditEvent.entity_id == str(draft["id"]),
                                                     AuditEvent.action == "rejected")).one()
    assert event.reason == "wrong supplier"
    _, line = kayak_line(client)  # rejected versions never price
    assert line["note"] and "no policy on file" in line["note"]


def test_unknown_policy_is_404(client):
    assert client.get("/api/policies/999999").status_code == 404


def test_copy_keeps_the_reviewer_note_so_a_ruled_version_stays_approvable(client, session):
    from app.models import SupplierPolicy
    v1 = session.scalars(select(SupplierPolicy).where(SupplierPolicy.supplier_id == "SUP-109")).one()
    draft = client.post(f"/api/policies/{v1.id}/copy").json()
    assert draft["reviewer_note"] == v1.reviewer_note and draft["checks"]["ok"]


# ---- US4: PYT's own fee bands ----

def pyt_v1(session):
    from app.models import SupplierPolicy
    return session.scalars(select(SupplierPolicy).where(SupplierPolicy.supplier_id == "PYT")).one()


def pyt_fee(client, rid):
    return client.get(f"/api/requests/{rid}").json()["calculation"]["totals"]["pyt_fee"]


def test_pyt_bands_are_edited_and_approved_like_a_supplier_policy(client, session):
    client.post("/api/requests/CR-9010/decide", json={"settlement_mode": "upi", "final_amount_inr": "9099"})
    decided_fee = session.get(Refund, "CR-9010").breakdown["totals"]["pyt_fee"]
    assert pyt_fee(client, "CR-9004") == "8346"

    draft = client.post(f"/api/policies/{pyt_v1(session).id}/copy").json()
    assert (draft["cutoff_unit"], len(draft["rows"])) == ("inr", 3)
    rows = [{k: r[k] for k in ("cutoff", "includes_cutoff", "charge_type", "charge_percent", "source_quote")}
            for r in draft["rows"]]

    fixed = [{**rows[0], "charge_type": "fixed", "charge_percent": None, "fee_amount": "500", "fee_currency": "INR",
              "fee_unit": "per_item"}, *rows[1:]]
    saved = client.put(f"/api/policies/{draft['id']}/rows", json={"cutoff_unit": "inr", "rows": fixed}).json()
    assert "row 1: PYT fee rows must be percentages" in [f["message"] for f in saved["checks"]["failures"]]

    rows[0]["charge_percent"] = "2"  # the top band, above ₹2,00,000
    saved = client.put(f"/api/policies/{draft['id']}/rows", json={"cutoff_unit": "inr", "rows": rows}).json()
    assert saved["checks"]["ok"], saved["checks"]
    assert client.post(f"/api/policies/{draft['id']}/approve").json()["status"] == "active"

    assert pyt_fee(client, "CR-9004") != "8346"
    assert session.get(Refund, "CR-9010").breakdown["totals"]["pyt_fee"] == decided_fee  # stored at decision
    assert "PYT" not in [r["supplier_id"] for r in client.get("/api/suppliers").json()["rows"]]


def test_labels_read_each_row_as_a_range(client):
    draft = new_draft(client, text=KAYAK_TEXT + "\nWithin 2 hours: 100% charge.")
    middle = {**KAYAK_ROWS[1], "cutoff": 7200, "charge_percent": 50}
    labels = [r["label"] for r in save(client, draft["id"], [KAYAK_ROWS[0], middle, KAYAK_ROWS[1]]).json()["rows"]]
    assert labels == ["Cancelled more than 24 hours before the start: free",
                      "Cancelled between 2 hours (included) and 24 hours (included) before the start: 50% charge",
                      "Cancelled less than 2 hours before the start: full charge (100%)"]


def test_label_wording():
    from decimal import Decimal
    from app.policies import label
    from engine.types import Rule
    first = Rule(1, 3, True, "percent", Decimal(0))
    assert label(first, "calendar_days", None, "hotel") == "Cancelled 3 calendar days or more before check-in: free"
    last = Rule(2, 0, True, "fixed", fee_amount=Decimal(50), fee_currency="EUR", fee_unit="per_passenger")
    assert label(last, "calendar_days", first, "hotel") == "Cancelled less than 3 calendar days before check-in: EUR 50 per passenger"
    only = Rule(1, 0, True, "unknown")
    assert label(only, "seconds", None, "flight") == "Cancelled any time before departure: charge not set"
    assert label(first, "calendar_days", None, "hotel", last=True) == ("Cancelled 3 calendar days or more before check-in: "
                                                                       "free. Less than 3 calendar days before check-in: full charge (100%)")
    assert label(Rule(2, 50000, False, "percent", Decimal(5)), "inr") == "5% fee on the part of the value above ₹50,000"
