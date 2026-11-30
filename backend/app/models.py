from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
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


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint("tenant_id", "asset_code", name="uq_assets_tenant_asset_code"),
        UniqueConstraint("tenant_id", "legacy_asset_id", name="uq_assets_tenant_legacy_id"),
        Index("ix_assets_tenant_status", "tenant_id", "status"),
        Index("ix_assets_tenant_assignee", "tenant_id", "assigned_to_id"),
        Index("ix_assets_tenant_type", "tenant_id", "asset_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[uuid.UUID] = mapped_column(default=uuid.uuid4, unique=True, index=True)
    tenant_id: Mapped[str] = mapped_column(String(80), default="sourcepoint", nullable=False, index=True)
    legacy_asset_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    asset_code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    asset_type: Mapped[str] = mapped_column(String(50), nullable=False)
    category: Mapped[str | None] = mapped_column(String(80))
    serial_number: Mapped[str | None] = mapped_column(String(200), index=True)
    brand: Mapped[str | None] = mapped_column(String(100))
    model_number: Mapped[str | None] = mapped_column(String(150))
    manufacturer: Mapped[str | None] = mapped_column(String(150))
    purchase_order_number: Mapped[str | None] = mapped_column(String(100))
    vendor_name: Mapped[str | None] = mapped_column(String(150))
    purchase_date: Mapped[date | None] = mapped_column(Date)
    purchase_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    warranty_expiry: Mapped[date | None] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(30), default="Active", nullable=False, index=True)
    condition: Mapped[str] = mapped_column(String(30), default="New", nullable=False)

    # Legacy hardware details are retained so existing asset records remain consumable.
    processor: Mapped[str | None] = mapped_column(String(200))
    ram: Mapped[str | None] = mapped_column(String(100))
    storage_spec: Mapped[str | None] = mapped_column(String(200))
    display: Mapped[str | None] = mapped_column(String(200))
    graphics: Mapped[str | None] = mapped_column(String(200))
    operating_system: Mapped[str | None] = mapped_column(String(100))
    battery: Mapped[str | None] = mapped_column(String(100))
    color: Mapped[str | None] = mapped_column(String(50))

    # SourcePoint identity IDs stay as references; this service has no FK into the monolith.
    asset_action: Mapped[str | None] = mapped_column(String(20), index=True)
    assigned_to_id: Mapped[int | None] = mapped_column(Integer, index=True)
    assigned_to_name: Mapped[str | None] = mapped_column(String(150))
    assigned_to_email: Mapped[str | None] = mapped_column(String(255))
    authorized_by_id: Mapped[int | None] = mapped_column(Integer)
    authorized_by_name: Mapped[str | None] = mapped_column(String(150))
    allocation_date: Mapped[date | None] = mapped_column(Date)
    location: Mapped[str | None] = mapped_column(String(200))
    department: Mapped[str | None] = mapped_column(String(120))
    cost_center: Mapped[str | None] = mapped_column(String(80))

    sold_to_name: Mapped[str | None] = mapped_column(String(150))
    sold_to_email: Mapped[str | None] = mapped_column(String(120))
    sold_date: Mapped[date | None] = mapped_column(Date)
    sale_price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    terms_and_conditions: Mapped[str | None] = mapped_column(Text)
    sale_terms_email_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sale_terms_accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sale_terms_accepted_ip: Mapped[str | None] = mapped_column(String(64))
    sale_terms_acceptance_user_agent: Mapped[str | None] = mapped_column(String(255))
    delivery_receipt_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancellation_reason: Mapped[str | None] = mapped_column(Text)
    share_token: Mapped[str | None] = mapped_column(String(64), unique=True, index=True)
    notes: Mapped[str | None] = mapped_column(Text)

    depreciation_method: Mapped[str | None] = mapped_column(String(30))
    useful_life_months: Mapped[int | None] = mapped_column(Integer)
    residual_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    is_sensitive: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    custom_fields: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    __mapper_args__ = {"version_id_col": version}


class AssetSerialRegistry(Base):
    __tablename__ = "asset_serial_registry"
    __table_args__ = (
        UniqueConstraint("tenant_id", "serial_number", name="uq_asset_serial_registry_tenant_serial"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), nullable=False, unique=True)
    serial_number: Mapped[str] = mapped_column(String(200), nullable=False)


class AssignmentHistory(Base):
    __tablename__ = "asset_assignments"
    __table_args__ = (Index("ix_asset_assignments_asset_current", "asset_id", "returned_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    assignee_sourcepoint_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    assignee_name: Mapped[str | None] = mapped_column(String(150))
    assignee_email: Mapped[str | None] = mapped_column(String(255))
    assigned_by_sourcepoint_id: Mapped[int | None] = mapped_column(Integer)
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    returned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    return_condition: Mapped[str | None] = mapped_column(String(30))
    notes: Mapped[str | None] = mapped_column(Text)


class AssetEvent(Base):
    __tablename__ = "asset_events"
    __table_args__ = (Index("ix_asset_events_asset_created", "asset_id", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    actor_sourcepoint_id: Mapped[int | None] = mapped_column(Integer)
    actor_name: Mapped[str | None] = mapped_column(String(150))
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class MaintenanceWorkOrder(Base):
    __tablename__ = "asset_maintenance_work_orders"
    __table_args__ = (Index("ix_asset_maintenance_asset_status", "asset_id", "status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey("assets.id", ondelete="CASCADE"), nullable=False)
    ticket_code: Mapped[str] = mapped_column(String(40), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="Open", nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(20), default="Normal", nullable=False)
    vendor_name: Mapped[str | None] = mapped_column(String(150))
    assigned_technician_sourcepoint_id: Mapped[int | None] = mapped_column(Integer)
    opened_by_sourcepoint_id: Mapped[int | None] = mapped_column(Integer)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    asset_status_before_repair: Mapped[str | None] = mapped_column(String(30))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    warranty_claim: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    resolution_notes: Mapped[str | None] = mapped_column(Text)


class OutboxEvent(Base):
    __tablename__ = "asset_outbox_events"
    __table_args__ = (Index("ix_asset_outbox_pending", "published_at", "available_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    aggregate_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text)
