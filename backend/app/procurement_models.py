from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Vendor(Base):
    __tablename__ = "asset_vendors"
    __table_args__ = (
        UniqueConstraint("tenant_id", "vendor_code", name="uq_asset_vendors_tenant_code"),
        UniqueConstraint("tenant_id", "tax_identifier", name="uq_asset_vendors_tenant_tax_identifier"),
        Index("ix_asset_vendors_tenant_active", "tenant_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    vendor_code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    legal_name: Mapped[str | None] = mapped_column(String(220))
    contact_name: Mapped[str | None] = mapped_column(String(150))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(40))
    tax_identifier: Mapped[str | None] = mapped_column(String(80))
    address: Mapped[str | None] = mapped_column(Text)
    payment_terms: Mapped[str | None] = mapped_column(String(120))
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by_sourcepoint_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class PurchaseRequest(Base):
    __tablename__ = "asset_purchase_requests"
    __table_args__ = (
        UniqueConstraint("tenant_id", "request_number", name="uq_asset_purchase_requests_tenant_number"),
        Index("ix_asset_purchase_requests_tenant_status", "tenant_id", "status"),
        Index("ix_asset_purchase_requests_tenant_requester", "tenant_id", "requester_sourcepoint_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    request_number: Mapped[str] = mapped_column(String(40), nullable=False)
    requester_sourcepoint_id: Mapped[int] = mapped_column(Integer, nullable=False)
    requester_name: Mapped[str] = mapped_column(String(150), nullable=False)
    department: Mapped[str | None] = mapped_column(String(120))
    cost_center: Mapped[str | None] = mapped_column(String(80))
    business_justification: Mapped[str] = mapped_column(Text, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(30), default="Draft", nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __mapper_args__ = {"version_id_col": version}


class PurchaseRequestLine(Base):
    __tablename__ = "asset_purchase_request_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_asset_purchase_request_lines_quantity"),
        CheckConstraint("estimated_unit_cost >= 0", name="ck_asset_purchase_request_lines_cost"),
        Index("ix_asset_purchase_request_lines_request", "purchase_request_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    purchase_request_id: Mapped[int] = mapped_column(ForeignKey("asset_purchase_requests.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(50), nullable=False)
    category: Mapped[str | None] = mapped_column(String(80))
    brand: Mapped[str | None] = mapped_column(String(100))
    model_number: Mapped[str | None] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_unit_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)


class PurchaseApprovalStep(Base):
    __tablename__ = "asset_purchase_approval_steps"
    __table_args__ = (
        UniqueConstraint("purchase_request_id", "sequence", name="uq_asset_purchase_approval_sequence"),
        Index("ix_asset_purchase_approval_request_status", "purchase_request_id", "status"),
        Index("ix_asset_purchase_approval_approver_status", "approver_sourcepoint_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    purchase_request_id: Mapped[int] = mapped_column(ForeignKey("asset_purchase_requests.id", ondelete="CASCADE"), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    approver_sourcepoint_id: Mapped[int] = mapped_column(Integer, nullable=False)
    approver_name: Mapped[str | None] = mapped_column(String(150))
    status: Mapped[str] = mapped_column(String(20), default="Waiting", nullable=False)
    decision_comment: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProcurementEvent(Base):
    __tablename__ = "asset_procurement_events"
    __table_args__ = (Index("ix_asset_procurement_events_aggregate", "tenant_id", "aggregate_type", "aggregate_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    aggregate_type: Mapped[str] = mapped_column(String(30), nullable=False)
    aggregate_id: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False)
    actor_sourcepoint_id: Mapped[int | None] = mapped_column(Integer)
    actor_name: Mapped[str | None] = mapped_column(String(150))
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class PurchaseOrder(Base):
    __tablename__ = "asset_purchase_orders"
    __table_args__ = (
        UniqueConstraint("tenant_id", "order_number", name="uq_asset_purchase_orders_tenant_number"),
        UniqueConstraint("purchase_request_id", name="uq_asset_purchase_orders_request"),
        Index("ix_asset_purchase_orders_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    order_number: Mapped[str] = mapped_column(String(40), nullable=False)
    purchase_request_id: Mapped[int] = mapped_column(ForeignKey("asset_purchase_requests.id", ondelete="RESTRICT"), nullable=False)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("asset_vendors.id", ondelete="RESTRICT"), nullable=False)
    vendor_name_snapshot: Mapped[str] = mapped_column(String(180), nullable=False)
    vendor_legal_name_snapshot: Mapped[str | None] = mapped_column(String(220))
    vendor_tax_identifier_snapshot: Mapped[str | None] = mapped_column(String(80))
    vendor_email_snapshot: Mapped[str | None] = mapped_column(String(255))
    vendor_address_snapshot: Mapped[str | None] = mapped_column(Text)
    vendor_payment_terms_snapshot: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(30), default="Issued", nullable=False, index=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    expected_delivery_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    issued_by_sourcepoint_id: Mapped[int] = mapped_column(Integer, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PurchaseOrderLine(Base):
    __tablename__ = "asset_purchase_order_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_asset_purchase_order_lines_quantity"),
        CheckConstraint("received_quantity >= 0 AND received_quantity <= quantity", name="ck_asset_purchase_order_lines_received"),
        CheckConstraint("unit_cost >= 0", name="ck_asset_purchase_order_lines_cost"),
        Index("ix_asset_purchase_order_lines_order", "purchase_order_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    purchase_order_id: Mapped[int] = mapped_column(ForeignKey("asset_purchase_orders.id", ondelete="CASCADE"), nullable=False)
    purchase_request_line_id: Mapped[int] = mapped_column(ForeignKey("asset_purchase_request_lines.id", ondelete="RESTRICT"), nullable=False)
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(50), nullable=False)
    category: Mapped[str | None] = mapped_column(String(80))
    brand: Mapped[str | None] = mapped_column(String(100))
    model_number: Mapped[str | None] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    received_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)


class PurchaseReceipt(Base):
    __tablename__ = "asset_purchase_receipts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "receipt_number", name="uq_asset_purchase_receipts_tenant_number"),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_asset_purchase_receipts_tenant_idempotency"),
        Index("ix_asset_purchase_receipts_order_received", "purchase_order_id", "received_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    receipt_number: Mapped[str] = mapped_column(String(40), nullable=False)
    purchase_order_id: Mapped[int] = mapped_column(ForeignKey("asset_purchase_orders.id", ondelete="RESTRICT"), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    received_by_sourcepoint_id: Mapped[int] = mapped_column(Integer, nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
