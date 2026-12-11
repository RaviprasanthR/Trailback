"""Approval checks for policy rows (FR-016..FR-018)."""
from dataclasses import replace
from decimal import Decimal

import pytest

from conftest import DATA, contract_currency, fx, policies, policy_texts, pyt
from engine import check_policy

FX_CURRENCIES = {c for _, c in fx()}
PYT_TEXT = (DATA / "pyt_cancellation_policy.md").read_text(encoding="utf-8")


def check(policy, text=None, contract="__lookup__"):
    if contract == "__lookup__":
        contract = contract_currency().get(policy.supplier_id)
    return check_policy(policy, policy_texts()[policy.supplier_id] if text is None else text, contract, FX_CURRENCIES)


def messages(result):
    return " | ".join(m for _, m in result.failures)


@pytest.mark.parametrize("sid", sorted(policies()))
def test_every_seed_policy_passes(sid):
    r = check(policies()[sid])
    assert r.ok, messages(r)


def test_pyt_fee_rows_pass():
    r = check_policy(pyt(), PYT_TEXT, None, FX_CURRENCIES)
    assert r.ok, messages(r)


def rows(sid, **changes_by_seq):
    p = policies()[sid]
    return replace(p, rules=tuple(replace(r, **changes_by_seq.get(f"r{r.seq}", {})) for r in p.rules))


def test_unknown_charge_fails():
    r = check(rows("SUP-109", r2={"charge_type": "unknown", "charge_percent": None}))
    assert not r.ok and (2, "row 2: charge not set") in r.failures


def test_flags_need_a_reviewer_note():
    r = check(replace(policies()["SUP-109"], reviewer_note=" "))
    assert not r.ok and "flags need a reviewer note" in messages(r)


def test_no_rows_fails():
    assert "no rows" in messages(check(replace(policies()["SUP-101"], rules=())))


def test_cutoffs_must_strictly_decrease():
    r = check(rows("SUP-102", r2={"cutoff": 604800}))
    assert "row 2: cutoff must be lower than row 1" in messages(r)


def test_last_row_must_cover_up_to_the_start():
    assert "last row must cover up to the start" in messages(check(rows("SUP-101", r2={"cutoff": 3600})))
    assert "last row must cover up to the start" in messages(check(rows("SUP-101", r2={"includes_cutoff": False})))


def test_percent_out_of_range_fails():
    assert "row 2: percent must be 0–100" in messages(check(rows("SUP-101", r2={"charge_percent": Decimal(120)})))


def test_fixed_fee_needs_amount_currency_and_unit():
    r = check(rows("SUP-301", r2={"fee_unit": None}))
    assert "row 2: fixed fee needs amount, currency and unit" in messages(r)


def test_quote_must_be_found_word_for_word():
    r = check(rows("SUP-101", r1={"source_quote": "Free cancellation until 5 days before check-in."}))
    assert "row 1: quote not found in the policy text" in messages(r)


def test_fee_currency_needs_fx_rates():
    r = check(rows("SUP-404", r2={"fee_currency": "XYZ"}))
    assert "row 2: no FX rates for XYZ" in messages(r)


def test_cutoff_unit_must_match_supplier_or_pyt():
    assert "cutoff unit" in messages(check(replace(policies()["SUP-101"], cutoff_unit="inr")))
    assert "cutoff unit" in messages(check_policy(replace(pyt(), cutoff_unit="seconds"), PYT_TEXT, None, FX_CURRENCIES))


def test_pyt_rows_must_be_percent():
    fixed = replace(pyt().rules[0], charge_type="fixed", charge_percent=None, fee_amount=Decimal(5),
                    fee_currency="INR", fee_unit="per_item")
    r = check_policy(replace(pyt(), rules=(fixed,) + pyt().rules[1:]), PYT_TEXT, None, FX_CURRENCIES)
    assert "row 1: PYT fee rows must be percentages" in messages(r)


def test_fee_in_another_currency_adds_a_flag():
    unflagged = rows("SUP-403", r1={"flag": None})
    r = check(replace(unflagged, reviewer_note=None))
    assert (1, "fee currency USD differs from contract currency INR") in r.added_flags
    assert "flags need a reviewer note" in messages(r)
