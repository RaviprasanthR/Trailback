"""Every cutoff in the seed policies: exactly at, one minute before and one minute after."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from conftest import fx, policies, pyt
from engine import price_request
from engine.timing import service_window
from engine.types import Booking, Item, Request

START = datetime(2026, 12, 28, 10, 0, tzinfo=ZoneInfo("Asia/Bangkok"))


def rule_for(policy, lead_seconds, start=START, tz="Asia/Bangkok"):
    item = Item("B-C01", "activity", "x", policy.supplier_id, "City", tz, Decimal(100000), start, start, policy=policy)
    booking = Booking("B", 2, start.date(), (item,), Decimal(100000))
    return price_request(Request("R", start - timedelta(seconds=lead_seconds), "ALL"), booking, pyt(), fx()).lines[0].rule_seq


CUTOFFS = [(sid, r) for sid, p in policies().items() if p.cutoff_unit == "seconds" for r in p.rules if r.cutoff]


@pytest.mark.parametrize("sid,rule", CUTOFFS, ids=lambda x: x if isinstance(x, str) else f"row{x.seq}")
def test_cutoff_boundaries(sid, rule):
    p = policies()[sid]
    assert rule_for(p, rule.cutoff + 60) == rule.seq
    assert rule_for(p, rule.cutoff) == (rule.seq if rule.includes_cutoff else rule.seq + 1)
    assert rule_for(p, rule.cutoff - 60) == rule.seq + 1


def test_calendar_days_sup_303():
    tz = "Asia/Makassar"
    start, _ = service_window(date(2027, 1, 4), time(10, 0), None, "transfer", tz)
    p = policies()["SUP-303"]
    day_before = start - datetime(2027, 1, 3, 23, 59, tzinfo=ZoneInfo(tz))
    same_day = start - datetime(2027, 1, 4, 0, 1, tzinfo=ZoneInfo(tz))
    assert rule_for(p, int(day_before.total_seconds()), start, tz) == 1
    assert rule_for(p, int(same_day.total_seconds()), start, tz) == 2


def test_sup_104_counts_72_hours_back_from_15_00():
    tz = "Asia/Singapore"
    start, _ = service_window(date(2026, 12, 8), time(15, 0), 2, "hotel", tz)
    assert rule_for(policies()["SUP-104"], 72 * 3600, start, tz) == 1  # "up to 72 hours" includes it
    assert rule_for(policies()["SUP-104"], 72 * 3600 - 60, start, tz) == 2
