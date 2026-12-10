"""The 26 golden cases (spec 001 table) and US1 acceptance scenarios."""
from decimal import Decimal

import pytest

from conftest import cases, pyt, fx
from engine import price_request

# case: paid, kept, cancelled value, supplier charges, PYT fee, credit note option, refund
GOLDEN = {
    "WE-1": (90600, 0, 90600, 65310, 4530, 25290, 20760),
    "WE-2": (161580, 115760, 45820, 0, 2291, 45820, 43529),
    "WE-3": (94810, 0, 94810, 55415, 4740, 39395, 34655),
    "WE-4": (198290, 184420, 13870, 13870, 694, 0, -694),
    "WE-5": (100640, 60790, 39850, 0, 1992, 39850, 37858),
    "CR-9001": (150210, 136530, 13680, 0, 684, 13680, 12996),
    "CR-9002": (912840, 0, 912840, 141929, 15128, 770911, 755783),
    "CR-9003": (452430, 0, 452430, 93640, 10524, 358790, 348266),
    "CR-9004": (234550, 0, 234550, 111548, 8346, 123002, 114656),
    "CR-9005": (234550, 0, 234550, 111548, 8346, 123002, 114656),
    "CR-9006": (216120, 0, 216120, 44183, 8161, 171937, 163776),
    "CR-9007": (94990, 0, 379960, 172624, 9800, -77634, -87434),
    "CR-9008": (75940, 0, 189860, 40560, 7696, 35380, 27684),
    "CR-9009": (170460, 0, 170460, 115610, 7114, 54850, 47736),
    "CR-9010": (190260, 87700, 102560, 88384, 5077, 14176, 9099),
    "CR-9011": (104330, 0, 347780, 225995, 9478, -121665, -131143),
    "CR-9012": (449230, 432900, 16330, 16330, 816, 0, -816),
    "CR-9013": (473030, 0, 473030, 117928, 10730, 355102, 344372),
    "CR-9014": (196120, 0, 196120, 74090, 7884, 122030, 114146),
    "CR-9015": (278480, 0, 278480, 76150, 8785, 202330, 193545),
    "CR-9016": (174130, 0, 174130, 136419, 7224, 37711, 30487),
    "CR-9017": (377120, 330110, 47010, 0, 2350, 47010, 44660),
    "CR-9018": (137750, 0, 459160, 162115, 10592, -24365, -34957),
    "CR-9019": (507550, 0, 507550, 226672, 11076, 280878, 269802),
    "CR-9020": (181310, 167520, 13790, 13790, 690, 0, -690),
    "CR-9021": (547270, 0, 547270, 105439, 11473, 441831, 430358),
}


def price(case_id):
    request, booking = cases()[case_id]
    return price_request(request, booking, pyt(), fx())


@pytest.mark.parametrize("case_id", GOLDEN)
def test_golden_totals(case_id):
    t = price(case_id).totals
    got = (t.paid, t.kept, t.cancelled_value, t.supplier_charges, t.pyt_fee, t.credit_note_option, t.refund)
    assert got == tuple(Decimal(v) for v in GOLDEN[case_id])


def line(result, suffix):
    return next(l for l in result.lines if l.component_id.endswith(suffix))


def test_we3_hotels_take_the_50_percent_rows():
    charges = {l.charge_inr for l in price("WE-3").lines if l.status == "cancel"}
    assert {Decimal(15185), Decimal(8910)} <= charges


def test_cr9020_lead_is_23_hours_and_charged_in_full():
    r = price("CR-9020")
    cancelled = [l for l in r.lines if l.status == "cancel"]
    assert [l.lead_seconds for l in cancelled] == [23 * 3600]
    assert cancelled[0].charge_inr == Decimal(13790)


def test_cr9010_used_items_count_as_kept():
    r = price("CR-9010")
    used = [l for l in r.lines if l.status in ("used", "instay")]
    assert sum(l.sell_price_inr for l in used) == Decimal(87700)
    assert all(l.rule_seq is None for l in used)


def test_cr9014_no_policy_on_file_is_non_refundable_with_a_note():
    r = price("CR-9014")
    kayak = next(l for l in r.lines if l.supplier_id == "SUP-299")
    assert kayak.charge_inr == kayak.sell_price_inr
    assert "no policy on file" in kayak.note
    assert not r.incomplete
