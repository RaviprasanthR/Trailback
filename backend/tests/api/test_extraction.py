"""US2: rows drafted by the LLM (a fake OpenAI client here: no network), file reading, fallbacks."""
import io
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.extract import Extraction, OpenAIExtractor, get_extractor, to_rows
from app.models import AuditEvent
from app.seed import policy_texts

SUP102 = policy_texts()["SUP-102"]
# numbers as the policy writes them ("7 days", "50%"); our code converts units and refunds
SUP102_ANSWER = {"rows": [
    {"cutoff": 7, "cutoff_unit": "days", "includes_cutoff": False, "charge_type": "percent", "percent": 0,
     "percent_of": "charge", "fee_amount": None,
     "fee_currency": None, "fee_unit": None, "source_quote": "Cancellations more than 7 days prior to arrival: no charge.",
     "flag": None},
    {"cutoff": 3, "cutoff_unit": "days", "includes_cutoff": True, "charge_type": "percent", "percent": 50,
     "percent_of": "charge", "fee_amount": None,
     "fee_currency": None, "fee_unit": None,
     "source_quote": "Cancellations between 7 and 3 days prior to arrival: 50% of the booking value.", "flag": None},
    {"cutoff": 0, "cutoff_unit": "days", "includes_cutoff": True, "charge_type": "percent", "percent": 100,
     "percent_of": "charge", "fee_amount": None,
     "fee_currency": None, "fee_unit": None,
     "source_quote": "Cancellations less than 3 days prior to arrival, or no-show: 100% of the booking value.", "flag": None},
]}


def reply(answer=None, refusal=None, tokens=(1000, 200)):
    parsed = Extraction.model_validate(answer) if answer else None
    message = SimpleNamespace(parsed=parsed, refusal=refusal)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)],
                           usage=SimpleNamespace(prompt_tokens=tokens[0], completion_tokens=tokens[1]))


class FakeClient:
    """Stands in for openai.OpenAI: each call takes the next scripted reply (or raises it)."""
    def __init__(self, *script):
        self.script, self.calls = list(script), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(parse=self.parse))

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


@pytest.fixture
def use(client):
    from app.main import app

    def install(fake):
        app.dependency_overrides[get_extractor] = lambda: OpenAIExtractor(fake, "gpt-4.1-mini")
        return fake
    return install


def new_version(client, supplier="SUP-102", text=SUP102, **files):
    res = client.post(f"/api/suppliers/{supplier}/policies", **({"files": files} if files else {"data": {"text": text}}))
    return res


def extracted(session, pid):
    return session.scalars(select(AuditEvent).where(AuditEvent.entity_id == str(pid),
                                                    AuditEvent.action == "extracted")).one().after


def test_rows_drafted_and_call_recorded(client, session, use):
    fake = use(FakeClient(reply(SUP102_ANSWER)))
    res = new_version(client)
    assert res.status_code == 200, res.text
    d = res.json()
    assert [r["cutoff"] for r in d["rows"]] == [604800, 259200, 0] and d["cutoff_unit"] == "seconds"
    assert d["checks"]["ok"], d["checks"]
    event = extracted(session, d["id"])
    assert (event["outcome"], event["model"], event["attempts"]) == ("ok", "gpt-4.1-mini", 1)
    assert event["prompt_version"] == "extract_supplier_policy.v3"
    assert (event["input_tokens"], event["output_tokens"]) == (1000, 200)
    call = fake.calls[0]
    assert call["temperature"] == 0 and call["response_format"] is Extraction
    sent = " ".join(m["content"] for m in call["messages"])
    assert "<policy_text>" in sent and SUP102.strip()[:40] in sent and "hotel" in sent and "THB" in sent
    assert "PYT-" not in sent and "Customer" not in sent  # policy text only (constitution I)


def test_invalid_answer_gets_one_retry(client, session, use):
    fake = use(FakeClient(reply(refusal="cannot comply"), reply(SUP102_ANSWER)))
    d = new_version(client).json()
    assert len(d["rows"]) == 3 and extracted(session, d["id"])["attempts"] == 2
    assert "cannot comply" in fake.calls[1]["messages"][-1]["content"]  # the error is fed back


