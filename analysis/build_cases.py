"""Trace every cancellation case through the data and the supplier policies.

Usage: python -I build_cases.py <data_dir> <out_json>

Baseline method = the support team's own convention from worked_examples.md:
  * supplier % charges apply to our INR sell price
  * fixed supplier fees are converted at the request-date FX rate, capped at sell price
  * PYT fee is charged on the full value of cancelled services
Every place where the data or a policy leaves room for doubt is emitted as a flag,
and genuinely unknown charges are carried as a low/high range, never a silent guess.
"""
import csv, json, os, sys
from collections import defaultdict
from datetime import datetime, timedelta, date

DATA, OUT = sys.argv[1], sys.argv[2]
rd = lambda f: list(csv.DictReader(open(os.path.join(DATA, f), encoding="utf-8")))

# Fixed UTC offsets in hours. Valid for Nov 2026 - Jan 2027: no DST change in any of these zones.
TZ = {
    "Delhi": 5.5, "Mumbai": 5.5, "Chennai": 5.5, "Bengaluru": 5.5,
    "Bangkok": 7, "Phuket": 7, "Krabi": 7,
    "Singapore": 8, "Ubud": 8, "Seminyak": 8, "Denpasar": 8,
    "Paris": 1, "Interlaken": 1, "Amsterdam": 1, "Zurich": 1,
}
TZNAME = {5.5: "IST", 7: "ICT", 8: "SGT/WITA", 1: "CET"}
IST = 5.5

B = {r["booking_id"]: r for r in rd("bookings.csv")}
COMPS = defaultdict(list)
for c in rd("components.csv"):
    COMPS[c["booking_id"]].append(c)
PAYS = defaultdict(list)
for p in rd("payments.csv"):
    PAYS[p["booking_id"]].append(p)
FX = {(f["date"], f["currency"]): float(f["inr_per_unit"]) for f in rd("fx_rates.csv")}


def fx(cur, d):
    """INR per unit on date d. Returns (rate, date_used).

    If d has no rate, take the nearest earlier and nearest later dates and use the HIGHER
    of the two, so PYT never charges the customer less than a foreign-currency fee costs us.
    """
    if cur == "INR":
        return 1.0, d
    if (d, cur) in FX:
        return FX[(d, cur)], d
    dd = date.fromisoformat(d)
    cands = []
    for step in (-1, 1):
        for n in range(1, 10):
            k = (str(dd + timedelta(step * n)), cur)
            if k in FX:
                cands.append((FX[k], k[0]))
                break
    if not cands:
        raise KeyError((cur, d))
    return max(cands)


def to_utc(dt_naive, off):
    return dt_naive - timedelta(hours=off)


def fmt_lead(h):
    if h is None:
        return ""
    sign = "-" if h < 0 else ""
    h = abs(h)
    d, rem = divmod(round(h * 60), 24 * 60)
    hh, mm = divmod(rem, 60)
    parts = []
    if d: parts.append(f"{d}d")
    if hh or d: parts.append(f"{hh}h")
    if mm and d < 3: parts.append(f"{mm}m")
    return sign + " ".join(parts or ["0m"])


# ---------------------------------------------------------------- policy rules
# Each rule: f(ctx) -> dict(kind, frac|fixed, label, unknown)
#   kind: free | pct | fixed | unknown | used
# ctx: lead_h, days (lead_h/24), cal (calendar days, service-local), pax, dep_days (for SUP-105 alt)

def pct(p, label):
    return {"kind": "free" if p == 0 else "pct", "frac": p, "label": label}


def fixed(amount, cur, per, label):
    return {"kind": "fixed", "amount": amount, "cur": cur, "per": per, "label": label}


def unknown(label):
    return {"kind": "unknown", "label": label}


