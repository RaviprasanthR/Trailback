"""Load the sample data and the seeded policy rows (design doc B6). Run: python -m app.seed"""
import csv
import json
import re
from functools import cache
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from engine.timing import service_window

from .models import (Booking, CancellationRequest, City, Component, FxRate, Payment, PolicyRule, Supplier,
                     SupplierPolicy)
from .service import mark_duplicates

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
POLICIES = ROOT / "backend" / "seed" / "policies.json"
IST = ZoneInfo("Asia/Kolkata")
SEEDED_BY = "seed"

# shortcut: the sample data names cities without zones; a city added later needs a row here (or in `cities`)
CITY_TZ = {c: "Asia/Kolkata" for c in ("Delhi", "Mumbai", "Chennai", "Bengaluru")}
CITY_TZ |= {c: "Asia/Bangkok" for c in ("Bangkok", "Phuket", "Krabi")}
CITY_TZ |= {"Singapore": "Asia/Singapore", "Ubud": "Asia/Makassar", "Seminyak": "Asia/Makassar",
            "Denpasar": "Asia/Makassar", "Paris": "Europe/Paris", "Interlaken": "Europe/Zurich",
            "Zurich": "Europe/Zurich", "Amsterdam": "Europe/Amsterdam"}


@cache
def policy_texts() -> dict[str, str]:
    """Supplier id -> its policy text in the data pack (the source its quotes are checked against)."""
    md = (DATA / "supplier_policies.md").read_text(encoding="utf-8")
    out = {}
    for blk in md.split("\n## ")[1:]:
        sid = blk.split(" - ", 1)[0].strip()
        out[sid] = re.search(r"Contract currency: \w+\s*\n(.*)", blk, re.S).group(1)
    return out


def rows(name):
    with open(DATA / name, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def add_policy(session, supplier_id, p, source_text):
    policy = SupplierPolicy(supplier_id=supplier_id, version_no=p["version_no"], status=p["status"],
                            cutoff_unit=p["cutoff_unit"], reviewer_note=p["reviewer_note"], created_by=SEEDED_BY,
                            approved_by=SEEDED_BY, approved_at=datetime.now(IST), source_filename="data-pack",
                            source_text=source_text)
    policy.rules = [PolicyRule(seq=r["seq"], cutoff=r["cutoff"], includes_cutoff=r["includes_cutoff"],
                               charge_type=r["charge_type"], charge_percent=r.get("charge_percent"),
                               fee_amount=r.get("fee_amount"), fee_currency=r.get("fee_currency"),
                               fee_unit=r.get("fee_unit"), source_quote=r["source_quote"], flag=r.get("flag"))
                    for r in p["rules"]]
    session.add(policy)
    return policy


def seed(session: Session) -> None:
    """Idempotent: loads everything once, then only re-runs the duplicate scan."""
    if session.scalar(select(Booking.booking_id).limit(1)) is None:
        load(session)
    mark_duplicates(session, SEEDED_BY)
    session.flush()


def load(session: Session) -> None:
    components = rows("components.csv")
    session.add_all(City(name=c, timezone=CITY_TZ[c]) for c in sorted({c["city"] for c in components}))

    policies = json.loads(POLICIES.read_text(encoding="utf-8"))
    pyt = policies["PYT"]
    session.add(Supplier(supplier_id="PYT", name=pyt["name"], service_type=pyt["service_type"],
                         contract_currency=pyt["contract_currency"]))
    add_policy(session, "PYT", pyt, (DATA / "pyt_cancellation_policy.md").read_text(encoding="utf-8"))
    version = {}
    for sid, p in policies["suppliers"].items():
        session.add(Supplier(supplier_id=sid, name=p["name"], service_type=p["service_type"],
                             contract_currency=p["contract_currency"]))
        version[sid] = add_policy(session, sid, p, policy_texts()[sid])
    for c in components:  # suppliers with no policy on file (SUP-299)
        if c["supplier_id"] not in version and session.get(Supplier, c["supplier_id"]) is None:
            session.add(Supplier(supplier_id=c["supplier_id"], name=c["supplier_name"], service_type=c["type"],
                                 contract_currency=c["supplier_currency"]))
    session.flush()

    session.add_all(Booking(booking_id=b["booking_id"], customer=b["customer"], destination=b["destination"],
                            travellers=int(b["travellers"]), booking_date=date.fromisoformat(b["booking_date"]),
                            departure_date=date.fromisoformat(b["departure_date"]),
                            return_date=date.fromisoformat(b["return_date"]),
                            total_value_inr=Decimal(b["total_value_inr"])) for b in rows("bookings.csv"))
    session.flush()
    for c in components:
        service_time = time.fromisoformat(c["service_time_local"]) if c["service_time_local"] else None
        nights = int(c["nights"]) if c["nights"] else None
        service_date = date.fromisoformat(c["service_date"])
        starts_at, ends_at = service_window(service_date, service_time, nights, c["type"], CITY_TZ[c["city"]])
        policy = version.get(c["supplier_id"])
        session.add(Component(
            component_id=c["component_id"], booking_id=c["booking_id"], supplier_id=c["supplier_id"], city=c["city"],
            type=c["type"], description=c["description"], service_date=service_date,
            service_time_local=service_time, nights=nights, supplier_cost=Decimal(c["supplier_cost"]),
            supplier_currency=c["supplier_currency"], sell_price_inr=Decimal(c["sell_price_inr"]),
            policy_id=policy.id if policy else None, starts_at=starts_at, ends_at=ends_at))
    session.add_all(Payment(id=p["payment_id"], booking_id=p["booking_id"],
                            payment_date=date.fromisoformat(p["payment_date"]), amount_inr=Decimal(p["amount_inr"]),
                            mode=p["mode"]) for p in rows("payments.csv"))
    session.add_all(FxRate(rate_date=date.fromisoformat(r["date"]), currency=r["currency"],
                           inr_per_unit=Decimal(r["inr_per_unit"])) for r in rows("fx_rates.csv"))
    session.add_all(CancellationRequest(
        request_id=r["request_id"], booking_id=r["booking_id"],
        requested_at=datetime.strptime(r["requested_at_ist"], "%Y-%m-%d %H:%M").replace(tzinfo=IST),
        scope=r["cancel"].replace(";", ","), reason=r["reason"], status="open")
        for r in rows("cancellation_requests.csv"))
    session.flush()


if __name__ == "__main__":
    from .db import Base, SessionLocal, engine
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        seed(s)
        s.commit()
    print("seeded")
