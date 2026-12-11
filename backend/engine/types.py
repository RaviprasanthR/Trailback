"""Engine input and output types (specs/001-refund-engine/data-model.md)."""
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal


@dataclass(frozen=True)
class Rule:
    """One policy row: applies when lead > cutoff, or lead == cutoff and includes_cutoff."""
    seq: int
    cutoff: int  # seconds, calendar days, or rupees (PYT), per Policy.cutoff_unit
    includes_cutoff: bool
    charge_type: str  # "percent" | "fixed" | "unknown" (drafts only)
    charge_percent: Decimal | None = None  # 0-100
    fee_amount: Decimal | None = None
    fee_currency: str | None = None
    fee_unit: str | None = None  # "per_item" | "per_passenger"
    source_quote: str = ""
    flag: str | None = None


@dataclass(frozen=True)
class Policy:
    id: str
    supplier_id: str
    version_no: int
    status: str  # "draft" | "active" | "inactive" | "rejected"
    cutoff_unit: str  # "seconds" | "calendar_days" | "inr"
    rules: tuple[Rule, ...]
    reviewer_note: str | None = None


@dataclass(frozen=True)
class Item:
    component_id: str
    type: str
    description: str
    supplier_id: str
    city: str
    timezone: str
    sell_price_inr: Decimal
    starts_at: datetime
    ends_at: datetime
    is_active: bool = True
    policy: Policy | None = None  # the version the item was booked under
    supplier_has_draft: bool = False


@dataclass(frozen=True)
class Booking:
    booking_id: str
    travellers: int
    departure_date: date
    items: tuple[Item, ...]
    payments_total_inr: Decimal
    earlier_refunds_inr: Decimal = Decimal(0)  # final amounts of earlier decided refunds


@dataclass(frozen=True)
class Request:
    request_id: str
    requested_at: datetime  # timezone-aware
    scope: str | frozenset[str]  # "ALL" or component ids


@dataclass(frozen=True)
class Flag:
    code: str
    message: str
    component_id: str | None = None


@dataclass
class ItemLine:
    component_id: str
    description: str
    supplier_id: str
    status: str  # already_cancelled | keep | past | used | instay | cancel
    reason: str
    sell_price_inr: Decimal
    lead_seconds: int | None = None
    lead_days: int | None = None
    lead_text: str | None = None
    policy_id: str | None = None
    version_no: int | None = None
    rule_seq: int | None = None
    rule_text: str | None = None
    source_quote: str | None = None
    charge_inr: Decimal | None = None
    exact_charge: Decimal | None = None
    working: str | None = None
    capped: bool = False
    fx_date_used: date | None = None
    blocked_reason: str | None = None
    note: str | None = None


@dataclass
class Totals:
    paid: Decimal
    kept: Decimal
    cancelled_value: Decimal
    supplier_charges: Decimal
    pyt_fee: Decimal
    pyt_fee_working: str
    credit_note_option: Decimal
    refund: Decimal
    balance_due: Decimal  # amount the customer owes, 0 if none


@dataclass
class Result:
    request_id: str
    lines: list[ItemLine]
    totals: Totals
    flags: list[Flag]
    incomplete: bool
    policy_versions: dict[str, int] = field(default_factory=dict)


@dataclass
class CheckResult:
    ok: bool
    failures: list[tuple[int | None, str]]  # (row seq or None, message)
    added_flags: list[tuple[int, str]]  # (row seq, flag)