RULES = {
    "SUP-101": lambda c: pct(0, "3+ days before check-in: free") if c["days"] >= 3 else pct(1, "Within 3 days: 100%"),
    "SUP-102": lambda c: pct(0, "More than 7 days: free") if c["days"] > 7 else (pct(.5, "Between 7 and 3 days: 50%") if c["days"] >= 3 else pct(1, "Under 3 days: 100%")),
    "SUP-103": lambda c: pct(0, "10+ days: free") if c["days"] >= 10 else (pct(.5, "5 to 9 days: 50%") if c["days"] >= 5 else pct(1, "Under 5 days: 100%")),
    "SUP-104": lambda c: pct(0, "72h+ before 15:00 check-in: free") if c["lead_h"] >= 72 else pct(1, "Inside 72h: non-refundable"),
    "SUP-105": lambda c: pct(0, "7+ days before travel date: free") if c["days"] >= 7 else pct(1, "Inside 7 days: 100%"),
    "SUP-106": lambda c: pct(1, "Non-refundable rate"),
    "SUP-107": lambda c: pct(0, "5+ days before check-in: free") if c["days"] >= 5 else pct(1, "Within 5 days: 100%"),
    "SUP-108": lambda c: pct(0, "14+ days: free") if c["days"] >= 14 else (pct(.3, "13 to 7 days: 30%") if c["days"] >= 7 else pct(1, "Under 7 days: 100%")),
    # 'charges apply', no amount given: PYT ops ruled 100% within 7 days (ops ruling)
    "SUP-109": lambda c: pct(0, "Outside 7 days: no charge stated") if c["days"] >= 7 else pct(1, "Within 7 days: 100% (PYT ops ruling)"),
    "SUP-110": lambda c: pct(0, "2+ days before check-in: free") if c["days"] >= 2 else pct(1, "Within 2 days: 100%"),
    "SUP-201": lambda c: pct(0, "24h+ before start: full refund") if c["lead_h"] >= 24 else pct(1, "Inside 24h: no refund"),
    "SUP-202": lambda c: pct(1, "Non-refundable once booked"),
    "SUP-203": lambda c: pct(1, "Non-refundable once issued"),
    "SUP-204": lambda c: pct(0, "48h+ before visit: free") if c["lead_h"] >= 48 else pct(1, "Inside 48h: no refund"),
    "SUP-205": lambda c: pct(0, "2+ days before trek: full refund") if c["days"] >= 2 else pct(.5, "Within 2 days: 50% refund (=50% charge)"),
    "SUP-206": lambda c: pct(1, "Non-refundable"),
    "SUP-299": lambda c: pct(1, "Non-refundable (not in policy file; PYT ops ruling)"),
    "SUP-207": lambda c: pct(0, "24h+ before excursion: free") if c["lead_h"] >= 24 else pct(1, "Inside 24h: 100%"),
    "SUP-301": lambda c: pct(0, "24h+ before pickup: free") if c["lead_h"] >= 24 else fixed(1500, "THB", "transfer", "Inside 24h: THB 1,500 per transfer"),
    "SUP-302": lambda c: pct(0, "12h+ before pickup: free") if c["lead_h"] >= 12 else pct(1, "Inside 12h: no refund"),
    "SUP-303": lambda c: pct(0, "At least 1 day before transfer date: free") if c["cal"] >= 1 else pct(1, "Same-day: 100%"),
    "SUP-304": lambda c: pct(0, "48h+ before pickup: free") if c["lead_h"] >= 48 else pct(1, "Inside 48h: 100%"),
    "SUP-401": lambda c: pct(1, "Saver fare: non-refundable"),
    "SUP-402": lambda c: fixed(200, "SGD", "pax", "Before departure: SGD 200 per passenger"),
    "SUP-403": lambda c: fixed(150, "USD", "pax", "Before departure: USD 150 per passenger"),
    "SUP-404": lambda c: pct(0, "24h+ before departure: fully refundable") if c["lead_h"] > 24 else fixed(120, "EUR", "pax", "Inside 24h: EUR 120 per passenger"),
    "SUP-405": lambda c: pct(0, "72h+ before departure: free") if c["lead_h"] >= 72 else fixed(3500, "INR", "pax", "Inside 72h: INR 3,500 per passenger"),
    "SUP-406": lambda c: pct(1, "Value fare: non-refundable"),
    "SUP-407": lambda c: fixed(75, "EUR", "pax", "Before departure: EUR 75 per passenger"),
    "SUP-501": lambda c: pct(1, "Visa: always non-refundable (PYT ops ruling)"),
    "SUP-601": lambda c: pct(1, "Insurance: always non-refundable (PYT ops ruling)"),
}
DAY_BASED = {"SUP-101", "SUP-102", "SUP-103", "SUP-105", "SUP-107", "SUP-108", "SUP-109", "SUP-110", "SUP-205"}


