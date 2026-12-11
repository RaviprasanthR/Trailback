"""US3: refunds queue tabs and marking cash refunds settled."""
import pytest
from sqlalchemy import select

from app.models import AuditEvent, Refund
from .test_decide import PATONG_REASON, decide


@pytest.fixture
def decided(client):
    assert decide(client, "CR-9010", "bank_transfer", "54809", PATONG_REASON).status_code == 200
    assert decide(client, "CR-9007", "upi", "-87434").status_code == 200
    assert decide(client, "CR-9004", "credit_note", "123002").status_code == 200


def tab(client, name):
    res = client.get(f"/api/refunds?tab={name}")
    assert res.status_code == 200, res.text
    return res.json()


def ids(t):
    return [r["request_id"] for r in t["rows"]]


def test_tabs(client, decided):
    to_pay = tab(client, "to_pay")
    assert (ids(to_pay), to_pay["count"], to_pay["total"]) == (["CR-9010"], 1, "54809")
    row = to_pay["rows"][0]
    assert (row["customer"], row["mode"], row["amount"], row["days_since_decided"]) == ("Customer 7", "bank_transfer", "54809", 0)
    to_collect = tab(client, "to_collect")
    assert (ids(to_collect), to_collect["total"]) == (["CR-9007"], "-87434")
    notes = tab(client, "credit_notes")
    assert ids(notes) == ["CR-9004"] and notes["rows"][0]["amount"] == "123002" and notes["rows"][0]["expires_on"]
    assert ids(tab(client, "settled")) == ["CR-9004"]


def test_unknown_tab(client):
    assert client.get("/api/refunds?tab=everything").status_code == 400


def settle(client, rid, ref):
    return client.post(f"/api/refunds/{rid}/settle", json={"settlement_ref": ref})


def test_settle(client, session, decided):
    assert settle(client, "CR-9010", "  ").status_code == 400
    assert settle(client, "CR-9004", "N/A").status_code == 400  # credit notes are not paid out
    res = settle(client, "CR-9010", "UTR 99812")
    assert res.status_code == 200, res.text
    refund = session.get(Refund, "CR-9010")
    assert (refund.settlement_status, refund.settlement_ref, refund.settled_at is not None) == ("settled", "UTR 99812", True)
    event = session.scalars(select(AuditEvent).where(AuditEvent.entity_id == "CR-9010").order_by(AuditEvent.id.desc())).first()
    assert event.action == "settled" and event.after["settlement_ref"] == "UTR 99812"
    assert ids(tab(client, "settled")) == ["CR-9004", "CR-9010"] and ids(tab(client, "to_pay")) == []
    assert settle(client, "CR-9010", "UTR 99812").status_code == 409


def test_list_shows_the_final_amount_once_decided(client, decided):
    row = next(r for r in client.get("/api/requests").json() if r["request_id"] == "CR-9010")
    assert (row["status"], row["amount"], row["settlement_status"]) == ("decided", "54809", "pending")
