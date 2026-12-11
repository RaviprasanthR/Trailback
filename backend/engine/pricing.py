"""price_request: item status, policy row, charge, PYT fee slabs and totals (spec 001, design doc A5)."""
from collections.abc import Mapping
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal
from zoneinfo import ZoneInfo

from .timing import lead_days, lead_seconds
from .types import Booking, Flag, Item, ItemLine, Policy, Request, Result, Rule, Totals

IST = ZoneInfo("Asia/Kolkata")
ZERO = Decimal(0)
FX_SEARCH_DAYS = 10  # how far either side of a missing date to look for a rate


def round_rupee(x: Decimal) -> Decimal:
    return x.quantize(Decimal(1), rounding=ROUND_HALF_EVEN)


def inr(x: Decimal) -> str:
    """Indian digit grouping: 234550 -> '2,34,550'; keeps paise when present."""
    x = x.quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)  # first, so 0.996 carries into the rupee
    sign, x = ("-" if x < 0 else ""), abs(x)
    whole, frac = divmod(x, 1)
    s = str(int(whole))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = ",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1])
        s = f"{head},{tail}"
    paise = f".{int((frac * 100).quantize(Decimal(1))):02d}" if frac else ""
    return f"₹{sign}{s}{paise}"


def num(x: Decimal) -> str:
    return f"{x:,.2f}".rstrip("0").rstrip(".")


def pick_rule(policy: Policy, lead: int) -> Rule | None:
    """First row in seq order where lead > cutoff, or lead == cutoff and the row includes it."""
    for rule in sorted(policy.rules, key=lambda r: r.seq):
        if lead > rule.cutoff or (lead == rule.cutoff and rule.includes_cutoff):
            return rule
    return None


def fx_rate(fx: Mapping[tuple[date, str], Decimal], currency: str, day: date) -> tuple[Decimal, date] | None:
    """Rate on `day`; if missing, the higher of the nearest earlier and later rates (A5.2)."""
    if (day, currency) in fx:
        return fx[(day, currency)], day
    found = []
    for step in (-1, 1):
        for n in range(1, FX_SEARCH_DAYS + 1):
            d = day + timedelta(days=step * n)
            if (d, currency) in fx:
                found.append((fx[(d, currency)], d))
                break
    return max(found) if found else None


def describe_rule(rule: Rule, unit: str) -> str:
    if unit == "calendar_days":
        when = f"{rule.cutoff} or more calendar day(s) before" if rule.includes_cutoff else f"more than {rule.cutoff} calendar day(s) before"
    else:
        h = Decimal(rule.cutoff) / 3600
        when = f"{num(h)} h or more before" if rule.includes_cutoff else f"more than {num(h)} h before"
    if rule.cutoff == 0:
        when = "up to the start"
    if rule.charge_type == "percent":
        charge = f"{num(rule.charge_percent)}% charge"
    else:
        charge = f"{rule.fee_currency} {num(rule.fee_amount)} {rule.fee_unit.replace('_', ' ')}"
    return f"row {rule.seq}: {when} → {charge}"


def lead_text(seconds: int) -> str:
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    return f"{d}d {h}h {rem // 60}m" if d else f"{h}h {rem // 60}m"


def status_of(item: Item, request: Request) -> tuple[str, str]:
    in_scope = request.scope == "ALL" or item.component_id in request.scope
    started = request.requested_at >= item.starts_at
    if not item.is_active:
        return "already_cancelled", "Already cancelled by an earlier decided request"
    if not in_scope:
        return ("past", "Not in this request; already happened") if started else ("keep", "Not in this request; stays booked")
    if not started:
        return "cancel", "Cancelled by this request"
    if item.type == "hotel" and request.requested_at < item.ends_at:
        return "instay", "Guest already checked in: cannot be cancelled, not refundable"
    return "used", "Already used before the request: cannot be cancelled, not refundable"


def charge_line(line: ItemLine, item: Item, rule: Rule, travellers: int, req_day: date,
                fx: Mapping[tuple[date, str], Decimal], flags: list[Flag]) -> None:
    sell = item.sell_price_inr
    if rule.charge_type == "percent":
        exact = sell * rule.charge_percent / 100
        charge = round_rupee(exact)
        line.working = f"{num(rule.charge_percent)}% of {inr(sell)} = {inr(exact)}" + (f" → {inr(charge)}" if exact != charge else "")
    elif rule.charge_type == "fixed":
        qty = travellers if rule.fee_unit == "per_passenger" else 1
        basis = f"{qty} passenger{'s' if qty != 1 else ''}" if rule.fee_unit == "per_passenger" else f"{qty} item"
        total = rule.fee_amount * qty
        head = f"{rule.fee_currency} {num(rule.fee_amount)} × {basis} = {rule.fee_currency} {num(total)}"
        if rule.fee_currency == "INR":
            exact = total
            line.working = head
        else:
            found = fx_rate(fx, rule.fee_currency, req_day)
            if found is None:
                line.blocked_reason = f"no FX rate for {rule.fee_currency}"
                return
            rate, used = found
            exact = total * rate
            line.fx_date_used = used
            head += f" @ {rate} ({used.isoformat()}) = {inr(exact)}"
            if used != req_day:
                flags.append(Flag("fx_neighbour", f"No {rule.fee_currency} rate for {req_day}; used the higher neighbouring rate ({used}).", item.component_id))
            line.working = head
        charge = round_rupee(exact)
        if exact != charge:
            line.working += f" → {inr(charge)}"
        if charge > sell:
            line.working += f", capped at the item price {inr(sell)} (uncapped {inr(charge)})"
            line.capped, charge = True, sell
            flags.append(Flag("capped", f"Fee {inr(exact)} is more than the item price; capped at {inr(sell)}.", item.component_id))
    else:  # "unknown" never reaches an approved policy; refuse to guess
        line.blocked_reason = "policy rows incomplete"
        return
    line.exact_charge, line.charge_inr = exact, charge