def outcome_key(sid, ctx):
    r = RULES.get(sid)
    if not r:
        return "unknown"
    o = r(ctx)
    return o["label"]


def ctx_for(req_utc, req_ist_naive, svc_local, off, pax, dep_local_date=None):
    svc_utc = to_utc(svc_local, off)
    lead_h = (svc_utc - req_utc).total_seconds() / 3600
    req_local = req_utc + timedelta(hours=off)
    cal = (svc_local.date() - req_local.date()).days
    return {"lead_h": lead_h, "days": lead_h / 24, "cal": cal, "pax": pax}


def charge_inr(o, sell, cost, cur, pax, req_date, flags):
    """Return (low, high, detail) in INR for a rule outcome."""
    if o["kind"] == "free":
        return 0, 0, "No charge"
    if o["kind"] == "pct":
        v = round(sell * o["frac"])
        return v, v, f"{int(o['frac']*100)}% of sell price Rs {sell:,}"
    if o["kind"] == "unknown":
        return 0, sell, "Unknown: anywhere from Rs 0 to the full Rs {:,}".format(sell)
    if o["kind"] == "fixed":
        n = pax if o["per"] == "pax" else 1
        rate, used = fx(o["cur"], req_date)
        raw = o["amount"] * n * rate
        detail = f"{o['cur']} {o['amount']:,} x {n} = {o['cur']} {o['amount']*n:,}"
        if o["cur"] != "INR":
            detail += f" @ {rate:.4f} ({used}) = Rs {round(raw):,}"
            if used != req_date:
                flags.append({"t": "fx", "s": 2, "m": f"No FX rate for {req_date}. Used the higher of the neighbouring days' rates ({used}, {o['cur']} {rate:.4f}) so the fee is never under-recovered."})
        v = min(round(raw), sell)
        if round(raw) > sell:
            detail += f", capped at sell price Rs {sell:,}"
            flags.append({"t": "fee", "s": 2, "m": f"Fixed fee (Rs {round(raw):,}) is more than the sell price (Rs {sell:,}); capped."})
        if o["cur"] != "INR" and cur == "INR":
            flags.append({"t": "fee", "s": 1, "m": f"Contract is in INR but the fee is quoted in {o['cur']}: needs an FX conversion and a choice of date."})
        if o["cur"] == cur and o["amount"] * n > float(cost):
            flags.append({"t": "fee", "s": 2, "m": f"Fee {o['cur']} {o['amount']*n:,} is more than what the supplier charged us ({cur} {float(cost):,.0f})."})
        return v, v, detail
    raise ValueError(o)


def slab_fee(V):
    return round(min(V, 100000) * .05 + max(0, min(V, 200000) - 100000) * .03 + max(0, V - 200000) * .01)


# worked examples are all under Rs 1 lakh, so check the upper bands here
assert slab_fee(100000) == 5000 and slab_fee(100001) == 5000 and slab_fee(250000) == 8500 and slab_fee(912840) == 15128


