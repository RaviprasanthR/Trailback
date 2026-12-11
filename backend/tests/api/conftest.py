"""API tests run against a real Postgres (trailback_test): seeded once, each test rolled back."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import config
from app.db import Base, get_session
from app.seed import seed


@pytest.fixture(scope="session")
def db_engine():
    engine = create_engine(config.TEST_DATABASE_URL)
    try:
        engine.connect().close()
    except OperationalError:
        pytest.skip("test database unreachable: run `docker compose up -d db`")
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with Session(engine) as s:
        seed(s)
        s.commit()
    return engine


@pytest.fixture
def session(db_engine):
    conn = db_engine.connect()
    outer = conn.begin()
    s = Session(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)
    yield s
    s.close()
    outer.rollback()
    conn.close()


@pytest.fixture
def client(session, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STORAGE_DIR", str(tmp_path))  # uploads stay out of the real storage dir
    monkeypatch.setattr(config, "USER", "agent")
    monkeypatch.setattr(config, "PASSWORD", "secret")
    from app.extract import get_extractor
    from app.main import app
    app.dependency_overrides[get_session] = lambda: session
    app.dependency_overrides[get_extractor] = lambda: None  # never the network; extraction tests swap in fakes
    test_client = TestClient(app)
    test_client.auth = ("agent", "secret")
    yield test_client
    app.dependency_overrides.clear()
