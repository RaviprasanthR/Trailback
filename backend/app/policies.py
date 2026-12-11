"""Supplier and PYT policy versions: draft, review, approve, reject (design doc Part B, Part C)."""
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from engine import check_policy
from engine.pricing import inr, num

from . import config
from .models import AuditEvent, Component, FxRate, PolicyRule, Supplier, SupplierPolicy
from .service import Refused, audit, commit, to_json, to_policy

PYT = "PYT"
IST = ZoneInfo("Asia/Kolkata")
CHARGE_TYPES = ("percent", "fixed", "unknown")
FEE_UNITS = ("per_item", "per_passenger")
ROW_FIELDS = ("cutoff", "includes_cutoff", "charge_type", "charge_percent", "fee_amount", "fee_currency", "fee_unit",
              "source_quote", "flag")


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def get_policy(session: Session, policy_id: int, lock: bool = False) -> SupplierPolicy:
    q = select(SupplierPolicy).where(SupplierPolicy.id == policy_id)
    p = session.scalar(q.with_for_update() if lock else q)
    if p is None:
        raise Refused(404, f"No policy version {policy_id}.")
    return p


def get_supplier(session: Session, supplier_id: str) -> Supplier:
    s = session.get(Supplier, supplier_id)
    if s is None:
        raise Refused(404, f"No supplier {supplier_id}.")
    return s


def draft_only(p: SupplierPolicy) -> None:
    if p.status != "draft":
        raise Refused(409, f"Version {p.version_no} is {p.status}; only a draft can change. Edit it as a new version.")


def no_other_draft(session: Session, supplier_id: str) -> None:
    draft = session.scalar(select(SupplierPolicy).where(SupplierPolicy.supplier_id == supplier_id,
                                                        SupplierPolicy.status == "draft"))
    if draft is not None:
        raise Refused(409, f"{supplier_id} already has a draft (v{draft.version_no}, id {draft.id}); review it first.")


def rows_json(p: SupplierPolicy) -> list[dict]:
    return to_json([{f: getattr(r, f) for f in ("seq", *ROW_FIELDS)} for r in p.rules])


# ---- checks and what the review screen shows ----

def run_checks(session: Session, p: SupplierPolicy):
    currency = None if p.supplier_id == PYT else get_supplier(session, p.supplier_id).contract_currency
    fx = set(session.scalars(select(FxRate.currency).distinct()))
    return check_policy(to_policy(p), p.source_text, currency, fx)


START = {"hotel": "check-in", "flight": "departure"}


def span(cutoff: int, unit: str) -> str:
    if unit == "calendar_days":
        return f"{cutoff} calendar day{'s' if cutoff != 1 else ''}"
    h = Decimal(cutoff) / 3600
    return f"{num(h)} hour{'s' if h != 1 else ''}"


def label(rule, unit: str, prev=None, service_type: str = "", last: bool = False) -> str:
    """The row as a plain sentence; supplier rows give the full range, the upper end taken from the row above."""
    if rule.charge_type == "unknown":
        charge = "charge not set"
    elif rule.charge_type == "percent" and rule.charge_percent is not None:
        p = rule.charge_percent
        charge = "free" if p == 0 else "full charge (100%)" if p == 100 else f"{num(p)}% charge"
    elif rule.fee_amount and rule.fee_currency and rule.fee_unit:
        charge = f"{rule.fee_currency} {num(rule.fee_amount)} {rule.fee_unit.replace('_', ' ')}"
    else:  # the checks say what is missing
        charge = "charge incomplete"
    if unit == "inr":
        fee = f"{num(rule.charge_percent)}% fee" if rule.charge_type == "percent" and rule.charge_percent is not None else charge
        return f"{fee} on the part of the value above {inr(Decimal(rule.cutoff))}"
    start = START.get(service_type, "the start")
    lo = None if rule.cutoff == 0 else span(rule.cutoff, unit)
    hi = None if prev is None else span(prev.cutoff, unit)
    if lo and hi:
        when = (f"between {lo} ({'included' if rule.includes_cutoff else 'not included'}) and "
                f"{hi} ({'not included' if prev.includes_cutoff else 'included'}) before {start}")
    elif lo:
        when = f"{lo} or more before {start}" if rule.includes_cutoff else f"more than {lo} before {start}"
    elif hi:
        when = f"less than {hi} before {start}" if prev.includes_cutoff else f"{hi} or less before {start}"
    else:
        when = f"any time before {start}"
    text = f"Cancelled {when}: {charge}"
    if last and rule.cutoff:  # the time below the last row is charged in full
        rest = f"Less than {span(rule.cutoff, unit)}" if rule.includes_cutoff else f"{span(rule.cutoff, unit)} or less"
        text += f". {rest} before {start}: full charge (100%)"
    return text


