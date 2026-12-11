"""Suppliers and their policy versions (specs/003-supplier-policies/contracts/http-api.md)."""
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import config, extract, policies
from ..db import get_session
from ..service import Refused

router = APIRouter(prefix="/api")


@router.get("/suppliers")
def suppliers(q: str = "", type: str = "", drafts: bool = False, session: Session = Depends(get_session)):
    return policies.list_suppliers(session, q, type, drafts)


class SupplierIn(BaseModel):
    supplier_id: str
    name: str
    service_type: str
    contract_currency: str


@router.post("/suppliers")
def add_supplier(body: SupplierIn, session: Session = Depends(get_session)):
    return policies.add_supplier(session, **body.model_dump())


@router.get("/suppliers/{supplier_id}/policies")
def supplier_versions(supplier_id: str, session: Session = Depends(get_session)):
    return policies.versions(session, supplier_id)


@router.post("/suppliers/{supplier_id}/policies")
def new_policy_version(supplier_id: str, file: UploadFile | None = File(None), text: str | None = Form(None),
                       session: Session = Depends(get_session), extractor=Depends(extract.get_extractor)):
    """A plain def: FastAPI runs it in a worker thread, so the LLM call doesn't stall other requests."""
    if file is not None and file.filename:
        data = file.file.read(config.MAX_UPLOAD_BYTES + 1)
        filename = Path(file.filename.replace("\\", "/")).name  # the client's name, never a path
        source, raw = extract.read_text(filename, data), data
    else:
        source, filename, raw = text or "", "pasted.txt", None
    return policies.create_version(session, supplier_id, source, filename, raw, extractor)


@router.post("/policies/{policy_id}/copy")
def copy_policy(policy_id: int, session: Session = Depends(get_session)):
    return policies.copy_version(session, policy_id)


@router.get("/policies/{policy_id}")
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


@router.put("/policies/{policy_id}/rows")
def save_policy_rows(policy_id: int, body: RowsIn, session: Session = Depends(get_session)):
    return policies.save_rows(session, policy_id, body.cutoff_unit, [r.model_dump() for r in body.rows])


class NoteIn(BaseModel):
    reviewer_note: str | None = None


@router.patch("/policies/{policy_id}")
def set_policy_note(policy_id: int, body: NoteIn, session: Session = Depends(get_session)):
    return policies.set_note(session, policy_id, body.reviewer_note)


@router.post("/policies/{policy_id}/approve")
def approve_policy(policy_id: int, session: Session = Depends(get_session)):
    return policies.approve(session, policy_id)


class ReasonIn(BaseModel):
    reason: str | None = None


@router.post("/policies/{policy_id}/reject")
def reject_policy(policy_id: int, body: ReasonIn, session: Session = Depends(get_session)):
    return policies.reject(session, policy_id, body.reason)


@router.get("/policies/{policy_id}/file")
def policy_file(policy_id: int, session: Session = Depends(get_session)):
    path = policies.file_path(policies.get_policy(session, policy_id))
    if not path.is_file():
        raise Refused(404, "No uploaded file for this version (it was pasted or seeded).")
    return FileResponse(path, filename=path.name)
