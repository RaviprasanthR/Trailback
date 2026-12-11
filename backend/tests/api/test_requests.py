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


def test_no_category_or_genuine_flag(client, listed):
    body = client.get("/api/requests/CR-9008").json()
    assert "reason_category" not in body and "context" not in body
    assert all("possible_genuine" not in r["flags"] for r in listed.values())


def test_csv_export_with_no_requests(client, monkeypatch):
    from app import service
    monkeypatch.setattr(service, "list_requests", lambda session: [])
    res = client.get("/api/requests.csv")
    assert res.status_code == 200 and res.text == ""
