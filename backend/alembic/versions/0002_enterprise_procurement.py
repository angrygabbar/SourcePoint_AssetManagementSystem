"""Add tenant-scoped vendor, requisition, approval, order, and receiving tables.

Revision ID: 0002_enterprise_procurement
Revises: 0001_asset_service
Create Date: 2026-11-30
"""
from alembic import op
import sqlalchemy as sa


revision = "0002_enterprise_procurement"
down_revision = "0001_asset_service"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "asset_serial_registry",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tenant_id", sa.String(length=80), nullable=False),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("serial_number", sa.String(length=200), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("asset_id"),
        sa.UniqueConstraint("tenant_id", "serial_number", name="uq_asset_serial_registry_tenant_serial"),
    )
    op.create_index("ix_asset_serial_registry_tenant_id", "asset_serial_registry", ["tenant_id"])
    op.execute(sa.text(
        """
        INSERT INTO asset_serial_registry (tenant_id, asset_id, serial_number)
        SELECT tenant_id, MIN(id), UPPER(BTRIM(serial_number))
        FROM assets
        WHERE serial_number IS NOT NULL AND BTRIM(serial_number) <> ''
        GROUP BY tenant_id, UPPER(BTRIM(serial_number))
        """
    ))

    op.create_table(
        "asset_vendors",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tenant_id", sa.String(length=80), nullable=False),
        sa.Column("vendor_code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("legal_name", sa.String(length=220), nullable=True),
        sa.Column("contact_name", sa.String(length=150), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=40), nullable=True),
        sa.Column("tax_identifier", sa.String(length=80), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("payment_terms", sa.String(length=120), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_by_sourcepoint_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "vendor_code", name="uq_asset_vendors_tenant_code"),
        sa.UniqueConstraint("tenant_id", "tax_identifier", name="uq_asset_vendors_tenant_tax_identifier"),
    )
    op.create_index("ix_asset_vendors_tenant_id", "asset_vendors", ["tenant_id"])
    op.create_index("ix_asset_vendors_tenant_active", "asset_vendors", ["tenant_id", "is_active"])

    op.create_table(
        "asset_purchase_requests",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tenant_id", sa.String(length=80), nullable=False),
        sa.Column("request_number", sa.String(length=40), nullable=False),
        sa.Column("requester_sourcepoint_id", sa.Integer(), nullable=False),
        sa.Column("requester_name", sa.String(length=150), nullable=False),
        sa.Column("department", sa.String(length=120), nullable=True),
        sa.Column("cost_center", sa.String(length=80), nullable=True),
        sa.Column("business_justification", sa.Text(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "request_number", name="uq_asset_purchase_requests_tenant_number"),
    )
    op.create_index("ix_asset_purchase_requests_tenant_id", "asset_purchase_requests", ["tenant_id"])
    op.create_index("ix_asset_purchase_requests_status", "asset_purchase_requests", ["status"])
    op.create_index("ix_asset_purchase_requests_tenant_status", "asset_purchase_requests", ["tenant_id", "status"])
    op.create_index("ix_asset_purchase_requests_tenant_requester", "asset_purchase_requests", ["tenant_id", "requester_sourcepoint_id"])

    op.create_table(
        "asset_purchase_request_lines",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("purchase_request_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("asset_type", sa.String(length=50), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("brand", sa.String(length=100), nullable=True),
        sa.Column("model_number", sa.String(length=150), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("estimated_unit_cost", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_asset_purchase_request_lines_quantity"),
        sa.CheckConstraint("estimated_unit_cost >= 0", name="ck_asset_purchase_request_lines_cost"),
        sa.ForeignKeyConstraint(["purchase_request_id"], ["asset_purchase_requests.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_asset_purchase_request_lines_request", "asset_purchase_request_lines", ["purchase_request_id"])

    op.create_table(
        "asset_purchase_approval_steps",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("purchase_request_id", sa.Integer(), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("approver_sourcepoint_id", sa.Integer(), nullable=False),
        sa.Column("approver_name", sa.String(length=150), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("decision_comment", sa.Text(), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["purchase_request_id"], ["asset_purchase_requests.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("purchase_request_id", "sequence", name="uq_asset_purchase_approval_sequence"),
    )
    op.create_index("ix_asset_purchase_approval_request_status", "asset_purchase_approval_steps", ["purchase_request_id", "status"])
    op.create_index("ix_asset_purchase_approval_approver_status", "asset_purchase_approval_steps", ["approver_sourcepoint_id", "status"])

    op.create_table(
        "asset_procurement_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tenant_id", sa.String(length=80), nullable=False),
        sa.Column("aggregate_type", sa.String(length=30), nullable=False),
        sa.Column("aggregate_id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("actor_sourcepoint_id", sa.Integer(), nullable=True),
        sa.Column("actor_name", sa.String(length=150), nullable=True),
        sa.Column("summary", sa.String(length=500), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_asset_procurement_events_tenant_id", "asset_procurement_events", ["tenant_id"])
    op.create_index("ix_asset_procurement_events_aggregate", "asset_procurement_events", ["tenant_id", "aggregate_type", "aggregate_id", "created_at"])

    op.create_table(
        "asset_purchase_orders",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tenant_id", sa.String(length=80), nullable=False),
        sa.Column("order_number", sa.String(length=40), nullable=False),
        sa.Column("purchase_request_id", sa.Integer(), nullable=False),
        sa.Column("vendor_id", sa.Integer(), nullable=False),
        sa.Column("vendor_name_snapshot", sa.String(length=180), nullable=False),
        sa.Column("vendor_legal_name_snapshot", sa.String(length=220), nullable=True),
        sa.Column("vendor_tax_identifier_snapshot", sa.String(length=80), nullable=True),
        sa.Column("vendor_email_snapshot", sa.String(length=255), nullable=True),
        sa.Column("vendor_address_snapshot", sa.Text(), nullable=True),
        sa.Column("vendor_payment_terms_snapshot", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("expected_delivery_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("issued_by_sourcepoint_id", sa.Integer(), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["purchase_request_id"], ["asset_purchase_requests.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["vendor_id"], ["asset_vendors.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "order_number", name="uq_asset_purchase_orders_tenant_number"),
        sa.UniqueConstraint("purchase_request_id", name="uq_asset_purchase_orders_request"),
    )
    op.create_index("ix_asset_purchase_orders_tenant_id", "asset_purchase_orders", ["tenant_id"])
    op.create_index("ix_asset_purchase_orders_status", "asset_purchase_orders", ["status"])
    op.create_index("ix_asset_purchase_orders_tenant_status", "asset_purchase_orders", ["tenant_id", "status"])

    op.create_table(
        "asset_purchase_order_lines",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("purchase_order_id", sa.Integer(), nullable=False),
        sa.Column("purchase_request_line_id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("asset_type", sa.String(length=50), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("brand", sa.String(length=100), nullable=True),
        sa.Column("model_number", sa.String(length=150), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("received_quantity", sa.Integer(), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.CheckConstraint("quantity > 0", name="ck_asset_purchase_order_lines_quantity"),
        sa.CheckConstraint("received_quantity >= 0 AND received_quantity <= quantity", name="ck_asset_purchase_order_lines_received"),
        sa.CheckConstraint("unit_cost >= 0", name="ck_asset_purchase_order_lines_cost"),
        sa.ForeignKeyConstraint(["purchase_order_id"], ["asset_purchase_orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["purchase_request_line_id"], ["asset_purchase_request_lines.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_asset_purchase_order_lines_order", "asset_purchase_order_lines", ["purchase_order_id"])

    op.create_table(
        "asset_purchase_receipts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("tenant_id", sa.String(length=80), nullable=False),
        sa.Column("receipt_number", sa.String(length=40), nullable=False),
        sa.Column("purchase_order_id", sa.Integer(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("received_by_sourcepoint_id", sa.Integer(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["purchase_order_id"], ["asset_purchase_orders.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "receipt_number", name="uq_asset_purchase_receipts_tenant_number"),
        sa.UniqueConstraint("tenant_id", "idempotency_key", name="uq_asset_purchase_receipts_tenant_idempotency"),
    )
    op.create_index("ix_asset_purchase_receipts_tenant_id", "asset_purchase_receipts", ["tenant_id"])
    op.create_index("ix_asset_purchase_receipts_order_received", "asset_purchase_receipts", ["purchase_order_id", "received_at"])


def downgrade() -> None:
    op.drop_table("asset_purchase_receipts")
    op.drop_table("asset_purchase_order_lines")
    op.drop_table("asset_purchase_orders")
    op.drop_table("asset_procurement_events")
    op.drop_table("asset_purchase_approval_steps")
    op.drop_table("asset_purchase_request_lines")
    op.drop_table("asset_purchase_requests")
    op.drop_table("asset_vendors")
    op.drop_table("asset_serial_registry")
