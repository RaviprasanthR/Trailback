"""Refund service: load inputs → engine → show; decide, change, settle; audit everything."""
from dataclasses import asdict
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from engine import price_request
from engine.pricing import describe_rule, inr
from engine.timing import IST, IST_TYPES
from engine.types import Booking as EBooking, Flag, Item, Policy, Request, Rule

from . import config
from .models import (AuditEvent, Booking, CancellationRequest, Component, CreditNote, FxRate, Refund,
                     SupplierPolicy)

DAY = 86400
LIST_FLAGS = ("balance_due", "close_to_deadline", "no_policy")  # engine/calculation flags shown on the list


class Refused(Exception):
    """A request the API answers with a plain message: 400 invalid, 404 not found, 409 conflict."""
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def audit(session: Session, entity: str, entity_id: str, action: str, before=None, after=None, reason=None,
          actor=None):
    session.add(AuditEvent(entity=entity, entity_id=entity_id, action=action, before=before, after=after,
                           reason=reason, actor=actor or config.USER))


def items_in_scope(session: Session, request: CancellationRequest) -> frozenset[str]:
    if request.scope == "ALL":
        return frozenset(session.scalars(select(Component.component_id).where(
            Component.booking_id == request.booking_id)))
    return frozenset(s.strip() for s in request.scope.split(",") if s.strip())


def mark_duplicates(session: Session, actor: str) -> None:
    """A request on the same booking and items as an earlier open or decided request is a duplicate (A5.10)."""
    seen: dict[tuple[str, frozenset[str]], str] = {}
    requests = session.scalars(select(CancellationRequest).order_by(
        CancellationRequest.requested_at, CancellationRequest.request_id))
    for r in requests:
        if r.status == "duplicate":
            continue
        key = (r.booking_id, items_in_scope(session, r))
        if key in seen and r.status == "open":
            r.status = "duplicate"
            audit(session, "request", r.request_id, "marked_duplicate", {"status": "open"},
                  {"status": "duplicate", "duplicate_of": seen[key]}, actor=actor)
        else:
            seen.setdefault(key, r.request_id)


# ---- JSON: money and times as strings ----

def plain(x: Decimal) -> str:
    return format(x.normalize(), "f")  # 755783.00 -> "755783", 54884.2200 -> "54884.22"


