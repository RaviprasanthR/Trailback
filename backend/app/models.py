"""The tables of design doc A7 (specs/002-requests-refunds/data-model.md)."""
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (BigInteger, CheckConstraint, ForeignKey, Index, Numeric, String, Text, UniqueConstraint,
                        func, text)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import DateTime

from .db import Base

Money = Numeric(12, 2)
TZ = DateTime(timezone=True)


def one_of(column: str, *values: str) -> CheckConstraint:
    return CheckConstraint(f"{column} IN ({', '.join(repr(v) for v in values)})", name=f"ck_{column}")


class City(Base):
    __tablename__ = "cities"
    name: Mapped[str] = mapped_column(primary_key=True)
    timezone: Mapped[str]


class Booking(Base):
    __tablename__ = "bookings"
    booking_id: Mapped[str] = mapped_column(primary_key=True)
    customer: Mapped[str]
    destination: Mapped[str]
    travellers: Mapped[int] = mapped_column(CheckConstraint("travellers > 0"))
    booking_date: Mapped[date]
    departure_date: Mapped[date]
    return_date: Mapped[date]
    total_value_inr: Mapped[Decimal] = mapped_column(Money)
    components: Mapped[list["Component"]] = relationship(order_by="Component.component_id")
    payments: Mapped[list["Payment"]] = relationship(order_by="Payment.payment_date")


class Supplier(Base):
    __tablename__ = "suppliers"
    supplier_id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    service_type: Mapped[str]
    contract_currency: Mapped[str]


class SupplierPolicy(Base):
    __tablename__ = "supplier_policies"
    __table_args__ = (
        UniqueConstraint("supplier_id", "version_no"),
        one_of("status", "draft", "active", "inactive", "rejected"),
        one_of("cutoff_unit", "seconds", "calendar_days", "inr"),
        Index("one_active_policy", "supplier_id", unique=True, postgresql_where=text("status = 'active'")),
        Index("one_draft_policy", "supplier_id", unique=True, postgresql_where=text("status = 'draft'")),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[str] = mapped_column(ForeignKey("suppliers.supplier_id"))
    version_no: Mapped[int]
    status: Mapped[str]
    cutoff_unit: Mapped[str]
    source_filename: Mapped[str | None]
    source_text: Mapped[str] = mapped_column(Text, server_default="")
    reviewer_note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str]
    approved_by: Mapped[str | None]
    approved_at: Mapped[datetime | None] = mapped_column(TZ)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())
    rules: Mapped[list["PolicyRule"]] = relationship(order_by="PolicyRule.seq", cascade="all, delete-orphan")


