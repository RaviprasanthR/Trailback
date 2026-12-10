"""Refund service: load inputs → engine → show; decide, change, settle; audit everything."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import config
from .models import AuditEvent, CancellationRequest, Component


def audit(session: Session, entity: str, entity_id: str, action: str, before=None, after=None, reason=None):
    session.add(AuditEvent(entity=entity, entity_id=entity_id, action=action, before=before, after=after,
                           reason=reason, actor=config.USER))


def items_in_scope(session: Session, request: CancellationRequest) -> frozenset[str]:
    if request.scope == "ALL":
        return frozenset(session.scalars(select(Component.component_id).where(
            Component.booking_id == request.booking_id)))
    return frozenset(s.strip() for s in request.scope.split(",") if s.strip())


def mark_duplicates(session: Session) -> None:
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
                  {"status": "duplicate", "duplicate_of": seen[key]})
        else:
            seen.setdefault(key, r.request_id)
