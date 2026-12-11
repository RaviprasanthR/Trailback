"""Cancellation requests and refunds (specs/002-requests-refunds/contracts/http-api.md)."""
import csv
import io
from decimal import Decimal

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import config, service
from ..db import get_session

router = APIRouter(prefix="/api")


@router.get("/config")
def get_config():
    return {"user": config.USER}


@router.get("/requests")
def list_requests(session: Session = Depends(get_session)):
    return service.list_requests(session)


@router.get("/requests.csv")
def export_requests(session: Session = Depends(get_session)):
    rows = service.list_requests(session)
    if not rows:
        return Response("", media_type="text/csv",
                        headers={"Content-Disposition": "attachment; filename=requests.csv"})
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows({**r, "flags": ";".join(r["flags"])} for r in rows)
    return Response(out.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=requests.csv"})


@router.get("/requests/{request_id}")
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


@router.post("/requests/{request_id}/decide")
def decide(request_id: str, body: Decision, session: Session = Depends(get_session)):
    return service.decide(session, request_id, body.settlement_mode, body.final_amount_inr, body.override_reason)


@router.patch("/refunds/{request_id}")
def change_refund(request_id: str, body: RefundChange, session: Session = Depends(get_session)):
    return service.update_refund(session, request_id, body.model_dump(exclude_unset=True))


class Settlement(BaseModel):
    settlement_ref: str | None = None


@router.get("/refunds")
def refunds(tab: str = "to_pay", session: Session = Depends(get_session)):
    return service.refunds_tab(session, tab)


@router.post("/refunds/{request_id}/settle")
def settle(request_id: str, body: Settlement, session: Session = Depends(get_session)):
    return service.settle(session, request_id, body.settlement_ref)


class Category(BaseModel):
    reason_category: str


class Note(BaseModel):
    note: str = Field(max_length=2000)


@router.patch("/requests/{request_id}/note")
def change_note(request_id: str, body: Note, session: Session = Depends(get_session)):
    return service.set_note(session, request_id, body.note)


@router.patch("/requests/{request_id}/category")
def change_category(request_id: str, body: Category, session: Session = Depends(get_session)):
    return service.set_category(session, request_id, body.reason_category)