def detail(session: Session, p: SupplierPolicy) -> dict:
    result = run_checks(session, p)
    text = norm(p.source_text)
    engine_rules = {r.seq: r for r in to_policy(p).rules}
    supplier = get_supplier(session, p.supplier_id)
    events = session.scalars(select(AuditEvent).where(AuditEvent.entity == "policy",
                                                      AuditEvent.entity_id == str(p.id)).order_by(AuditEvent.id)).all()
    extraction = next((e.after for e in reversed(events) if e.action == "extracted"), None)
    rows = rows_json(p)
    for row in rows:
        row["label"] = label(engine_rules[row["seq"]], p.cutoff_unit, engine_rules.get(row["seq"] - 1),
                             supplier.service_type, last=row["seq"] == len(rows))
        row["quote_found"] = bool(norm(row["source_quote"])) and norm(row["source_quote"]) in text
    return to_json({
        "id": p.id, "supplier": {"supplier_id": supplier.supplier_id, "name": supplier.name,
                                 "service_type": supplier.service_type, "contract_currency": supplier.contract_currency},
        "version_no": p.version_no, "status": p.status, "cutoff_unit": p.cutoff_unit, "source_text": p.source_text,
        "source_filename": p.source_filename, "has_file": file_path(p).is_file(), "reviewer_note": p.reviewer_note,
        "created_by": p.created_by, "created_at": p.created_at, "approved_by": p.approved_by,
        "approved_at": p.approved_at, "rows": rows,
        "checks": {"ok": result.ok, "failures": [{"seq": s, "message": m} for s, m in result.failures]},
        "extraction": extraction,
        "audit": [{"action": e.action, "before": e.before, "after": e.after, "reason": e.reason, "actor": e.actor,
                   "at": e.at} for e in events],
    })


def policy_detail(session: Session, policy_id: int) -> dict:
    return detail(session, get_policy(session, policy_id))


# ---- creating versions ----

def file_path(p: SupplierPolicy) -> Path:
    return Path(config.STORAGE_DIR) / "policies" / str(p.id) / (p.source_filename or "-")


def save_file(p: SupplierPolicy, data: bytes) -> None:
    path = file_path(p)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def new_version(session: Session, supplier_id: str, text: str, filename: str, rules=(), unit=None,
                copied_from=None, note=None) -> SupplierPolicy:
    get_supplier(session, supplier_id)
    no_other_draft(session, supplier_id)
    last = session.scalar(select(func.max(SupplierPolicy.version_no)).where(SupplierPolicy.supplier_id == supplier_id))
    p = SupplierPolicy(supplier_id=supplier_id, version_no=(last or 0) + 1, status="draft",
                       cutoff_unit=unit or ("inr" if supplier_id == PYT else "seconds"), source_text=text,
                       source_filename=filename, reviewer_note=note, created_by=config.USER)
    p.rules = [PolicyRule(seq=r.seq, **{f: getattr(r, f) for f in ROW_FIELDS}) for r in rules]
    session.add(p)
    session.flush()
    audit(session, "policy", str(p.id), "created", None,
          {"version_no": p.version_no, "source_filename": filename, "copied_from": copied_from})
    return p


def create_version(session: Session, supplier_id: str, text: str, filename: str, file_bytes: bytes | None,
                   extractor) -> dict:
    """A new draft from pasted or uploaded text; the LLM drafts the rows when one is configured."""
    if not norm(text):
        raise Refused(400, "The policy text is empty; paste the text or upload a file with readable text.")
    p = new_version(session, supplier_id, text, filename)
    draft_rows(session, p, extractor)
    if file_bytes is not None:  # after the draft, so a failure leaves no file behind
        save_file(p, file_bytes)
    commit(session)
    return detail(session, p)