def evaluate(case_id, booking_id, req_at, scope, reason, choice=None, team=None):
    b = B[booking_id]
    comps = COMPS[booking_id]
    pax = int(b["travellers"])
    req_naive = datetime.strptime(req_at, "%Y-%m-%d %H:%M")
    req_utc = to_utc(req_naive, IST)
    req_date = req_at[:10]
    sel_ids = None if scope == "ALL" else set(s.strip() for s in scope.replace(";", ",").split(","))
    cflags = []  # case-level flags
    out = []
    dep_date = b["departure_date"]

    for c in comps:
        f = []
        off = TZ[c["city"]]
        t = c["service_time_local"]
        timed = bool(t)
        svc_local = datetime.strptime(c["service_date"] + " " + (t or "00:00"), "%Y-%m-%d %H:%M")
        if c["type"] in ("visa", "insurance"):
            off = IST
        ctx = ctx_for(req_utc, req_naive, svc_local, off, pax)
        lead_h = ctx["lead_h"]
        selected = sel_ids is None or c["component_id"] in sel_ids
        nights = int(c["nights"]) if c["nights"] else None
        checkout = None
        if c["type"] == "hotel" and nights:
            checkout = svc_local.date() + timedelta(nights)
        status = "keep"
        if selected:
            status = "cancel"
            if lead_h < 0:
                status = "used"
                if c["type"] == "hotel" and checkout:
                    req_local_date = (req_utc + timedelta(hours=off)).date()
                    if checkout > req_local_date:
                        status = "instay"
        elif lead_h < 0:
            status = "past"
        sid = c["supplier_id"]
        sell = int(c["sell_price_inr"])
        rec = {
            "id": c["component_id"], "short": c["component_id"].split("-")[-1], "type": c["type"],
            "desc": c["description"], "sid": sid, "supplier": c["supplier_name"], "city": c["city"],
            "date": c["service_date"], "time": t, "tz": TZNAME[off], "nights": nights,
            "checkout": str(checkout) if checkout else None,
            "cost": c["supplier_cost"], "cur": c["supplier_currency"], "sell": sell,
            "status": status, "lead_h": round(lead_h, 2), "lead": fmt_lead(lead_h),
            "sort": to_utc(svc_local, off).strftime("%Y-%m-%dT%H:%M"),
            "rule": "", "detail": "", "lo": 0, "hi": 0, "flags": f,
        }
        if status in ("used", "instay", "past", "keep"):
            if status in ("used", "instay"):
                rec["detail"] = "Already used before the request: cannot be cancelled, not refundable"
                rec["lo"] = rec["hi"] = 0
                if status == "instay":
                    f.append({"t": "trip", "s": 3, "m": f"Guest is mid-stay (checked in {c['service_date']}, out {checkout}): unused nights are a separate question."})
            out.append(rec)
            continue
        if sid not in RULES:
            rec["rule"] = "Supplier not in supplier_policies.md"
            o = unknown(rec["rule"])
            f.append({"t": "policy", "s": 3, "m": f"{sid} {c['supplier_name']} has no policy on file. Charge cannot be determined."})
        else:
            o = RULES[sid](ctx)
            rec["rule"] = o["label"]
        if sid == "SUP-109" and o["kind"] == "pct":
            f.append({"t": "policy", "s": 1, "m": f"Policy says only 'charges apply within 7 days'. Charged at 100% per PYT ops ruling; the ruling's wording '100% refund' is read as a full charge because a refund would contradict 'charges apply'."})
        if sid == "SUP-299":
            f.append({"t": "policy", "s": 1, "m": "SUP-299 has no policy in supplier_policies.md. Treated as non-refundable per PYT ops ruling."})
        lo, hi, det = charge_inr(o, sell, c["supplier_cost"], c["supplier_currency"], pax, req_date, f)
        rec["lo"], rec["hi"], rec["detail"] = lo, hi, det
        rec["kind"] = o["kind"]

        # ---- sensitivity checks
        if sid in RULES and timed:
            # 1. time zone: what a naive IST-vs-local subtraction would decide
            naive_lead = (svc_local - req_naive).total_seconds() / 3600
            nctx = dict(ctx, lead_h=naive_lead, days=naive_lead / 24)
            if outcome_key(sid, nctx) != rec["rule"]:
                f.append({"t": "tz", "s": 3, "m": f"Time-zone trap: ignoring the zone gives {fmt_lead(naive_lead)} and '{outcome_key(sid, nctx)}'. Correct ({TZNAME[off]}) is {fmt_lead(lead_h)}: '{rec['rule']}'."})
            # 2. calendar days vs exact hours
            if sid in DAY_BASED:
                cctx = dict(ctx, days=ctx["cal"])
                if outcome_key(sid, cctx) != rec["rule"]:
                    f.append({"t": "days", "s": 2, "m": f"Counting calendar days ({ctx['cal']}) instead of hours ({fmt_lead(lead_h)}) flips it to '{outcome_key(sid, cctx)}'."})
            # 3. exact service time: does the outcome change anywhere within that day?
            keys = set()
            for hh in (0, 6, 12, 18, 23.99):
                s2 = datetime.combine(svc_local.date(), datetime.min.time()) + timedelta(hours=hh)
                keys.add(outcome_key(sid, ctx_for(req_utc, req_naive, s2, off, pax)))
            if len(keys) > 1:
                if c["type"] in ("hotel", "transfer", "activity") and t in ("12:00", "14:00"):
                    f.append({"t": "time", "s": 2, "m": f"Outcome depends on the exact service time, and {t} looks like a default value for this {c['type']}."})
                else:
                    f.append({"t": "time", "s": 1, "m": f"Outcome depends on the exact service time ({t} recorded)."})
            # 4. close call: exact distance to the nearest cut-off (binary search), within 6h
            base = rec["rule"]
            key_at = lambda l2: outcome_key(sid, dict(ctx, lead_h=l2, days=l2 / 24))
            best = None
            for sgn in (-1, 1):
                far = lead_h + sgn * 6
                if key_at(far) == base:
                    continue
                lo_, hi_ = 0.0, 6.0  # hours of shift: lo_ keeps base, hi_ flips
                for _ in range(40):
                    mid = (lo_ + hi_) / 2
                    if key_at(lead_h + sgn * mid) == base:
                        lo_ = mid
                    else:
                        hi_ = mid
                if best is None or hi_ < best[0]:
                    best = (hi_, sgn, key_at(lead_h + sgn * hi_ * 1.0001))
            if best:
                dh, sgn, k2 = best
                when = "later" if sgn < 0 else "earlier"
                f.append({"t": "close", "s": 3 if dh <= 1.01 else 2, "m": (f"Close call: {fmt_lead(dh)} from the cut-off. A request {fmt_lead(dh)} later would have been '{k2}'. Any processing delay changes the money." if sgn < 0 else f"Missed by {fmt_lead(dh)}: a request {fmt_lead(dh)} earlier would have been '{k2}'.")})
        if sid == "SUP-105":
            f.append({"t": "policy", "s": 1, "m": "'Travel date' read as hotel check-in date (PYT ops ruling)."})
        if sid == "SUP-303" and ctx["cal"] >= 1 and lead_h < 24:
            f.append({"t": "days", "s": 2, "m": "Under 24h away but on the previous calendar day: policy wording ('1 day before' vs 'same-day') leaves this gap."})
        if sid in ("SUP-103", "SUP-108"):
            lo_gap = {"SUP-103": 9, "SUP-108": 13}[sid]
            if lo_gap < ctx["days"] < lo_gap + 1:
                f.append({"t": "days", "s": 2, "m": f"{ctx['days']:.1f} days falls in the gap between the policy's bands ({lo_gap} and {lo_gap+1} days)."})
        if "Sunrise" in c["description"] and t and not t < "06:00":
            f.append({"t": "time", "s": 1, "m": f"A sunrise trek recorded at {t}: the service time is clearly a placeholder."})
        if "Night Walk" in c["description"] and t and t < "17:00":
            f.append({"t": "time", "s": 1, "m": f"A night walk recorded at {t}: the service time is clearly a placeholder."})
        out.append(rec)

    # ---- booking-level checks
    flights = [c for c in out if c["type"] == "flight"]
    outb = [c for c in flights if c["date"] == dep_date]
    if outb and outb[0]["time"] and outb[0]["time"] >= "20:00":
        same = [c["short"] for c in out if c["date"] == dep_date and c["type"] in ("transfer", "hotel")]
        if same:
            cflags.append({"t": "data", "s": 2, "m": f"Outbound flight leaves at {outb[0]['time']} on {dep_date}, but arrival {', '.join(same)} are dated the same day at 14:00/15:00, before take-off. Dates are likely off by one."})

    # orphaned components on partial cancellation
    if sel_ids is not None:
        for c in out:
            if c["status"] == "cancel" and c["type"] == "hotel":
                orphans = [o for o in out if o["status"] == "keep" and o["city"] == c["city"]]
                if orphans:
                    cflags.append({"t": "orphan", "s": 2, "m": f"Dropping the {c['city']} hotel leaves {', '.join(o['short']+' '+o['type'] for o in orphans)} in {c['city']} still booked. Ask whether they go too."})
        missing = sel_ids - {c["id"] for c in out}
        if missing:
            cflags.append({"t": "data", "s": 3, "m": f"Requested components not found: {', '.join(sorted(missing))}"})

    # payments
    pays = sorted(PAYS[booking_id], key=lambda p: p["payment_date"])
    paid_total = sum(int(p["amount_inr"]) for p in pays)
    paid_at_req = sum(int(p["amount_inr"]) for p in pays if p["payment_date"] <= req_date)
    total = int(b["total_value_inr"])
    if paid_at_req != paid_total:
        late = [p for p in pays if p["payment_date"] > req_date]
        cflags.append({"t": "pay", "s": 2, "m": f"Rs {sum(int(p['amount_inr']) for p in late):,} was paid on {late[0]['payment_date']}, after the request on {req_date}. Which balance counts? Was the request left unprocessed for days?"})
    if paid_total < total:
        cflags.append({"t": "pay", "s": 2, "m": f"Only an advance is paid: Rs {paid_total:,} of Rs {total:,} ({paid_total/total:.0%})."})

    # ---- money
    canc = [c for c in out if c["status"] == "cancel"]
    V = sum(c["sell"] for c in canc)
    chg_lo = sum(c["lo"] for c in canc)
    chg_hi = sum(c["hi"] for c in canc)
    kept = total - V  # used + kept services are still owed
    rate_flat = .05 if V <= 100000 else (.03 if V <= 200000 else .01)
    fee_flat = round(V * rate_flat)
    fee_slab = slab_fee(V)
    # Slab reading chosen: the flat reading is non-monotonic (Rs 1,00,000 -> 5,000 fee, Rs 1,00,001 -> 3,000)
    fee_lo = fee_hi = fee_slab
    money = {
        "total": total, "paid": paid_total, "paid_at_req": paid_at_req, "V": V, "kept": kept,
        "chg_lo": chg_lo, "chg_hi": chg_hi, "fee_flat": fee_flat, "fee_slab": fee_slab,
        "rate_flat": rate_flat,
        "ref_lo": paid_total - kept - chg_hi - fee_hi, "ref_hi": paid_total - kept - chg_lo - fee_lo,
        "cn_lo": paid_total - kept - chg_hi, "cn_hi": paid_total - kept - chg_lo,
    }
    if money["ref_lo"] < 0:
        cflags.append({"t": "neg", "s": 3, "m": f"Refund can go negative (down to Rs {money['ref_lo']:,}): the customer would owe us. The policy is silent on this."})
    if fee_flat != fee_slab:
        cflags.append({"t": "tier", "s": 1, "m": f"Fee charged on slabs: Rs {fee_slab:,}. A single rate on the whole amount would give Rs {fee_flat:,} ({rate_flat:.0%} of Rs {V:,}), but that reading lets a bigger cancellation pay a smaller fee."})
    if chg_hi > 0 and V and chg_lo == V:
        pass
    if canc and chg_lo == V and V > 0:
        cflags.append({"t": "neg", "s": 2, "m": "Everything being cancelled is non-refundable: the PYT fee is charged on money we are not returning."})

    events = [{"k": "booked", "date": b["booking_date"], "label": "Booked", "sort": b["booking_date"] + "T00:00"}]
    for p in pays:
        late = p["payment_date"] > req_date
        events.append({"k": "pay", "date": p["payment_date"], "amt": int(p["amount_inr"]), "mode": p["mode"], "late": late,
                       "sort": p["payment_date"] + ("T12:00" if late else "T00:01")})
    events.append({"k": "req", "date": req_date, "time": req_at[11:], "sort": to_utc(req_naive, IST).strftime("%Y-%m-%dT%H:%M")})

    return {
        "id": case_id, "booking": booking_id, "customer": b["customer"], "dest": b["destination"], "pax": pax,
        "booked": b["booking_date"], "dep": dep_date, "ret": b["return_date"], "req": req_at,
        "scope": scope, "reason": reason, "choice": choice, "team": team,
        "comps": out, "events": events, "money": money, "flags": cflags,
    }