def pyt_fee(value: Decimal, policy: Policy) -> tuple[Decimal, str]:
    """PYT's fee rows applied as slabs (A5.8): each row's percent on the part above its cutoff."""
    exact, parts, upper = ZERO, [], None
    for rule in sorted(policy.rules, key=lambda r: r.cutoff, reverse=True):
        part = max(ZERO, (value if upper is None else min(value, upper)) - rule.cutoff)
        if part:
            exact += part * rule.charge_percent / 100
            parts.append(f"{num(rule.charge_percent)}% of {inr(part)}")
        upper = Decimal(rule.cutoff)
    fee = round_rupee(exact)
    working = (" + ".join(parts) or "nothing cancelled") + f" = {inr(exact)}" + (f" → {inr(fee)}" if exact != fee else "")
    return fee, working


def price_request(request: Request, booking: Booking, pyt_policy: Policy,
                  fx: Mapping[tuple[date, str], Decimal]) -> Result:
    """Pure: same inputs, same Result. Blocked items get no charge and make the result incomplete."""
    if request.requested_at.tzinfo is None:
        raise ValueError("requested_at must be timezone-aware")
    req_day = request.requested_at.astimezone(IST).date()
    lines, flags, versions = [], [], {}

    for item in booking.items:
        status, reason = status_of(item, request)
        line = ItemLine(item.component_id, item.description, item.supplier_id, status, reason, item.sell_price_inr)
        lines.append(line)
        if status == "instay":
            flags.append(Flag("mid_stay", f"Guest is mid-stay at {item.description}; unused nights are not refunded.", item.component_id))
        if status != "cancel":
            continue
        line.lead_seconds = lead_seconds(item.starts_at, request.requested_at)
        line.lead_text = (f"{lead_text(line.lead_seconds)} before the start "
                          f"({item.starts_at:%Y-%m-%d %H:%M} {item.starts_at.tzname()} / "
                          f"{item.starts_at.astimezone(IST):%Y-%m-%d %H:%M} IST)")
        policy = item.policy
        if policy is None:
            if item.supplier_has_draft:
                line.blocked_reason = f"policy for {item.supplier_id} is awaiting approval"
            else:
                line.note = "no policy on file: charged as non-refundable"
                line.exact_charge = line.charge_inr = item.sell_price_inr
                line.working = f"100% of {inr(item.sell_price_inr)} (no policy on file)"
                flags.append(Flag("no_policy", f"{item.supplier_id} has no policy on file; {item.description} charged as non-refundable.", item.component_id))
        else:
            if policy.cutoff_unit == "calendar_days":
                line.lead_days = lead_days(item.starts_at, request.requested_at, item.timezone)
                lead = line.lead_days
            else:
                lead = line.lead_seconds
            rule = pick_rule(policy, lead)
            if rule is None:  # after the last row ends: charged in full
                line.policy_id, line.version_no = policy.id, policy.version_no
                versions[item.supplier_id] = policy.version_no
                line.note = "no row covers this time: charged in full"
                line.exact_charge = line.charge_inr = item.sell_price_inr
                line.working = f"100% of {inr(item.sell_price_inr)} (no row covers this time)"
            else:
                line.policy_id, line.version_no, line.rule_seq = policy.id, policy.version_no, rule.seq
                line.rule_text, line.source_quote = describe_rule(rule, policy.cutoff_unit), rule.source_quote
                versions[item.supplier_id] = policy.version_no
                charge_line(line, item, rule, booking.travellers, req_day, fx, flags)
        if line.blocked_reason:
            flags.append(Flag("blocked", f"{item.description}: {line.blocked_reason}", item.component_id))

    cancelled = [l for l in lines if l.status == "cancel"]
    cancelled_value = sum((l.sell_price_inr for l in cancelled), ZERO)
    kept = sum((l.sell_price_inr for l in lines if l.status in ("keep", "past", "used", "instay")), ZERO)
    charges = sum((l.charge_inr for l in cancelled if l.charge_inr is not None), ZERO)
    paid = booking.payments_total_inr - booking.earlier_refunds_inr
    fee, fee_working = pyt_fee(cancelled_value, pyt_policy)
    credit = paid - kept - charges
    refund = credit - fee
    versions["PYT"] = pyt_policy.version_no

    if refund < 0:
        flags.append(Flag("balance_due", f"The customer owes {inr(-refund)}; shown as a balance due, not set to zero."))
    if cancelled and fee and charges == cancelled_value:
        flags.append(Flag("fee_on_non_refundable", "Everything cancelled was non-refundable anyway; the PYT fee is charged on money not being returned."))
    if req_day > booking.departure_date:
        flags.append(Flag("after_departure", "The request came after the trip had started."))

    totals = Totals(paid, kept, cancelled_value, charges, fee, fee_working, credit, refund, max(ZERO, -refund))
    incomplete = any(l.blocked_reason for l in lines)
    return Result(request.request_id, lines, totals, flags, incomplete, versions)
