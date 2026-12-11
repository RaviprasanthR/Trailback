"""US2: decide a request, store the calculation, credit notes, changes while pending."""
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import select, update

from app.models import AuditEvent, CancellationRequest, Component, CreditNote, FxRate, Refund

PATONG_REASON = "Patong waived the ₹45,710 hotel charge after call, ref 4471"


def decide(client, rid, mode, final, reason=None):
    return client.post(f"/api/requests/{rid}/decide",
                       json={"settlement_mode": mode, "final_amount_inr": final, "override_reason": reason})


def events(session, entity_id):
    return session.scalars(select(AuditEvent).where(AuditEvent.entity_id == entity_id).order_by(AuditEvent.id)).all()


def test_cr9010_bank_transfer_with_override(client, session):
    res = decide(client, "CR-9010", "bank_transfer", "54809", PATONG_REASON)
    assert res.status_code == 200, res.text
    refund = session.get(Refund, "CR-9010")
    assert (refund.calculated_refund_inr, refund.calculated_credit_note_inr, refund.final_amount_inr) == (9099, 14176, 54809)
    assert refund.override_reason == PATONG_REASON and refund.settlement_status == "pending"
    assert refund.breakdown["totals"]["refund"] == "9099" and len(refund.breakdown["lines"]) == 9
    assert session.get(CancellationRequest, "CR-9010").status == "decided"
    inactive = session.scalars(select(Component.component_id).where(
        Component.booking_id == "PYT-26107", Component.is_active.is_(False))).all()
    assert sorted(inactive) == [f"PYT-26107-C0{n}" for n in (5, 6, 7, 8)]
    assert [e.action for e in events(session, "CR-9010")] == ["decided"]
    assert events(session, "CR-9010")[0].reason == PATONG_REASON


def test_changed_amount_needs_a_reason(client):
    res = decide(client, "CR-9010", "bank_transfer", "54809")
    assert res.status_code == 400 and "reason" in res.json()["detail"]


def test_cr9004_credit_note(client, session):
    res = decide(client, "CR-9004", "credit_note", "123002")
    assert res.status_code == 200, res.text
    refund = session.get(Refund, "CR-9004")
    assert refund.settlement_status == "settled" and refund.override_reason is None
    note = session.get(CreditNote, "CN-CR-9004")
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    expected = today.replace(year=today.year + 1, day=28 if (today.month, today.day) == (2, 29) else today.day)
    assert (note.amount_inr, note.expires_on, note.request_id) == (123002, expected, "CR-9004")
    assert {e.action for e in events(session, "CN-CR-9004")} == {"issued"}


def test_credit_note_must_be_above_zero(client):
    res = decide(client, "CR-9020", "credit_note", "0", "waive balance")
    assert res.status_code == 400


def test_final_zero_is_settled_at_once(client, session):
    assert decide(client, "CR-9020", "bank_transfer", "0", "waive the ₹690 balance").status_code == 200
    assert session.get(Refund, "CR-9020").settlement_status == "settled"


def test_unknown_mode_is_refused(client):
    assert decide(client, "CR-9001", "cash", "12996").status_code == 400


def test_no_second_decision_and_no_duplicate(client):
    assert decide(client, "CR-9001", "upi", "12996").status_code == 200
    assert decide(client, "CR-9001", "upi", "12996").status_code == 409
    assert decide(client, "CR-9005", "upi", "114656").status_code == 409


def test_decided_request_shows_the_stored_breakdown(client, session):
    decide(client, "CR-9002", "bank_transfer", "755783")
    session.execute(update(FxRate).where(FxRate.currency == "USD").values(inr_per_unit=200))
    body = client.get("/api/requests/CR-9002").json()
    assert body["decided"] and body["calculation"]["totals"]["refund"] == "755783"
    assert body["refund"]["final_amount_inr"] == "755783"


def test_change_while_pending_is_audited(client, session):
    decide(client, "CR-9010", "bank_transfer", "54809", PATONG_REASON)
    res = client.patch("/api/refunds/CR-9010", json={"settlement_mode": "upi"})
    assert res.status_code == 200, res.text
    event = events(session, "CR-9010")[-1]
    assert event.action == "changed"
    assert (event.before["settlement_mode"], event.after["settlement_mode"]) == ("bank_transfer", "upi")
    assert session.get(Refund, "CR-9010").calculated_refund_inr == 9099


def test_change_back_to_calculated_needs_no_reason_but_other_amounts_do(client):
    decide(client, "CR-9001", "upi", "12996")
    assert client.patch("/api/refunds/CR-9001", json={"final_amount_inr": "10000"}).status_code == 400
    assert client.patch("/api/refunds/CR-9001", json={"final_amount_inr": "10000",
                                                      "override_reason": "goodwill cut agreed"}).status_code == 200


def test_settled_refund_is_locked(client):
    decide(client, "CR-9004", "credit_note", "123002")
    assert client.patch("/api/refunds/CR-9004", json={"settlement_mode": "upi"}).status_code == 409


def test_second_request_on_a_booking_sees_the_first(client, session):
    """Invented case: a later request for the rest of PYT-26141 after CR-9017 (C06) was decided."""
    decide(client, "CR-9017", "bank_transfer", "44660")
    session.add(CancellationRequest(request_id="CR-T001", booking_id="PYT-26141", scope="ALL", reason="invented",
                                    requested_at=datetime(2026, 12, 16, 10, 0, tzinfo=ZoneInfo("Asia/Kolkata"))))
    session.flush()
    calc = client.get("/api/requests/CR-T001").json()["calculation"]
    c06 = next(l for l in calc["lines"] if l["component_id"] == "PYT-26141-C06")
    assert c06["status"] == "already_cancelled" and c06["cancelled_in"] == "CR-9017"
    assert calc["totals"]["paid"] == str(377120 - 44660)


def test_malformed_amount_is_a_plain_400(client):
    res = decide(client, "CR-9001", "upi", "abc")
    assert res.status_code == 400 and res.json()["detail"].startswith("Invalid input")


def test_decision_keeps_an_optional_note(client, session):
    res = client.post("/api/requests/CR-9010/decide", json={"settlement_mode": "upi", "final_amount_inr": "9099",
                                                             "note": "  Customer called from the hospital.  "})
    assert res.status_code == 200 and res.json()["note"] == "Customer called from the hospital."
    assert session.get(Refund, "CR-9010").note == "Customer called from the hospital."
    assert client.get("/api/requests/CR-9010").json()["refund"]["note"] == "Customer called from the hospital."


def test_note_can_change_while_pending_and_is_audited(client, session):
    assert decide(client, "CR-9010", "upi", "9099").status_code == 200
    res = client.patch("/api/refunds/CR-9010", json={"note": "Asked for UPI on the call"})
    assert res.status_code == 200 and res.json()["note"] == "Asked for UPI on the call"
    event = session.scalars(select(AuditEvent).where(AuditEvent.entity_id == "CR-9010",
                                                     AuditEvent.action == "changed")).one()
    assert (event.before, event.after) == ({"note": None}, {"note": "Asked for UPI on the call"})
    assert client.patch("/api/refunds/CR-9010", json={"note": "   "}).json()["note"] is None