cases = []
seen = {}
for r in rd("cancellation_requests.csv"):
    cs = evaluate(r["request_id"], r["booking_id"], r["requested_at_ist"], r["cancel"], r["reason"])
    key = (r["booking_id"], r["cancel"])
    if key in seen:
        prev = seen[key]
        gap = (datetime.strptime(r["requested_at_ist"], "%Y-%m-%d %H:%M") - datetime.strptime(prev[1], "%Y-%m-%d %H:%M"))
        cs["flags"].insert(0, {"t": "dup", "s": 3, "m": f"Duplicate of {prev[0]}: same booking, same scope, same reason, {int(gap.total_seconds()//60)} minutes later. Process once."})
        cs["dup_of"] = prev[0]
    seen[key] = (r["request_id"], r["requested_at_ist"])
    cs["kind"] = "request"
    cases.append(cs)

EX = [
    ("WE-1", "PYT-26102", "2026-12-03 11:00", "ALL", "Change of plans.", "refund", {"charges": 65310, "fee": 4530, "result": 20760}),
    ("WE-2", "PYT-26108", "2026-12-02 15:30", "PYT-26108-C06", "Dropping Phuket, extending Bangkok separately.", "refund", {"charges": 0, "fee": 2291, "result": 43529}),
    ("WE-3", "PYT-26114", "2026-12-05 10:10", "ALL", "Medical reasons.", "credit note", {"charges": 55415, "fee": 0, "result": 39395}),
    ("WE-4", "PYT-26115", "2026-12-01 09:45", "PYT-26115-C04", "Kids not keen on the theme park.", "refund", {"charges": 13870, "fee": 694, "result": -694}),
    ("WE-5", "PYT-26121", "2026-12-04 17:20", "PYT-26121-C06,PYT-26121-C05", "Skipping Krabi, will stay on in Bangkok on our own.", "refund", {"charges": 0, "fee": 1992, "result": 37858}),
]
for cid, bid, at, scope, reason, choice, team in EX:
    cs = evaluate(cid, bid, at, scope, reason, choice, team)
    cs["kind"] = "example"
    m = cs["money"]
    ours = m["cn_lo"] if choice == "credit note" else m["ref_lo"]
    cs["team"]["ours_charges"] = m["chg_lo"]
    cs["team"]["ours"] = ours
    cs["team"]["match"] = (m["chg_lo"] == m["chg_hi"] == team["charges"]) and ours == team["result"]
    cases.append(cs)