def test_two_invalid_answers_leave_an_empty_draft(client, session, use):
    use(FakeClient(reply(refusal="no"), reply(refusal="still no")))
    d = new_version(client).json()
    event = extracted(session, d["id"])
    assert d["rows"] == [] and d["status"] == "draft" and event["outcome"] == "failed" and "still no" in event["error"]


def test_api_errors_leave_an_empty_draft(client, session, use):
    use(FakeClient(TimeoutError("timed out"), TimeoutError("timed out again")))
    d = new_version(client).json()
    assert d["rows"] == [] and extracted(session, d["id"])["outcome"] == "failed"


def test_no_llm_configured(client, session):
    d = new_version(client).json()
    assert d["rows"] == [] and extracted(session, d["id"]) == {"outcome": "skipped",
                                                               "error": "LLM not configured: enter the rows by hand."}


def test_fee_currency_other_than_contract_is_flagged(client, use):
    text = policy_texts()["SUP-403"]
    quote = next(line.strip() for line in text.splitlines() if "USD" in line)
    use(FakeClient(reply({"rows": [
        {"cutoff": 0, "cutoff_unit": "hours", "includes_cutoff": True, "charge_type": "fixed", "percent": None,
         "percent_of": None, "fee_amount": 150,
         "fee_currency": "USD", "fee_unit": "per_passenger", "source_quote": quote, "flag": None}]})))
    d = new_version(client, "SUP-403", text).json()
    assert "differs from contract currency INR" in d["rows"][0]["flag"]
    assert "flags need a reviewer note" in [f["message"] for f in d["checks"]["failures"]]


def docx_bytes(text):
    import docx
    doc = docx.Document()
    for line in text.splitlines():
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def pdf_bytes(text):
    """A one-page PDF with a text layer (empty text: like a scan, nothing to read)."""
    stream = f"BT /F1 12 Tf 10 50 Td ({text}) Tj ET".encode() if text else b""
    objs = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
            b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 600 100]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
            b"<</Length %d>>stream\n" % len(stream) + stream + b"\nendstream",
            b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj" % i + body + b"endobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1) + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (len(objs) + 1, xref)


@pytest.mark.parametrize("name, data", [
    ("policy.txt", "﻿Free cancellation up to 24 hours before.".encode()),
    ("policy.md", b"# Terms\n\nFree cancellation up to 24 hours before."),
    ("policy.docx", docx_bytes("Free cancellation up to 24 hours before.")),
    ("policy.pdf", pdf_bytes("Free cancellation up to 24 hours before.")),
])
def test_uploads_are_read(client, name, data):
    res = new_version(client, "SUP-299", file=(name, data))
    assert res.status_code == 200, res.text
    d = res.json()
    assert "Free cancellation up to 24 hours before." in d["source_text"] and not d["source_text"].startswith("﻿")
    assert d["source_filename"] == name and d["has_file"]
    assert client.get(f"/api/policies/{d['id']}/file").content == data


@pytest.mark.parametrize("name, data, message", [
    ("scan.pdf", pdf_bytes(""), "no readable text"),
    ("rates.xlsx", b"PK\x03\x04", "PDF, DOCX, TXT or MD"),
    ("big.txt", b"a" * (2 * 1024 * 1024 + 1), "2 MB"),
])
def test_bad_uploads_are_refused(client, name, data, message):
    res = new_version(client, "SUP-299", file=(name, data))
    assert res.status_code == 400 and message in res.json()["detail"]


def row(cutoff, unit, percent=None, of="charge", **kw):
    return {"cutoff": cutoff, "cutoff_unit": unit, "includes_cutoff": True, "charge_type": "percent",
            "percent": percent, "percent_of": of, "fee_amount": None, "fee_currency": None, "fee_unit": None,
            "source_quote": "q", "flag": None, **kw}