class PolicyRule(Base):
    __tablename__ = "policy_rules"
    __table_args__ = (
        UniqueConstraint("policy_id", "seq"),
        CheckConstraint("cutoff >= 0", name="ck_cutoff"),
        one_of("charge_type", "percent", "fixed", "unknown"),
        CheckConstraint("fee_unit IS NULL OR fee_unit IN ('per_item', 'per_passenger')", name="ck_fee_unit"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    policy_id: Mapped[int] = mapped_column(ForeignKey("supplier_policies.id"))
    seq: Mapped[int]
    cutoff: Mapped[int] = mapped_column(BigInteger)
    includes_cutoff: Mapped[bool]
    charge_type: Mapped[str]
    charge_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    fee_amount: Mapped[Decimal | None] = mapped_column(Money)
    fee_currency: Mapped[str | None]
    fee_unit: Mapped[str | None]
    source_quote: Mapped[str] = mapped_column(Text)
    flag: Mapped[str | None] = mapped_column(Text)


class Component(Base):
    __tablename__ = "components"
    component_id: Mapped[str] = mapped_column(primary_key=True)
    booking_id: Mapped[str] = mapped_column(ForeignKey("bookings.booking_id"))
    supplier_id: Mapped[str] = mapped_column(ForeignKey("suppliers.supplier_id"))
    city: Mapped[str] = mapped_column(ForeignKey("cities.name"))
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    type: Mapped[str]
    description: Mapped[str]
    service_date: Mapped[date]
    service_time_local: Mapped[time | None]
    nights: Mapped[int | None]
    supplier_cost: Mapped[Decimal] = mapped_column(Money)
    supplier_currency: Mapped[str]
    sell_price_inr: Mapped[Decimal] = mapped_column(Money)
    policy_id: Mapped[int | None] = mapped_column(ForeignKey("supplier_policies.id"))
    starts_at: Mapped[datetime] = mapped_column(TZ)
    ends_at: Mapped[datetime] = mapped_column(TZ)
    supplier: Mapped[Supplier] = relationship()
    city_row: Mapped[City] = relationship()
    policy: Mapped[SupplierPolicy | None] = relationship()


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[str] = mapped_column(primary_key=True)
    booking_id: Mapped[str] = mapped_column(ForeignKey("bookings.booking_id"))
    payment_date: Mapped[date]
    amount_inr: Mapped[Decimal] = mapped_column(Money)
    mode: Mapped[str]


class FxRate(Base):
    __tablename__ = "fx_rates"
    rate_date: Mapped[date] = mapped_column("date", primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    inr_per_unit: Mapped[Decimal] = mapped_column(Numeric(14, 6))


class CancellationRequest(Base):
    __tablename__ = "cancellation_requests"
    __table_args__ = (one_of("status", "open", "decided", "duplicate"),)
    request_id: Mapped[str] = mapped_column(primary_key=True)
    booking_id: Mapped[str] = mapped_column(ForeignKey("bookings.booking_id"))
    requested_at: Mapped[datetime] = mapped_column(TZ)
    scope: Mapped[str]  # "ALL" or comma-separated component ids
    reason: Mapped[str] = mapped_column(Text)
    reason_category: Mapped[str | None]
    case_note: Mapped[str | None] = mapped_column(Text)  # the agent's own note on the case
    status: Mapped[str] = mapped_column(server_default="open")
    booking: Mapped[Booking] = relationship()


class Refund(Base):
    __tablename__ = "refunds"
    __table_args__ = (
        one_of("settlement_mode", "credit_note", "bank_transfer", "upi", "card_reversal"),
        one_of("settlement_status", "pending", "settled"),
    )
    request_id: Mapped[str] = mapped_column(ForeignKey("cancellation_requests.request_id"), primary_key=True)
    booking_id: Mapped[str] = mapped_column(ForeignKey("bookings.booking_id"))
    paid_inr: Mapped[Decimal] = mapped_column(Money)
    supplier_charges_inr: Mapped[Decimal] = mapped_column(Money)
    pyt_fee_inr: Mapped[Decimal] = mapped_column(Money)
    calculated_refund_inr: Mapped[Decimal] = mapped_column(Money)
    calculated_credit_note_inr: Mapped[Decimal] = mapped_column(Money)
    settlement_mode: Mapped[str]
    final_amount_inr: Mapped[Decimal] = mapped_column(Money)  # negative = customer owes
    override_reason: Mapped[str | None] = mapped_column(Text)
    breakdown: Mapped[dict] = mapped_column(JSONB)
    settlement_status: Mapped[str] = mapped_column(server_default="pending")
    settlement_ref: Mapped[str | None]
    settled_by: Mapped[str | None]
    settled_at: Mapped[datetime | None] = mapped_column(TZ)
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())


class CreditNote(Base):
    __tablename__ = "credit_notes"
    __table_args__ = (CheckConstraint("amount_inr > 0", name="ck_amount"),)
    id: Mapped[str] = mapped_column(primary_key=True)  # CN-<request_id>
    request_id: Mapped[str] = mapped_column(ForeignKey("cancellation_requests.request_id"), unique=True)
    booking_id: Mapped[str] = mapped_column(ForeignKey("bookings.booking_id"))
    customer: Mapped[str]
    amount_inr: Mapped[Decimal] = mapped_column(Money)
    expires_on: Mapped[date]
    created_at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    entity: Mapped[str]
    entity_id: Mapped[str]
    action: Mapped[str]
    before: Mapped[dict | None] = mapped_column(JSONB)
    after: Mapped[dict | None] = mapped_column(JSONB)
    reason: Mapped[str | None] = mapped_column(Text)
    actor: Mapped[str]
    at: Mapped[datetime] = mapped_column(TZ, server_default=func.now())