def draft_rows(session: Session, p: SupplierPolicy, extractor) -> None:
    if extractor is None:
        audit(session, "policy", str(p.id), "extracted", None,
              {"outcome": "skipped", "error": "LLM not configured: enter the rows by hand."})
        return
    from .extract import ExtractionFailed
    supplier = get_supplier(session, p.supplier_id)
    is_pyt = p.supplier_id == PYT
    call = {"model": extractor.model, "prompt_version": extractor.prompt_version(is_pyt)}
    try:
        unit, rows, usage, attempts = extractor.extract(p.source_text, supplier.service_type,
                                                        supplier.contract_currency, is_pyt)
        replace_rows(session, p, unit, clean_rows(p, unit, rows))
        outcome = {"outcome": "ok", "rows": len(rows)}
    except (ExtractionFailed, Refused) as e:  # an empty draft to fill by hand (FR-008)
        usage, attempts = getattr(e, "usage", {"input_tokens": 0, "output_tokens": 0}), getattr(e, "attempts", 1)
        outcome = {"outcome": "failed", "error": getattr(e, "reason", None) or getattr(e, "message", str(e))}
    audit(session, "policy", str(p.id), "extracted", None,
          to_json({**outcome, **call, "attempts": attempts, **usage}))


def copy_version(session: Session, policy_id: int) -> dict:
    """Edit an active or inactive version: a new draft with the same rows and text (FR-013)."""
    src = get_policy(session, policy_id)
    if src.status not in ("active", "inactive"):
        raise Refused(409, f"Only an approved version can be edited as a new version (this one is {src.status}).")
    p = new_version(session, src.supplier_id, src.source_text, src.source_filename, src.rules, src.cutoff_unit,
                    copied_from=src.id, note=src.reviewer_note)  # the note carries the rulings behind its flags
    if file_path(src).is_file():
        save_file(p, file_path(src).read_bytes())
    commit(session)
    return detail(session, p)


# ---- editing a draft ----

def clean_rows(p: SupplierPolicy, unit: str, rows: list[dict]) -> list[dict]:
    allowed = ("inr",) if p.supplier_id == PYT else ("seconds", "calendar_days")
    if unit not in allowed:
        raise Refused(400, f"Cutoff unit must be {' or '.join(allowed)} for {p.supplier_id}.")
    out = []
    for i, r in enumerate(rows, start=1):
        if r.get("charge_type") not in CHARGE_TYPES:
            raise Refused(400, f"Row {i}: charge type must be one of {', '.join(CHARGE_TYPES)}.")
        if r.get("fee_unit") not in (None, *FEE_UNITS):
            raise Refused(400, f"Row {i}: fee unit must be per_item or per_passenger.")
        if r.get("cutoff") is None or int(r["cutoff"]) < 0:
            raise Refused(400, f"Row {i}: cutoff must be 0 or more.")
        out.append({"seq": i, "cutoff": int(r["cutoff"]), "includes_cutoff": bool(r.get("includes_cutoff")),
                    "charge_type": r["charge_type"], "charge_percent": r.get("charge_percent"),
                    "fee_amount": r.get("fee_amount"), "fee_currency": (r.get("fee_currency") or None),
                    "fee_unit": r.get("fee_unit"), "source_quote": r.get("source_quote") or "",
                    "flag": (r.get("flag") or "").strip() or None})
    return out


def replace_rows(session: Session, p: SupplierPolicy, unit: str, rows: list[dict]) -> None:
    """Whole-set save (research 11); the checks' added flags go onto rows that have none."""
    p.cutoff_unit = unit
    p.rules.clear()
    session.flush()  # old rows go before new ones take their (policy, seq) slots
    p.rules = [PolicyRule(**r) for r in rows]
    session.flush()
    for seq, flag in run_checks(session, p).added_flags:
        row = next(r for r in p.rules if r.seq == seq)
        row.flag = row.flag or flag


def save_rows(session: Session, policy_id: int, unit: str, rows: list[dict]) -> dict:
    p = get_policy(session, policy_id, lock=True)
    draft_only(p)
    before = {"cutoff_unit": p.cutoff_unit, "rows": rows_json(p)}
    replace_rows(session, p, unit, clean_rows(p, unit, rows))
    audit(session, "policy", str(p.id), "rows_saved", before, {"cutoff_unit": p.cutoff_unit, "rows": rows_json(p)})
    commit(session)
    return detail(session, p)