def test_code_does_the_arithmetic():
    """The model copies numbers as written; days and hours become seconds and a refund % becomes a charge % here."""
    unit, rows = to_rows(Extraction.model_validate({"rows": [
        row(2, "days", 100, "refund"), row(36, "hours", 50, "refund"), row(0, "hours", 0, "refund")]}))
    assert unit == "seconds"
    assert [(r["cutoff"], r["charge_percent"]) for r in rows] == [(172800, 0), (129600, 50), (0, 100)]
    unit, rows = to_rows(Extraction.model_validate({"rows": [row(1, "calendar_days", 0), row(0, "calendar_days", 100)]}))
    assert unit == "calendar_days" and [r["cutoff"] for r in rows] == [1, 0]


def test_mixed_units_get_a_retry(client, session, use):
    mixed = {"rows": [row(2, "calendar_days", 0), row(48, "hours", 50), row(0, "hours", 100)]}
    fake = use(FakeClient(reply(mixed), reply(SUP102_ANSWER)))
    d = new_version(client).json()
    assert len(fake.calls) == 2 and "mix" in fake.calls[1]["messages"][-1]["content"]
    assert [r["cutoff"] for r in d["rows"]] == [604800, 259200, 0]


def test_reasoning_models_get_no_temperature(client, use):
    from app.main import app
    fake = FakeClient(reply(SUP102_ANSWER))
    app.dependency_overrides[get_extractor] = lambda: OpenAIExtractor(fake, "gpt-6-luna")
    new_version(client)
    assert "temperature" not in fake.calls[0]


def test_cutoff_units_by_policy_kind():
    """A lone cutoff-0 row has no real unit: elapsed time for a supplier, rupees for PYT; rupees never on a supplier."""
    only_zero = Extraction.model_validate({"rows": [row(0, "inr", 100)]})
    assert to_rows(only_zero)[0] == "seconds" and to_rows(only_zero, is_pyt=True)[0] == "inr"
    with pytest.raises(ValueError, match="rupee"):
        to_rows(Extraction.model_validate({"rows": [row(50000, "inr", 1), row(0, "inr", 2)]}))


def test_upload_name_cannot_leave_the_storage_folder(client, tmp_path):
    res = new_version(client, "SUP-299", file=("../../escape.txt", b"Free cancellation up to 24 hours before."))
    assert res.status_code == 200, res.text
    d = res.json()
    assert d["source_filename"] == "escape.txt" and d["has_file"]
    assert not (tmp_path.parent / "escape.txt").exists() and not (tmp_path / "escape.txt").exists()


def test_extraction_does_not_block_other_requests():
    import inspect
    from app.routes.policies import new_policy_version
    assert not inspect.iscoroutinefunction(new_policy_version)  # a plain def runs in FastAPI's thread pool


def test_failed_draft_leaves_no_file(client, tmp_path, use):
    use(FakeClient(RuntimeError("unexpected")))
    with pytest.raises(RuntimeError):
        new_version(client, "SUP-299", file=("policy.txt", b"Free cancellation up to 24 hours before."))
    assert not any(p.is_file() for p in tmp_path.rglob("*"))


def test_copied_version_keeps_the_file(client, session):
    from app.models import SupplierPolicy
    d = new_version(client, "SUP-299", file=("policy.txt", b"Free cancellation up to 24 hours before.")).json()
    session.get(SupplierPolicy, d["id"]).status = "inactive"
    session.flush()
    copy = client.post(f"/api/policies/{d['id']}/copy").json()
    assert copy["has_file"] and client.get(f"/api/policies/{copy['id']}/file").content.startswith(b"Free")


@pytest.mark.parametrize("name", ["..", "."])
def test_dot_file_names_are_refused(client, name):
    res = new_version(client, "SUP-299", file=(name, b"Free cancellation up to 24 hours before."))
    assert res.status_code == 400  # refused by the file type check, before anything is saved


def test_failed_commit_removes_the_saved_file(client, tmp_path, monkeypatch):
    from app import policies

    def fail(session):
        raise RuntimeError("commit failed")
    monkeypatch.setattr(policies, "commit", fail)
    with pytest.raises(RuntimeError):
        new_version(client, "SUP-299", file=("policy.txt", b"Free cancellation up to 24 hours before."))
    assert not any(p.is_file() for p in tmp_path.rglob("*"))
