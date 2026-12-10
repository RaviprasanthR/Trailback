"""The engine stays pure, deterministic and fast (FR-002, SC-005, SC-007)."""
import ast
import time
from pathlib import Path

from conftest import cases, fx, pyt
from engine import price_request

ENGINE = Path(__file__).resolve().parents[1] / "engine"
FORBIDDEN = {"fastapi", "sqlalchemy", "psycopg", "psycopg2", "openai", "requests", "httpx", "socket", "urllib"}


def test_engine_imports_no_web_db_or_network_modules():
    for f in ENGINE.glob("*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            assert not {n.split(".")[0] for n in names} & FORBIDDEN, f.name


def test_same_inputs_same_result():
    request, booking = cases()["CR-9002"]
    assert price_request(request, booking, pyt(), fx()) == price_request(request, booking, pyt(), fx())


def test_all_cases_price_in_under_a_second():
    started = time.perf_counter()
    for request, booking in cases().values():
        price_request(request, booking, pyt(), fx())
    assert time.perf_counter() - started < 1.0
