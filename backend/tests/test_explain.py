"""Every figure carries its working (FR-019..FR-023)."""
from conftest import cases, fx, pyt
from engine import price_request


def price(case_id):
    request, booking = cases()[case_id]
    return price_request(request, booking, pyt(), fx())


def test_fixed_fee_working_cr_9002():
    r = price("CR-9002")
    emirates = next(l for l in r.lines if l.supplier_id == "SUP-403")
    assert "USD 150 × 4 passengers = USD 600 @ 91.4737 (2026-12-01) = ₹54,884" in emirates.working


def test_pyt_fee_working_shows_the_exact_value_we4():
    assert "₹693.50 → ₹694" in price("WE-4").totals.pyt_fee_working


def test_every_line_has_a_reason_and_every_cancel_line_its_row_and_quote():
    for case_id in cases():
        for l in price(case_id).lines:
            assert l.reason
            if l.status == "cancel" and l.policy_id:
                assert l.lead_text and "IST" in l.lead_text
                assert l.rule_seq and l.rule_text and l.source_quote
                assert l.working and l.exact_charge is not None


def test_policy_versions_are_recorded():
    r = price("CR-9002")
    assert r.policy_versions["PYT"] == 1
    assert r.policy_versions["SUP-403"] == 1


def test_flags():
    assert any(f.code == "balance_due" for f in price("WE-4").flags)
    assert any(f.code == "fee_on_non_refundable" for f in price("CR-9020").flags)
    assert any(f.code == "no_policy" for f in price("CR-9014").flags)
    cr9010 = price("CR-9010")
    if any(l.status == "instay" for l in cr9010.lines):
        assert any(f.code == "mid_stay" for f in cr9010.flags)