def to_json(x):
    if isinstance(x, Decimal):
        return plain(x)
    if isinstance(x, (datetime, date)):
        return x.isoformat()
    if isinstance(x, dict):
        return {k: to_json(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [to_json(v) for v in x]
    return x


# ---- inputs for the engine ----

def get_request(session: Session, request_id: str, lock: bool = False) -> CancellationRequest:
    q = select(CancellationRequest).where(CancellationRequest.request_id == request_id)
    r = session.scalar(q.with_for_update() if lock else q)
    if r is None:
        raise Refused(404, f"No request {request_id}.")
    return r


def to_policy(p: SupplierPolicy) -> Policy:
    rules = tuple(Rule(seq=r.seq, cutoff=r.cutoff, includes_cutoff=r.includes_cutoff, charge_type=r.charge_type,
                       charge_percent=r.charge_percent, fee_amount=r.fee_amount, fee_currency=r.fee_currency,
                       fee_unit=r.fee_unit, source_quote=r.source_quote, flag=r.flag) for r in p.rules)
    return Policy(id=str(p.id), supplier_id=p.supplier_id, version_no=p.version_no, status=p.status,
                  cutoff_unit=p.cutoff_unit, rules=rules, reviewer_note=p.reviewer_note)


def zone_of(c: Component) -> str:
    return IST if c.type in IST_TYPES else c.city_row.timezone


def load_inputs(session: Session, req: CancellationRequest):
    """Engine Request, Booking, PYT policy and FX map for one request, plus the engine items by id."""
    booking = session.scalar(select(Booking).where(Booking.booking_id == req.booking_id).options(
        selectinload(Booking.components).selectinload(Component.policy).selectinload(SupplierPolicy.rules),
        selectinload(Booking.components).selectinload(Component.city_row), selectinload(Booking.payments)))
    drafts = set(session.scalars(select(SupplierPolicy.supplier_id).where(SupplierPolicy.status == "draft")))
    items = []
    for c in booking.components:
        tz = ZoneInfo(zone_of(c))  # DB times come back in a fixed offset; calendar-day leads need the local zone
        items.append(Item(component_id=c.component_id, type=c.type, description=c.description,
                          supplier_id=c.supplier_id, city=c.city, timezone=zone_of(c),
                          sell_price_inr=c.sell_price_inr, starts_at=c.starts_at.astimezone(tz),
                          ends_at=c.ends_at.astimezone(tz), is_active=c.is_active,
                          policy=to_policy(c.policy) if c.policy else None,
                          supplier_has_draft=c.policy is None and c.supplier_id in drafts))
    earlier = session.scalars(select(Refund.final_amount_inr).where(
        Refund.booking_id == req.booking_id, Refund.request_id != req.request_id))
    ebooking = EBooking(booking_id=booking.booking_id, travellers=booking.travellers,
                        departure_date=booking.departure_date, items=tuple(items),
                        payments_total_inr=sum((p.amount_inr for p in booking.payments), Decimal(0)),
                        earlier_refunds_inr=sum(earlier, Decimal(0)))
    scope = "ALL" if req.scope == "ALL" else items_in_scope(session, req)
    erequest = Request(req.request_id, req.requested_at.astimezone(ZoneInfo(IST)), scope)
    pyt = session.scalar(select(SupplierPolicy).where(SupplierPolicy.supplier_id == "PYT",
                                                      SupplierPolicy.status == "active"))
    fx = {(r.rate_date, r.currency): r.inr_per_unit.normalize() for r in session.scalars(select(FxRate))}
    return erequest, ebooking, to_policy(pyt), fx, {i.component_id: i for i in items}


def near_deadline(line, policy: Policy) -> bool:
    """The lead was within 24 h of this row's cutoff and the next row charges more (research 9)."""
    rules = sorted(policy.rules, key=lambda r: r.seq)
    pos = next(i for i, r in enumerate(rules) if r.seq == line.rule_seq)
    if pos + 1 == len(rules):
        return False
    row, nxt = rules[pos], rules[pos + 1]
    if policy.cutoff_unit == "calendar_days":
        near = line.lead_days - row.cutoff - (0 if row.includes_cutoff else 1) == 0  # last day on this row
    else:
        near = line.lead_seconds - row.cutoff < DAY
    dearer = (nxt.charge_percent or 0) > (row.charge_percent or 0) or (nxt.fee_amount or 0) > (row.fee_amount or 0)
    return near and dearer


def cancelled_in(session: Session, req: CancellationRequest) -> dict[str, str]:
    """Component id -> the decided request whose stored breakdown cancelled it."""
    out = {}
    for rid, breakdown in session.execute(select(Refund.request_id, Refund.breakdown).where(
            Refund.booking_id == req.booking_id, Refund.request_id != req.request_id)):
        out |= {l["component_id"]: rid for l in breakdown["lines"] if l["status"] == "cancel"}
    return out


def calculate(session: Session, req: CancellationRequest) -> dict:
    """Live breakdown of an open request (research 6): engine Result + item times and policy rows, as JSON."""
    erequest, ebooking, pyt, fx, items = load_inputs(session, req)
    result = price_request(erequest, ebooking, pyt, fx)
    for line in result.lines:
        policy = items[line.component_id].policy
        if line.status == "cancel" and line.rule_seq is not None and near_deadline(line, policy):
            result.flags.append(Flag("close_to_deadline", f"{line.description}: the request came within a day "
                                     "of a cutoff after which the charge goes up; check the times.", line.component_id))
    out = to_json(asdict(result))
    earlier = cancelled_in(session, req)
    for line in out["lines"]:
        item = items[line["component_id"]]
        line |= {"type": item.type, "timezone": item.timezone, "starts_at": item.starts_at.isoformat(),
                 "ends_at": item.ends_at.isoformat(),
                 "rules": [{"seq": r.seq, "cutoff": r.cutoff, "includes_cutoff": r.includes_cutoff,
                            "label": describe_rule(r, item.policy.cutoff_unit), "unit": item.policy.cutoff_unit,
                            "charge": "free" if r.charge_percent == 0 else "full" if r.charge_percent == 100
                            else "partial"}
                           for r in sorted(item.policy.rules, key=lambda r: r.seq)] if item.policy else []}
        if line["component_id"] in earlier and line["status"] == "already_cancelled":
            line["cancelled_in"] = earlier[line["component_id"]]
            line["reason"] = f"Already cancelled in {earlier[line['component_id']]}"
    out["requested_at"] = erequest.requested_at.isoformat()
    return out


def list_flags(req: CancellationRequest, calc: dict | None) -> list[str]:
    if req.status == "duplicate":
        return ["duplicate"]
    codes = {f["code"] for f in calc["flags"]}
    return ([c for c in LIST_FLAGS if c in codes] + (["incomplete"] if calc["incomplete"] else [])
            + (["possible_genuine"] if category_of(req) in GENUINE else []))


def duplicate_of(session: Session, req: CancellationRequest) -> str | None:
    event = session.scalar(select(AuditEvent).where(AuditEvent.entity_id == req.request_id,
                                                    AuditEvent.action == "marked_duplicate"))
    return event.after["duplicate_of"] if event else None


# ---- genuine cases and the customer explanation ----

# research 10: first match wins, so the order matters ("death in the family" is bereavement, "father hospitalised" medical)
CATEGORIES = {
    "medical": ("hospital", "surgery", "doctor", "illness", "injury", "medical", "health", "bed rest", "not feeling well", "sick"),
    "bereavement": ("passed away", "death", "funeral", "died"),
    "work": ("work", "office", "project", "client", "leave"),
    "family_event": ("wedding", "family", "mother", "father"),
    "better_deal": ("cheaper", "better price", "better deal", "another agency", "elsewhere"),
}
OTHERWISE = "change_of_plans"
GENUINE = ("medical", "bereavement", "family_event")


def categorise(reason: str) -> str:
    text = reason.lower()
    return next((c for c, words in CATEGORIES.items() if any(w in text for w in words)), OTHERWISE)


def category_of(req: CancellationRequest) -> str:
    return req.reason_category or categorise(req.reason)


def set_category(session: Session, request_id: str, category: str) -> dict:
    if category not in (*CATEGORIES, OTHERWISE):
        raise Refused(400, f"Unknown category '{category}'.")
    req = get_request(session, request_id, lock=True)
    if req.status != "open":
        raise Refused(409, f"{request_id} is {req.status}; the category can only be changed while it is open.")
    before = category_of(req)
    if category != req.reason_category:
        req.reason_category = category
        audit(session, "request", request_id, "category_changed", {"reason_category": before},
              {"reason_category": category})
        commit(session)
    return request_detail(session, request_id)


def context(req: CancellationRequest, calc: dict | None) -> dict:
    b = req.booking
    day = req.requested_at.astimezone(ZoneInfo(IST)).date()
    return {"has_insurance": any(c.type == "insurance" for c in b.components),
            "non_refundable_inr": calc["totals"]["supplier_charges"] if calc else None,
            "mid_trip": b.departure_date <= day <= b.return_date}


def explain(calc: dict | None) -> str | None:
    """Customer reply built from the calculation (FR-012): its amounts are the money panel's."""
    if calc is None:
        return None
    m = lambda key: inr(Decimal(calc["totals"][key]))
    out = []
    for l in calc["lines"]:
        if l["status"] == "cancel":
            if l["blocked_reason"]:
                out.append(f"- {l['description']}: the supplier's charge is still being confirmed.")
            elif l["note"]:
                out.append(f"- {l['description']}: the supplier has no cancellation terms on file, so it is "
                           f"non-refundable ({inr(Decimal(l['charge_inr']))}).")
            else:
                charge = Decimal(l["charge_inr"])
                what = f"there is a charge of {inr(charge)}" if charge else "there is no charge"
                out.append(f"- {l['description']}: cancelled {l['lead_text'].split(' (')[0]}; under the supplier's "
                           f"terms (\"{l['source_quote']}\") {what}.")
        elif l["status"] in ("used", "instay"):
            out.append(f"- {l['description']}: already used, so it cannot be refunded.")
    t = calc["totals"]
    lines = ["Here is how your cancellation works out:", *out, "",
             f"You paid {m('paid')}. The parts of the trip kept or already used come to {m('kept')}, the suppliers' "
             f"cancellation charges to {m('supplier_charges')}, and PickYourTrail's cancellation fee to {m('pyt_fee')}."]
    if Decimal(t["refund"]) > 0:
        lines.append(f"Your refund is {m('refund')}.")
    elif Decimal(t["balance_due"]) > 0:
        lines.append(f"The charges are more than what was paid for the cancelled parts, so a balance of "
                     f"{m('balance_due')} is due.")
    else:
        lines.append("The charges come to exactly what was paid for the cancelled parts, so there is no refund.")
    if Decimal(t["credit_note_option"]) > 0:
        lines.append(f"Alternatively, you can take a credit note of {m('credit_note_option')} (no PickYourTrail fee), "
                     "valid for 12 months.")
    if calc["incomplete"]:
        lines.append("Some supplier charges are still being confirmed, so these amounts may change.")
    return "\n".join(lines)


# ---- what the screens show ----

def breakdown_of(session: Session, req: CancellationRequest) -> dict | None:
    """Stored once decided, live while open, none for a duplicate."""
    if req.status == "duplicate":
        return None
    refund = session.get(Refund, req.request_id)
    return refund.breakdown if refund else calculate(session, req)


def refund_json(refund: Refund | None) -> dict | None:
    if refund is None:
        return None
    cols = ("request_id", "paid_inr", "supplier_charges_inr", "pyt_fee_inr", "calculated_refund_inr",
            "calculated_credit_note_inr", "settlement_mode", "final_amount_inr", "override_reason",
            "settlement_status", "settlement_ref", "settled_by", "settled_at", "created_at")
    return to_json({c: getattr(refund, c) for c in cols})


def summary(session: Session, req: CancellationRequest) -> dict:
    calc = breakdown_of(session, req)
    refund = session.get(Refund, req.request_id)
    amount = refund.final_amount_inr if refund else (Decimal(calc["totals"]["refund"]) if calc else None)
    return {"request_id": req.request_id, "booking_id": req.booking_id, "customer": req.booking.customer,
            "destination": req.booking.destination,
            "requested_at": req.requested_at.astimezone(ZoneInfo(IST)).isoformat(),
            "scope": req.scope, "status": req.status, "amount": None if amount is None else plain(amount),
            "settlement_status": refund.settlement_status if refund else None, "flags": list_flags(req, calc)}


def list_requests(session: Session) -> list[dict]:
    reqs = session.scalars(select(CancellationRequest).order_by(CancellationRequest.request_id))
    return [summary(session, r) for r in reqs]


# ---- deciding ----

MODES = ("credit_note", "bank_transfer", "upi", "card_reversal")


def today() -> date:
    return datetime.now(ZoneInfo(IST)).date()


def in_a_year(d: date) -> date:
    try:
        return d.replace(year=d.year + 1)
    except ValueError:  # 29 Feb
        return d.replace(year=d.year + 1, day=28)


def check_decision(breakdown: dict, mode: str, final: Decimal, reason: str | None) -> None:
    """Data-model rules: known mode; a reason for any change or an incomplete calculation; credit note > 0."""
    if mode not in MODES:
        raise Refused(400, f"Unknown settlement mode '{mode}'.")
    t = breakdown["totals"]
    calculated = Decimal(t["credit_note_option"] if mode == "credit_note" else t["refund"])
    if breakdown["incomplete"] and not reason:
        raise Refused(400, "The calculation is incomplete: give a reason for the final amount.")
    if final != calculated and not reason:
        raise Refused(400, f"The final amount differs from the calculated {plain(calculated)}: give a reason.")
    if mode == "credit_note" and final <= 0:
        raise Refused(400, "A credit note needs a final amount above zero.")


def close_if_done(session: Session, refund: Refund, customer: str) -> None:
    """A credit note is issued and settled at once; a final amount of zero needs no payment."""
    if refund.settlement_mode == "credit_note":
        note = CreditNote(id=f"CN-{refund.request_id}", request_id=refund.request_id, booking_id=refund.booking_id,
                          customer=customer, amount_inr=refund.final_amount_inr, expires_on=in_a_year(today()))
        session.add(note)
        audit(session, "credit_note", note.id, "issued", None,
              to_json({"amount_inr": note.amount_inr, "expires_on": note.expires_on}))
    if refund.settlement_mode == "credit_note" or refund.final_amount_inr == 0:
        refund.settlement_status, refund.settled_by, refund.settled_at = "settled", config.USER, datetime.now(ZoneInfo(IST))


def decide(session: Session, request_id: str, mode: str, final: Decimal, reason: str | None) -> dict:
    req = get_request(session, request_id, lock=True)
    if req.status != "open":
        raise Refused(409, f"{request_id} is {req.status}; only open requests can be decided.")
    reason = (reason or "").strip() or None
    breakdown = calculate(session, req)
    check_decision(breakdown, mode, final, reason)
    t = {k: Decimal(v) for k, v in breakdown["totals"].items() if k != "pyt_fee_working"}
    refund = Refund(request_id=req.request_id, booking_id=req.booking_id, paid_inr=t["paid"],
                    supplier_charges_inr=t["supplier_charges"], pyt_fee_inr=t["pyt_fee"],
                    calculated_refund_inr=t["refund"], calculated_credit_note_inr=t["credit_note_option"],
                    settlement_mode=mode, final_amount_inr=final, override_reason=reason, breakdown=breakdown,
                    settlement_status="pending")
    session.add(refund)
    req.status = "decided"
    cancelled = [l["component_id"] for l in breakdown["lines"] if l["status"] == "cancel"]
    for c in session.scalars(select(Component).where(Component.component_id.in_(cancelled))):
        c.is_active = False
    audit(session, "request", req.request_id, "decided", {"status": "open"},
          {"status": "decided", "settlement_mode": mode, "final_amount_inr": plain(final),
           "calculated_inr": plain(t["credit_note_option"] if mode == "credit_note" else t["refund"])}, reason)
    close_if_done(session, refund, req.booking.customer)
    commit(session)
    return refund_json(refund)


def update_refund(session: Session, request_id: str, changes: dict) -> dict:
    """Mode, final amount or reason of a pending refund; the stored calculation never changes."""
    req = get_request(session, request_id, lock=True)
    refund = session.get(Refund, request_id)
    if refund is None:
        raise Refused(404, f"No refund for {request_id}.")
    if refund.settlement_status == "settled":
        raise Refused(409, f"The refund for {request_id} is settled and can no longer be changed.")
    fields = ("settlement_mode", "final_amount_inr", "override_reason")
    before = {k: getattr(refund, k) for k in fields}
    after = before | {k: v for k, v in changes.items() if k in fields and v is not None}
    after["final_amount_inr"] = Decimal(after["final_amount_inr"])
    after["override_reason"] = (after["override_reason"] or "").strip() or None
    check_decision(refund.breakdown, after["settlement_mode"], after["final_amount_inr"], after["override_reason"])
    diff = [k for k in fields if after[k] != before[k]]
    if not diff:
        return refund_json(refund)
    for k in diff:
        setattr(refund, k, after[k])
    audit(session, "refund", request_id, "changed", to_json({k: before[k] for k in diff}),
          to_json({k: after[k] for k in diff}), after["override_reason"])
    close_if_done(session, refund, req.booking.customer)
    commit(session)
    return refund_json(refund)


# ---- refunds queue ----

TABS = {
    "to_pay": (Refund.settlement_mode != "credit_note", Refund.final_amount_inr > 0, Refund.settlement_status == "pending"),
    "to_collect": (Refund.final_amount_inr < 0, Refund.settlement_status == "pending"),
    "credit_notes": (Refund.settlement_mode == "credit_note",),
    "settled": (Refund.settlement_status == "settled",),
}


def refunds_tab(session: Session, tab: str) -> dict:
    if tab not in TABS:
        raise Refused(400, f"Unknown tab '{tab}'; use one of {', '.join(TABS)}.")
    q = (select(Refund, Booking.customer, CreditNote.expires_on).join(Booking, Booking.booking_id == Refund.booking_id)
         .outerjoin(CreditNote, CreditNote.request_id == Refund.request_id).where(*TABS[tab])
         .order_by(Refund.created_at, Refund.request_id))
    rows = [{"request_id": r.request_id, "customer": customer, "mode": r.settlement_mode,
             "amount": plain(r.final_amount_inr), "days_since_decided": (today() - r.created_at.astimezone(ZoneInfo(IST)).date()).days,
             "expires_on": expires and expires.isoformat(), "settlement_ref": r.settlement_ref,
             "settled_at": r.settled_at and r.settled_at.isoformat()}
            for r, customer, expires in session.execute(q)]
    return {"count": len(rows), "total": plain(sum((Decimal(r["amount"]) for r in rows), Decimal(0))), "rows": rows}


def settle(session: Session, request_id: str, ref: str | None) -> dict:
    """Cash modes only: the agent's record that money moved, with its reference."""
    get_request(session, request_id, lock=True)
    refund = session.get(Refund, request_id)
    if refund is None:
        raise Refused(404, f"No refund for {request_id}.")
    if refund.settlement_mode == "credit_note":
        raise Refused(400, "Credit notes are settled when issued; there is nothing to pay out.")
    ref = (ref or "").strip()
    if not ref:
        raise Refused(400, "Give the payment reference (e.g. the UTR or transaction id).")
    if refund.settlement_status == "settled":
        raise Refused(409, f"The refund for {request_id} is already settled.")
    refund.settlement_status, refund.settlement_ref = "settled", ref
    refund.settled_by, refund.settled_at = config.USER, datetime.now(ZoneInfo(IST))
    audit(session, "refund", request_id, "settled", {"settlement_status": "pending"},
          {"settlement_status": "settled", "settlement_ref": ref})
    commit(session)
    return refund_json(refund)


def commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError:  # e.g. a second decision on the same request saved at the same moment
        session.rollback()
        raise Refused(409, "Someone else saved this first; reload to see it.")


def request_detail(session: Session, request_id: str) -> dict:
    req = get_request(session, request_id)
    if req.reason_category is None:  # saved on first view (FR-011); later edits are audited
        req.reason_category = categorise(req.reason)
        commit(session)
    calc = breakdown_of(session, req)
    b = req.booking
    refund = session.get(Refund, req.request_id)
    events = session.scalars(select(AuditEvent).where(AuditEvent.entity_id.in_(
        [req.request_id, f"CN-{req.request_id}"])).order_by(AuditEvent.at, AuditEvent.id))
    return to_json({
        "request": {"request_id": req.request_id, "booking_id": req.booking_id, "scope": req.scope,
                    "requested_at": req.requested_at.astimezone(ZoneInfo(IST)), "reason": req.reason},
        "booking": {"booking_id": b.booking_id, "customer": b.customer, "destination": b.destination,
                    "travellers": b.travellers, "booking_date": b.booking_date, "departure_date": b.departure_date,
                    "return_date": b.return_date, "total_value_inr": b.total_value_inr,
                    "payments": [{"id": p.id, "date": p.payment_date, "amount_inr": p.amount_inr, "mode": p.mode}
                                 for p in b.payments]},
        "status": req.status, "duplicate_of": duplicate_of(session, req), "calculation": calc,
        "decided": refund is not None, "refund": refund_json(refund), "flags": list_flags(req, calc),
        "reason_category": req.reason_category, "context": context(req, calc), "explanation": explain(calc),
        "audit": [{"entity": e.entity, "entity_id": e.entity_id, "action": e.action, "before": e.before,
                   "after": e.after, "reason": e.reason, "actor": e.actor, "at": e.at} for e in events],
    })