def set_note(session: Session, policy_id: int, note: str | None) -> dict:
    p = get_policy(session, policy_id, lock=True)
    draft_only(p)
    note = (note or "").strip() or None
    if note != p.reviewer_note:
        audit(session, "policy", str(p.id), "note_changed", {"reviewer_note": p.reviewer_note}, {"reviewer_note": note})
        p.reviewer_note = note
        commit(session)
    return detail(session, p)


# ---- approve / reject ----

def approve(session: Session, policy_id: int) -> dict:
    """All together (FR-011): previous active → inactive, this → active, unlinked items linked, audited."""
    p = get_policy(session, policy_id, lock=True)
    draft_only(p)
    result = run_checks(session, p)
    if not result.ok:
        raise Refused(400, "Approval checks failing: " + "; ".join(m for _, m in result.failures))
    previous = session.scalar(select(SupplierPolicy).where(SupplierPolicy.supplier_id == p.supplier_id,
                                                           SupplierPolicy.status == "active").with_for_update())
    if previous is not None:
        previous.status = "inactive"
        session.flush()  # the one-active index must see the old one go first
    p.status, p.approved_by, p.approved_at = "active", config.USER, datetime.now(IST)
    linked = session.execute(update(Component).where(Component.supplier_id == p.supplier_id,
                                                     Component.policy_id.is_(None)).values(policy_id=p.id)).rowcount
    audit(session, "policy", str(p.id), "approved", {"status": "draft"},
          {"status": "active", "replaced": previous.id if previous else None, "items_linked": linked})
    commit(session)
    return detail(session, p)


def reject(session: Session, policy_id: int, reason: str | None) -> dict:
    p = get_policy(session, policy_id, lock=True)
    draft_only(p)
    reason = (reason or "").strip()
    if not reason:
        raise Refused(400, "Give a reason for rejecting this version.")
    p.status = "rejected"
    audit(session, "policy", str(p.id), "rejected", {"status": "draft"}, {"status": "rejected"}, reason)
    commit(session)
    return detail(session, p)


# ---- suppliers ----

def versions(session: Session, supplier_id: str) -> list[dict]:
    get_supplier(session, supplier_id)
    out = []
    for p in session.scalars(select(SupplierPolicy).where(SupplierPolicy.supplier_id == supplier_id)
                             .order_by(SupplierPolicy.version_no.desc())):
        out.append(to_json({"id": p.id, "version_no": p.version_no, "status": p.status,
                            "source_filename": p.source_filename, "created_by": p.created_by,
                            "created_at": p.created_at, "approved_by": p.approved_by, "approved_at": p.approved_at,
                            "reviewer_note": p.reviewer_note}))
    return out


def list_suppliers(session: Session, q: str = "", service_type: str = "", drafts: bool = False) -> dict:
    """FR-015: every supplier but PYT, with its active and draft versions; drafts waiting counted over all."""
    open_versions = session.scalars(select(SupplierPolicy).where(SupplierPolicy.status.in_(("active", "draft")))).all()
    by = {(p.supplier_id, p.status): {"id": p.id, "version_no": p.version_no} for p in open_versions}
    rows = []
    for s in session.scalars(select(Supplier).where(Supplier.supplier_id != PYT).order_by(Supplier.supplier_id)):
        row = {"supplier_id": s.supplier_id, "name": s.name, "service_type": s.service_type,
               "contract_currency": s.contract_currency, "active": by.get((s.supplier_id, "active")),
               "draft": by.get((s.supplier_id, "draft"))}
        if q and q.lower() not in f"{s.supplier_id} {s.name}".lower():
            continue
        if (service_type and s.service_type != service_type) or (drafts and row["draft"] is None):
            continue
        rows.append(row)
    waiting = sum(1 for sid, status in by if status == "draft" and sid != PYT)
    return {"drafts_waiting": waiting, "rows": rows}


def add_supplier(session: Session, supplier_id: str, name: str, service_type: str, contract_currency: str) -> dict:
    fields = {"supplier_id": supplier_id.strip(), "name": name.strip(), "service_type": service_type.strip(),
              "contract_currency": contract_currency.strip().upper()}
    blank = [k for k, v in fields.items() if not v]
    if blank:
        raise Refused(400, f"Fill in {', '.join(blank)}.")
    if session.get(Supplier, fields["supplier_id"]) is not None:
        raise Refused(409, f"Supplier {fields['supplier_id']} already exists.")
    session.add(Supplier(**fields))
    audit(session, "supplier", fields["supplier_id"], "added", None, fields)
    commit(session)
    return fields
