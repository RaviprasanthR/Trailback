from sqlalchemy import func, select

from app.models import (AuditEvent, Booking, CancellationRequest, Component, FxRate, Payment, Supplier,
                        SupplierPolicy)
from app.seed import seed


def count(session, model, *where):
    return session.scalar(select(func.count()).select_from(model).where(*where))


def counts(session):
    return [count(session, m) for m in (Booking, Component, Payment, FxRate, Supplier, SupplierPolicy, CancellationRequest)]


def test_counts(session):
    assert count(session, Booking) == 50
    assert count(session, CancellationRequest) == 21
    assert count(session, Supplier) == 32  # 30 with policies, SUP-299 without, PYT
    assert count(session, SupplierPolicy, SupplierPolicy.status == "active") == 31
    assert count(session, Component, Component.starts_at.is_(None)) == 0


def test_items_link_to_their_suppliers_first_version(session):
    for c in session.scalars(select(Component)):
        if c.supplier_id == "SUP-299":
            assert c.policy_id is None
        else:
            assert (c.policy.supplier_id, c.policy.version_no) == (c.supplier_id, 1)


def test_cr_9005_is_a_duplicate_of_cr_9004(session):
    statuses = dict(session.execute(select(CancellationRequest.request_id, CancellationRequest.status)).all())
    assert statuses["CR-9005"] == "duplicate"
    assert [r for r, s in statuses.items() if s != "open"] == ["CR-9005"]
    event = session.scalars(select(AuditEvent).where(AuditEvent.entity_id == "CR-9005")).one()
    assert event.action == "marked_duplicate" and event.after["duplicate_of"] == "CR-9004"


def test_reseeding_changes_nothing(session):
    before = counts(session), count(session, AuditEvent)
    seed(session)
    assert (counts(session), count(session, AuditEvent)) == before


def test_seeded_versions_keep_their_text_and_pass_the_checks(session):
    from app.service import to_policy
    from engine import check_policy
    fx = set(session.scalars(select(FxRate.currency)))
    versions = session.scalars(select(SupplierPolicy)).all()
    assert len(versions) == 31
    for p in versions:
        assert p.source_text.strip() and p.source_filename == "data-pack", p.supplier_id
        currency = None if p.supplier_id == "PYT" else session.get(Supplier, p.supplier_id).contract_currency
        result = check_policy(to_policy(p), p.source_text, currency, fx)
        assert result.ok, (p.supplier_id, result.failures)
