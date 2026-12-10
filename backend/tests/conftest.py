"""Loads the sample data (data/) and seed policies into engine types for the tests."""
import csv
import json
import re
from collections import defaultdict
from datetime import date, datetime, time
from decimal import Decimal
from functools import cache
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from engine.timing import service_window
from engine.types import Booking, Item, Policy, Request, Rule

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
SEED = ROOT / "backend" / "seed" / "policies.json"
IST = ZoneInfo("Asia/Kolkata")

CITY_TZ = {c: "Asia/Kolkata" for c in ("Delhi", "Mumbai", "Chennai", "Bengaluru")}
CITY_TZ |= {c: "Asia/Bangkok" for c in ("Bangkok", "Phuket", "Krabi")}
CITY_TZ |= {"Singapore": "Asia/Singapore", "Ubud": "Asia/Makassar", "Seminyak": "Asia/Makassar",
            "Denpasar": "Asia/Makassar", "Paris": "Europe/Paris", "Interlaken": "Europe/Zurich",
            "Zurich": "Europe/Zurich", "Amsterdam": "Europe/Amsterdam"}


def rows(name):
    with open(DATA / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def to_policy(supplier_id, p):
    rules = tuple(Rule(
        seq=r["seq"], cutoff=r["cutoff"], includes_cutoff=r["includes_cutoff"], charge_type=r["charge_type"],
        charge_percent=None if r.get("charge_percent") is None else Decimal(str(r["charge_percent"])),
        fee_amount=None if r.get("fee_amount") is None else Decimal(str(r["fee_amount"])),
        fee_currency=r.get("fee_currency"), fee_unit=r.get("fee_unit"),
        source_quote=r["source_quote"], flag=r.get("flag")) for r in p["rules"])
    return Policy(id=f"{supplier_id}-v{p['version_no']}", supplier_id=supplier_id, version_no=p["version_no"],
                  status=p["status"], cutoff_unit=p["cutoff_unit"], rules=rules, reviewer_note=p["reviewer_note"])


@cache
def seed():
    return json.loads(SEED.read_text(encoding="utf-8"))


@cache
def policies():
    return {sid: to_policy(sid, p) for sid, p in seed()["suppliers"].items()}


@cache
def pyt():
    return to_policy("PYT", seed()["PYT"])


@cache
def fx():
    return {(date.fromisoformat(r["date"]), r["currency"]): Decimal(r["inr_per_unit"]) for r in rows("fx_rates.csv")}


@cache
def policy_texts():
    """Supplier id -> policy text (the source the quotes must be found in)."""
    md = (DATA / "supplier_policies.md").read_text(encoding="utf-8")
    out = {}
    for blk in md.split("\n## ")[1:]:
        sid = blk.split(" - ", 1)[0].strip()
        out[sid] = re.search(r"Contract currency: \w+\s*\n(.*)", blk, re.S).group(1)
    return out


@cache
def contract_currency():
    md = (DATA / "supplier_policies.md").read_text(encoding="utf-8")
    return dict(re.findall(r"## (SUP-\d+) - .+\n\nType: \w+\s*\nContract currency: (\w+)", md))


def make_item(c, pols=None):
    tz = CITY_TZ[c["city"]]
    t = time.fromisoformat(c["service_time_local"]) if c["service_time_local"] else None
    nights = int(c["nights"]) if c["nights"] else None
    start, end = service_window(date.fromisoformat(c["service_date"]), t, nights, c["type"], tz)
    return Item(component_id=c["component_id"], type=c["type"], description=c["description"],
                supplier_id=c["supplier_id"], city=c["city"], timezone=tz,
                sell_price_inr=Decimal(c["sell_price_inr"]), starts_at=start, ends_at=end,
                policy=(pols if pols is not None else policies()).get(c["supplier_id"]))


@cache
def bookings():
    comps, paid = defaultdict(list), defaultdict(Decimal)
    for c in rows("components.csv"):
        comps[c["booking_id"]].append(make_item(c))
    for p in rows("payments.csv"):
        paid[p["booking_id"]] += Decimal(p["amount_inr"])
    return {b["booking_id"]: Booking(booking_id=b["booking_id"], travellers=int(b["travellers"]),
                                     departure_date=date.fromisoformat(b["departure_date"]),
                                     items=tuple(comps[b["booking_id"]]), payments_total_inr=paid[b["booking_id"]])
            for b in rows("bookings.csv")}


def parse_scope(s):
    return "ALL" if s.strip() == "ALL" else frozenset(x.strip() for x in re.split(r"[;,]", s) if x.strip())


@cache
def cases():
    """Case id -> (Request, Booking) for WE-1..WE-5 and CR-9001..CR-9021."""
    data = json.loads((ROOT / "analysis" / "cases.json").read_text(encoding="utf-8"))
    return {c["id"]: (Request(c["id"], datetime.strptime(c["req"], "%Y-%m-%d %H:%M").replace(tzinfo=IST),
                              parse_scope(c["scope"])), bookings()[c["booking"]]) for c in data}


@pytest.fixture
def case():
    return lambda case_id: cases()[case_id]
