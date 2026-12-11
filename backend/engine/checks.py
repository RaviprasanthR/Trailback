"""check_policy: approval checks for a policy version's rows (FR-016..FR-018, design doc B5)."""
import re

from .types import CheckResult, Policy

PYT = "PYT"


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def check_policy(policy: Policy, source_text: str, contract_currency: str | None,
                 fx_currencies: set[str]) -> CheckResult:
    """A version can be approved only when every check passes. contract_currency is None for PYT."""
    fails: list[tuple[int | None, str]] = []
    added: list[tuple[int, str]] = []
    is_pyt = policy.supplier_id == PYT
    rules = sorted(policy.rules, key=lambda r: r.seq)
    text = _norm(source_text)

    if is_pyt != (policy.cutoff_unit == "inr"):
        fails.append((None, "cutoff unit must be 'inr' for PYT and 'seconds' or 'calendar_days' for suppliers"))
    if not rules:
        fails.append((None, "no rows"))
        return CheckResult(False, fails, added)

    for prev, rule in zip(rules, rules[1:]):
        if rule.cutoff >= prev.cutoff:
            fails.append((rule.seq, f"row {rule.seq}: cutoff must be lower than row {prev.seq}"))
    if rules[-1].cutoff != 0 or not rules[-1].includes_cutoff:
        fails.append((rules[-1].seq, "last row must cover up to the start (cutoff 0, included)"))

    for r in rules:
        if r.charge_type == "unknown":
            fails.append((r.seq, f"row {r.seq}: charge not set"))
        elif r.charge_type == "percent":
            if r.charge_percent is None or not 0 <= r.charge_percent <= 100:
                fails.append((r.seq, f"row {r.seq}: percent must be 0–100"))
        elif r.charge_type == "fixed":
            if is_pyt:
                fails.append((r.seq, f"row {r.seq}: PYT fee rows must be percentages"))
            elif not (r.fee_amount and r.fee_amount > 0 and r.fee_currency and r.fee_unit in ("per_item", "per_passenger")):
                fails.append((r.seq, f"row {r.seq}: fixed fee needs amount, currency and unit"))
            else:
                if r.fee_currency != "INR" and r.fee_currency not in fx_currencies:
                    fails.append((r.seq, f"row {r.seq}: no FX rates for {r.fee_currency}"))
                if contract_currency and r.fee_currency != contract_currency and not r.flag:
                    added.append((r.seq, f"fee currency {r.fee_currency} differs from contract currency {contract_currency}"))
        else:
            fails.append((r.seq, f"row {r.seq}: unknown charge type '{r.charge_type}'"))
        if not r.source_quote or _norm(r.source_quote) not in text:
            fails.append((r.seq, f"row {r.seq}: quote not found in the policy text"))

    if (any(r.flag for r in rules) or added) and not (policy.reviewer_note or "").strip():
        fails.append((None, "flags need a reviewer note"))
    return CheckResult(not fails, fails, added)
