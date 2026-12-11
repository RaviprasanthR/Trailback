"""Every /api route needs the one user's name and password (HTTP Basic, from the environment)."""
from fastapi.testclient import TestClient

from app import config
from app.main import app


def test_login_required(client):
    anon = TestClient(app)
    res = anon.get("/api/requests")
    assert res.status_code == 401 and res.headers["www-authenticate"] == "Basic"
    assert anon.get("/api/requests", auth=("agent", "wrong")).status_code == 401
    assert anon.get("/api/requests", auth=("other", "secret")).status_code == 401
    assert client.get("/api/requests").status_code == 200  # the fixture logs in as agent / secret


def test_no_password_set_refuses_everyone(client, monkeypatch):
    monkeypatch.setattr(config, "PASSWORD", None)
    res = client.get("/api/requests")
    assert res.status_code == 503 and "TRAILBACK_PASSWORD" in res.json()["detail"]


def test_actor_is_the_login_name(client):
    assert client.get("/api/config").json() == {"user": "agent"}