import re
def inr(n):
    neg = n < 0; n = abs(n); s = str(n)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:]); head = head[:-2]
        if head: parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-" if neg else "") + "₹" + s
def fix(t):
    return re.sub(r"Rs (-?[\d,]+)", lambda m: inr(int(m.group(1).replace(",", ""))), t)
def walk(o):
    if isinstance(o, dict):
        return {k: (fix(v) if isinstance(v, str) and k in ("m", "detail", "rule") else walk(v)) for k, v in o.items()}
    if isinstance(o, list):
        return [walk(x) for x in o]
    return o
cases = walk(cases)
NARR = json.load(open(os.path.join(os.path.dirname(os.path.abspath(OUT)), "narratives.json"), encoding="utf-8"))
for cs in cases:
    cs.update(NARR.get(cs["id"], {}))
json.dump(cases, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

# ---- console summary for review
for cs in cases:
    m = cs["money"]
    print(f"\n{cs['id']} {cs['booking']} {cs['dest']} pax={cs['pax']} req={cs['req']} scope={cs['scope']}")
    for c in cs["comps"]:
        if c["status"] == "keep":
            continue
        fl = " | ".join(x["t"] for x in c["flags"])
        print(f"   {c['short']} {c['type']:<9} {c['status']:<6} {c['lead']:>10}  {c['rule'][:44]:<44} {c['lo']:>8,}-{c['hi']:<8,} {fl}")
    print(f"   V={m['V']:,} chg={m['chg_lo']:,}-{m['chg_hi']:,} fee flat={m['fee_flat']:,} slab={m['fee_slab']:,} paid={m['paid']:,} kept={m['kept']:,} refund={m['ref_lo']:,}..{m['ref_hi']:,} CN={m['cn_lo']:,}..{m['cn_hi']:,}")
    for x in cs["flags"]:
        print(f"   * [{x['t']}] {x['m']}")
    if cs.get("team"):
        print(f"   TEAM: {cs['team']}")
