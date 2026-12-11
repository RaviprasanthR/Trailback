"""HTTP API (specs/002-requests-refunds/contracts/http-api.md). Run: uvicorn app.main:app --reload"""
import csv
import io
from decimal import Decimal
from secrets import compare_digest

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import config, extract, policies, service
from .db import get_session
from .service import Refused



def require_login(cred: HTTPBasicCredentials = Depends(HTTPBasic())) -> None:
    if not (config.USER and config.PASSWORD):
        raise HTTPException(503, "Login is not set up: set TRAILBACK_USER and TRAILBACK_PASSWORD.")
    # both compared, in constant time, so a wrong name and a wrong password look the same
    name_ok = compare_digest(cred.username.encode(), config.USER.encode())
    if not (compare_digest(cred.password.encode(), config.PASSWORD.encode()) and name_ok):
        raise HTTPException(401, "Wrong user name or password.", headers={"WWW-Authenticate": "Basic"})


app = FastAPI(title="Trailback", dependencies=[Depends(require_login)])


@app.exception_handler(Refused)
def refused(_: Request, exc: Refused):
    return JSONResponse({"detail": exc.message}, status_code=exc.status)


@app.exception_handler(RequestValidationError)
def invalid(_: Request, exc: RequestValidationError):
    problems = "; ".join(f"{e['loc'][-1]}: {e['msg']}" for e in exc.errors())
    return JSONResponse({"detail": f"Invalid input ({problems})."}, status_code=400)


@app.get("/api/config")
def get_config():
    return {"user": config.USER}


@app.get("/api/requests")
def list_requests(session: Session = Depends(get_session)):
    return service.list_requests(session)


@app.get("/api/requests.csv")
def export_requests(session: Session = Depends(get_session)):
    rows = service.list_requests(session)
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows({**r, "flags": ";".join(r["flags"])} for r in rows)
    return Response(out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=requests.csv"})


@app.get("/api/requests/{request_id}")
def get_request(request_id: str, session: Session = Depends(get_session)):
    return service.request_detail(session, request_id)


class Decision(BaseModel):
    settlement_mode: str
    final_amount_inr: Decimal
    override_reason: str | None = None


class RefundChange(BaseModel):
    settlement_mode: str | None = None
    final_amount_inr: Decimal | None = None
    override_reason: str | None = None


@app.post("/api/requests/{request_id}/decide")
def decide(request_id: str, body: Decision, session: Session = Depends(get_session)):
    return service.decide(session, request_id, body.settlement_mode, body.final_amount_inr, body.override_reason)


@app.patch("/api/refunds/{request_id}")
def change_refund(request_id: str, body: RefundChange, session: Session = Depends(get_session)):
    return service.update_refund(session, request_id, body.model_dump(exclude_unset=True))


class Settlement(BaseModel):
    settlement_ref: str | None = None


@app.get("/api/refunds")
def refunds(tab: str = "to_pay", session: Session = Depends(get_session)):
    return service.refunds_tab(session, tab)


@app.post("/api/refunds/{request_id}/settle")
def settle(request_id: str, body: Settlement, session: Session = Depends(get_session)):
    return service.settle(session, request_id, body.settlement_ref)


class Category(BaseModel):
    reason_category: str


@app.patch("/api/requests/{request_id}/category")
def change_category(request_id: str, body: Category, session: Session = Depends(get_session)):
    return service.set_category(session, request_id, body.reason_category)


# ---- supplier and PYT policies (feature 003) ----

@app.get("/api/suppliers")
def suppliers(q: str = "", type: str = "", drafts: bool = False, session: Session = Depends(get_session)):
    return policies.list_suppliers(session, q, type, drafts)


class SupplierIn(BaseModel):
    supplier_id: str
    name: str
    service_type: str
    contract_currency: str


@app.post("/api/suppliers")
def add_supplier(body: SupplierIn, session: Session = Depends(get_session)):
    return policies.add_supplier(session, **body.model_dump())


@app.get("/api/suppliers/{supplier_id}/policies")
def supplier_versions(supplier_id: str, session: Session = Depends(get_session)):
    return policies.versions(session, supplier_id)


@app.post("/api/suppliers/{supplier_id}/policies")
async def new_policy_version(supplier_id: str, file: UploadFile | None = File(None), text: str | None = Form(None),
                             session: Session = Depends(get_session), extractor=Depends(extract.get_extractor)):
    if file is not None and file.filename:
        data = await file.read(config.MAX_UPLOAD_BYTES + 1)
        source, filename, raw = extract.read_text(file.filename, data), file.filename, data
    else:
        source, filename, raw = text or "", "pasted.txt", None
    return policies.create_version(session, supplier_id, source, filename, raw, extractor)


@app.post("/api/policies/{policy_id}/copy")
def copy_policy(policy_id: int, session: Session = Depends(get_session)):
    return policies.copy_version(session, policy_id)


@app.get("/api/policies/{policy_id}")
def get_policy(policy_id: int, session: Session = Depends(get_session)):
    return policies.policy_detail(session, policy_id)


class RowIn(BaseModel):
    cutoff: int
    includes_cutoff: bool = False
    charge_type: str
    charge_percent: Decimal | None = None
    fee_amount: Decimal | None = None
    fee_currency: str | None = None
    fee_unit: str | None = None
    source_quote: str = ""
    flag: str | None = None


class RowsIn(BaseModel):
    cutoff_unit: str
    rows: list[RowIn]


@app.put("/api/policies/{policy_id}/rows")
def save_policy_rows(policy_id: int, body: RowsIn, session: Session = Depends(get_session)):
    return policies.save_rows(session, policy_id, body.cutoff_unit, [r.model_dump() for r in body.rows])


class NoteIn(BaseModel):
    reviewer_note: str | None = None


@app.patch("/api/policies/{policy_id}")
def set_policy_note(policy_id: int, body: NoteIn, session: Session = Depends(get_session)):
    return policies.set_note(session, policy_id, body.reviewer_note)


@app.post("/api/policies/{policy_id}/approve")
def approve_policy(policy_id: int, session: Session = Depends(get_session)):
    return policies.approve(session, policy_id)


class ReasonIn(BaseModel):
    reason: str | None = None


@app.post("/api/policies/{policy_id}/reject")
def reject_policy(policy_id: int, body: ReasonIn, session: Session = Depends(get_session)):
    return policies.reject(session, policy_id, body.reason)


@app.get("/api/policies/{policy_id}/file")
def policy_file(policy_id: int, session: Session = Depends(get_session)):
    path = policies.file_path(policies.get_policy(session, policy_id))
    if not path.is_file():
        raise Refused(404, "No uploaded file for this version (it was pasted or seeded).")
    return FileResponse(path, filename=path.name)
