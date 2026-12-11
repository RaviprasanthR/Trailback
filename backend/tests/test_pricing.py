"""Rows, charges, FX, rounding, PYT slabs, blocking and second requests."""
from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from conftest import fx, policies, pyt
from engine import price_request
from engine.types import Booking, Item, Policy, Request, Rule

IST = ZoneInfo("Asia/Kolkata")
START = datetime(2026, 12, 20, 10, 0, tzinfo=ZoneInfo("Asia/Bangkok"))


def one_item(policy, lead_seconds, sell=10000, travellers=2, kind="activity", fx_rates=None,
             has_draft=False, start=START, tz="Asia/Bangkok", supplier="SUP-T"):
    item = Item("B-C01", kind, "test item", supplier, "Bangkok", tz, Decimal(sell), start, start,
                policy=policy, supplier_has_draft=has_draft)
    booking = Booking("B", travellers, date(2026, 12, 20), (item,), Decimal(sell))
    req = Request("R", start - timedelta(seconds=lead_seconds), "ALL")
    return price_request(req, booking, pyt(), fx() if fx_rates is None else fx_rates)


def pct(seq, cutoff, incl, p):
    return Rule(seq, cutoff, incl, "percent", charge_percent=Decimal(p), source_quote="q")


def pol(*rules, unit="seconds"):
    return Policy("P-v1", "SUP-T", 1, "active", unit, tuple(rules))


H = 3600


# ---- rows (FR-008)

def test_first_row_that_applies():
    p = pol(pct(1, 168 * H, False, 0), pct(2, 72 * H, True, 50), pct(3, 0, True, 100))
    assert one_item(p, 200 * H).lines[0].rule_seq == 1
    assert one_item(p, 100 * H).lines[0].rule_seq == 2
    assert one_item(p, 10 * H).lines[0].rule_seq == 3


def test_more_than_excludes_the_cutoff_at_least_includes_it():
    assert one_item(policies()["SUP-404"], 24 * H).lines[0].rule_seq == 2  # "more than 24 hours" -> fee
    assert one_item(policies()["SUP-201"], 24 * H).lines[0].rule_seq == 1  # "at least 24 hours" -> free
    assert one_item(policies()["SUP-102"], 168 * H).lines[0].charge_inr == Decimal(5000)  # 50%


# ---- charges (FR-010..FR-013)

def test_percent_of_sell_price():
    assert one_item(pol(pct(1, 0, True, 30)), H, sell=12345).lines[0].charge_inr == Decimal(3704)  # 3703.5 -> even


def test_fixed_fee_per_passenger_and_per_item():
    eur = Rule(1, 0, True, "fixed", fee_amount=Decimal(120), fee_currency="EUR", fee_unit="per_passenger", source_quote="q")
    thb = Rule(1, 0, True, "fixed", fee_amount=Decimal(1500), fee_currency="THB", fee_unit="per_item", source_quote="q")
    r = one_item(pol(eur), H, sell=100000, travellers=3)  # request 2026-12-20 07:30 IST
    rate = fx()[(date(2026, 12, 20), "EUR")]
    assert r.lines[0].working.startswith(f"EUR 120 × 3 passengers = EUR 360 @ {rate} (2026-12-20) = ")
    assert r.lines[0].charge_inr == (Decimal(360) * rate).quantize(Decimal(1), "ROUND_HALF_EVEN")
    r2 = one_item(pol(thb), H, sell=100000, travellers=3)
    assert "THB 1,500 × 1 item = THB 1,500 @ " in r2.lines[0].working


