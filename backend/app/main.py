"""HTTP API (specs/002-requests-refunds/contracts/http-api.md). Run: uvicorn app.main:app --reload"""
import csv
import io
from decimal import Decimal

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from . import config, service
from .db import get_session
from .service import Refused

app = FastAPI(title="Trailback")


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
