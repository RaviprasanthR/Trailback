"""US3: the suppliers list, adding a supplier, a supplier's versions."""
from sqlalchemy import select

from app.models import AuditEvent

from .test_policy_review import KAYAK_TEXT, new_draft


def listing(client, query=""):
    res = client.get(f"/api/suppliers{query}")
    assert res.status_code == 200, res.text
    return res.json()


def test_list_shows_every_supplier_but_pyt(client):
    d = listing(client)
    by_id = {r["supplier_id"]: r for r in d["rows"]}
    assert len(d["rows"]) == 31 and "PYT" not in by_id and d["drafts_waiting"] == 0
    assert by_id["SUP-299"]["active"] is None and by_id["SUP-299"]["draft"] is None
    assert by_id["SUP-102"]["active"]["version_no"] == 1


def test_drafts_waiting_and_filters(client):
    new_draft(client, "SUP-299", KAYAK_TEXT)
    d = listing(client)
    assert d["drafts_waiting"] == 1
    assert [r["supplier_id"] for r in listing(client, "?drafts=true")["rows"]] == ["SUP-299"]
    assert {r["service_type"] for r in listing(client, "?type=hotel")["rows"]} == {"hotel"}
    assert [r["name"] for r in listing(client, "?q=alpine")["rows"]] == ["Alpine Lodge Interlaken"]


def test_add_supplier(client, session):
    body = {"supplier_id": "SUP-900", "name": "Fjord Ferries", "service_type": "transfer", "contract_currency": "nok"}
    res = client.post("/api/suppliers", json=body)
    assert res.status_code == 200, res.text
    assert res.json()["contract_currency"] == "NOK"
    row = next(r for r in listing(client)["rows"] if r["supplier_id"] == "SUP-900")
    assert row["active"] is None and client.get("/api/suppliers/SUP-900/policies").json() == []
    assert session.scalars(select(AuditEvent.action).where(AuditEvent.entity == "supplier",
                                                           AuditEvent.entity_id == "SUP-900")).all() == ["added"]
    assert client.post("/api/suppliers", json=body).status_code == 409
    assert client.post("/api/suppliers", json={**body, "supplier_id": "SUP-901", "name": " "}).status_code == 400


def test_versions_newest_first(client):
    v1 = client.get("/api/suppliers/SUP-102/policies").json()
    client.post(f"/api/policies/{v1[0]['id']}/copy")
    versions = client.get("/api/suppliers/SUP-102/policies").json()
    assert [(v["version_no"], v["status"]) for v in versions] == [(2, "draft"), (1, "active")]
    assert "cost_usd" in versions[0]