def test_missing_fx_date_uses_the_higher_neighbouring_rate():
    d = date(2026, 12, 19)
    rates = {(d - timedelta(days=1), "EUR"): Decimal("100"), (d + timedelta(days=2), "EUR"): Decimal("101")}
    fee = Rule(1, 0, True, "fixed", fee_amount=Decimal(10), fee_currency="EUR", fee_unit="per_item", source_quote="q")
    start = datetime(2026, 12, 19, 22, 0, tzinfo=IST)
    r = one_item(pol(fee), H, sell=5000, fx_rates=rates, start=start, tz="Asia/Kolkata")
    assert r.lines[0].charge_inr == Decimal(1010)
    assert r.lines[0].fx_date_used == d + timedelta(days=2)
    assert any(f.code == "fx_neighbour" for f in r.flags)


def test_fee_is_capped_at_sell_price():
    fee = Rule(1, 0, True, "fixed", fee_amount=Decimal(5000), fee_currency="INR", fee_unit="per_item", source_quote="q")
    r = one_item(pol(fee), H, sell=3000)
    assert r.lines[0].charge_inr == Decimal(3000) and r.lines[0].capped
    assert any(f.code == "capped" for f in r.flags)


def test_rounding_is_half_to_even():
    assert one_item(pol(pct(1, 0, True, 5)), H, sell=13870).lines[0].charge_inr == Decimal(694)  # 693.50
    assert one_item(pol(pct(1, 0, True, 5)), H, sell=39850).lines[0].charge_inr == Decimal(1992)  # 1992.50


def test_pyt_fee_slabs():
    for value, fee in ((234550, 8346), (250000, 8500), (100000, 5000), (100001, 5000)):
        r = one_item(pol(pct(1, 0, True, 0)), H, sell=value)
        assert r.totals.pyt_fee == Decimal(fee), value


# ---- blocking (FR-015)

def test_draft_only_supplier_blocks_the_item():
    r = one_item(None, 10 * H, has_draft=True)
    assert r.lines[0].charge_inr is None
    assert r.lines[0].blocked_reason == "policy for SUP-T is awaiting approval"
    assert r.incomplete


def test_no_fx_rate_blocks_the_item():
    fee = Rule(1, 0, True, "fixed", fee_amount=Decimal(10), fee_currency="XYZ", fee_unit="per_item", source_quote="q")
    r = one_item(pol(fee), H)
    assert r.lines[0].blocked_reason == "no FX rate for XYZ" and r.incomplete


def test_time_below_the_last_row_is_charged_in_full():
    r = one_item(pol(pct(1, 48 * H, True, 0)), 10 * H)  # last row ends 48 h before the start
    line = r.lines[0]
    assert line.blocked_reason is None and line.rule_seq is None and not r.incomplete
    assert line.charge_inr == line.sell_price_inr and "no row covers" in line.note


def test_every_blocked_item_is_listed():
    r = one_item(None, 10 * H, has_draft=True)
    assert [f for f in r.flags if f.code == "blocked" and f.component_id == "B-C01"]


# ---- second request (US5, labelled invented case)

def test_second_request_skips_inactive_items_and_reduces_paid():
    p = pol(pct(1, 0, True, 50))
    a = Item("B-C01", "activity", "trek", "SUP-T", "Bangkok", "Asia/Bangkok", Decimal(10000), START, START,
             is_active=False, policy=p)
    b = Item("B-C02", "activity", "tour", "SUP-T", "Bangkok", "Asia/Bangkok", Decimal(20000), START, START, policy=p)
    booking = Booking("B", 2, date(2026, 12, 20), (a, b), Decimal(30000), earlier_refunds_inr=Decimal(9500))
    r = price_request(Request("R2", START - timedelta(days=5), "ALL"), booking, pyt(), fx())
    assert r.lines[0].status == "already_cancelled"
    assert r.totals.cancelled_value == Decimal(20000) and r.totals.kept == Decimal(0)
    assert r.totals.paid == Decimal(20500)


def test_rupees_round_up_into_the_next_rupee():
    from engine.pricing import inr
    assert inr(Decimal("12345.9971")) == "₹12,346" and inr(Decimal("154.996")) == "₹155"
    assert inr(Decimal("693.50")) == "₹693.50" and inr(Decimal("-0.004")) == "₹0"
