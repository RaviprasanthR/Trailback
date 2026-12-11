"""US1: every request listed and priced; amounts equal the spec 001 golden table."""
import csv
import io

import pytest

from test_golden import GOLDEN

OPEN = [c for c in GOLDEN if c.startswith("CR-") and c != "CR-9005"]


@pytest.fixture
def listed(client):
    return {r["request_id"]: r for r in client.get("/api/requests").json()}


def test_list_has_every_request(listed):
    assert len(listed) == 21
    assert [r for r, row in listed.items() if row["status"] != "open"] == ["CR-9005"]


@pytest.mark.parametrize("case_id", OPEN)
def test_open_amount_is_the_golden_refund(listed, case_id):
    assert listed[case_id]["amount"] == str(GOLDEN[case_id][-1])


def test_duplicate_has_no_calculation(client, listed):
    assert listed["CR-9005"]["amount"] is None and "duplicate" in listed["CR-9005"]["flags"]
    body = client.get("/api/requests/CR-9005").json()
    assert body["status"] == "duplicate" and body["duplicate_of"] == "CR-9004"
    assert body["calculation"] is None


def test_cr9002_working_and_refund(client):
    calc = client.get("/api/requests/CR-9002").json()["calculation"]
    flight = next(l for l in calc["lines"] if l["supplier_id"] == "SUP-403")
    assert flight["working"].startswith("USD 150 × 4 passengers = USD 600 @ 91.4737 (2026-12-01)")
    assert calc["totals"]["refund"] == "755783"
    assert calc["totals"]["pyt_fee_working"].startswith("1% of ₹7,12,840 + 3% of ₹1,00,000 + 5% of ₹1,00,000")
    assert flight["timezone"] and flight["starts_at"] and flight["rules"]


def test_flags(listed):
    assert "balance_due" in listed["CR-9020"]["flags"]
    assert "no_policy" in listed["CR-9014"]["flags"]
    assert listed["CR-9020"]["amount"] == "-690"


def test_csv_export(client):
    res = client.get("/api/requests.csv")
    assert res.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(res.text)))
    assert rows[0][:3] == ["request_id", "booking_id", "customer"] and len(rows) == 22


def test_unknown_request_is_404(client):
    res = client.get("/api/requests/CR-0000")
    assert res.status_code == 404 and res.json()["detail"]


# ---- US4: reason category, context ----

@pytest.mark.parametrize("rid, category", [
    ("CR-9008", "medical"), ("CR-9018", "medical"), ("CR-9019", "medical"), ("CR-9020", "medical"),
    ("CR-9010", "bereavement"), ("CR-9006", "work"), ("CR-9014", "family_event"),
    ("CR-9013", "better_deal"), ("CR-9007", "change_of_plans"), ("CR-9004", "personal"),
])
def test_reason_category_from_keywords(client, rid, category):
    assert client.get(f"/api/requests/{rid}").json()["reason_category"] == category


def test_possible_genuine_flag(listed):
    assert "possible_genuine" in listed["CR-9008"]["flags"] and "possible_genuine" in listed["CR-9010"]["flags"]
    assert "possible_genuine" not in listed["CR-9013"]["flags"]


def test_category_saved_on_first_view_and_edit_audited(client, session):
    from app.models import AuditEvent, CancellationRequest
    client.get("/api/requests/CR-9007")
    assert session.get(CancellationRequest, "CR-9007").reason_category == "change_of_plans"
    res = client.patch("/api/requests/CR-9007/category", json={"reason_category": "medical"})
    assert res.status_code == 200 and res.json()["reason_category"] == "medical"
    event = session.query(AuditEvent).filter_by(entity_id="CR-9007", action="category_changed").one()
    assert (event.before, event.after) == ({"reason_category": "change_of_plans"}, {"reason_category": "medical"})
    assert client.patch("/api/requests/CR-9007/category", json={"reason_category": "boredom"}).status_code == 400


def test_personal_reasons_are_not_flagged_genuine(listed):
    assert "possible_genuine" not in listed["CR-9004"]["flags"]


def test_case_note_saved_audited_and_cleared(client, session):
    from app.models import AuditEvent
    assert client.get("/api/requests/CR-9007").json()["case_note"] is None
    res = client.patch("/api/requests/CR-9007/note", json={"note": "  Customer's father is unwell; call back Monday.  "})
    assert res.status_code == 200 and res.json()["case_note"] == "Customer's father is unwell; call back Monday."
    event = session.query(AuditEvent).filter_by(entity_id="CR-9007", action="note_changed").one()
    assert (event.before, event.after) == ({"case_note": None}, {"case_note": "Customer's father is unwell; call back Monday."})
    assert client.patch("/api/requests/CR-9007/note", json={"note": "   "}).json()["case_note"] is None
    assert session.query(AuditEvent).filter_by(entity_id="CR-9007", action="note_changed").count() == 2


def test_context(client):
    ctx = client.get("/api/requests/CR-9010").json()["context"]
    assert ctx["mid_trip"] is True and ctx["has_insurance"] is True and ctx["non_refundable_inr"] == "88384"
    assert client.get("/api/requests/CR-9004").json()["context"]["mid_trip"] is False


def test_csv_export_with_no_requests(client, monkeypatch):
    from app import service
    monkeypatch.setattr(service, "list_requests", lambda session: [])
    res = client.get("/api/requests.csv")
    assert res.status_code == 200 and res.text == ""
