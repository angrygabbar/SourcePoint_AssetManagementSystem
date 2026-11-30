"""Create the isolated asset-management schema.

Revision ID: 0001_asset_service
Revises:
Create Date: 2026-11-30
"""
from alembic import op
import sqlalchemy as sa


revision = "0001_asset_service"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "assets",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("public_id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.String(length=80), nullable=False),
        sa.Column("legacy_asset_id", sa.Integer(), nullable=True),
        sa.Column("asset_code", sa.String(length=50), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("asset_type", sa.String(length=50), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=True),
        sa.Column("serial_number", sa.String(length=200), nullable=True),
        sa.Column("brand", sa.String(length=100), nullable=True),
        sa.Column("model_number", sa.String(length=150), nullable=True),
        sa.Column("manufacturer", sa.String(length=150), nullable=True),
        sa.Column("purchase_order_number", sa.String(length=100), nullable=True),
        sa.Column("vendor_name", sa.String(length=150), nullable=True),
        sa.Column("purchase_date", sa.Date(), nullable=True),
        sa.Column("purchase_price", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("warranty_expiry", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("condition", sa.String(length=30), nullable=False),
        sa.Column("processor", sa.String(length=200), nullable=True),
        sa.Column("ram", sa.String(length=100), nullable=True),
        sa.Column("storage_spec", sa.String(length=200), nullable=True),
        sa.Column("display", sa.String(length=200), nullable=True),
        sa.Column("graphics", sa.String(length=200), nullable=True),
        sa.Column("operating_system", sa.String(length=100), nullable=True),
        sa.Column("battery", sa.String(length=100), nullable=True),
        sa.Column("color", sa.String(length=50), nullable=True),
        sa.Column("asset_action", sa.String(length=20), nullable=True),
        sa.Column("assigned_to_id", sa.Integer(), nullable=True),
        sa.Column("assigned_to_name", sa.String(length=150), nullable=True),
        sa.Column("assigned_to_email", sa.String(length=255), nullable=True),
        sa.Column("authorized_by_id", sa.Integer(), nullable=True),
        sa.Column("authorized_by_name", sa.String(length=150), nullable=True),
        sa.Column("allocation_date", sa.Date(), nullable=True),
        sa.Column("location", sa.String(length=200), nullable=True),
        sa.Column("department", sa.String(length=120), nullable=True),
        sa.Column("cost_center", sa.String(length=80), nullable=True),
        sa.Column("sold_to_name", sa.String(length=150), nullable=True),
        sa.Column("sold_to_email", sa.String(length=120), nullable=True),
        sa.Column("sold_date", sa.Date(), nullable=True),
        sa.Column("sale_price", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("terms_and_conditions", sa.Text(), nullable=True),
        sa.Column("sale_terms_email_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sale_terms_accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sale_terms_accepted_ip", sa.String(length=64), nullable=True),
        sa.Column("sale_terms_acceptance_user_agent", sa.String(length=255), nullable=True),
        sa.Column("delivery_receipt_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
        sa.Column("share_token", sa.String(length=64), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("depreciation_method", sa.String(length=30), nullable=True),
        sa.Column("useful_life_months", sa.Integer(), nullable=True),
        sa.Column("residual_value", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("is_sensitive", sa.Boolean(), nullable=False),
        sa.Column("custom_fields", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "asset_code", name="uq_assets_tenant_asset_code"),
        sa.UniqueConstraint("tenant_id", "legacy_asset_id", name="uq_assets_tenant_legacy_id"),
    )
    op.create_index("ix_assets_public_id", "assets", ["public_id"], unique=True)
    op.create_index("ix_assets_tenant_id", "assets", ["tenant_id"], unique=False)
    op.create_index("ix_assets_tenant_status", "assets", ["tenant_id", "status"], unique=False)
    op.create_index("ix_assets_tenant_assignee", "assets", ["tenant_id", "assigned_to_id"], unique=False)
    op.create_index("ix_assets_tenant_type", "assets", ["tenant_id", "asset_type"], unique=False)
    op.create_index("ix_assets_serial_number", "assets", ["serial_number"], unique=False)
    op.create_index("ix_assets_warranty_expiry", "assets", ["warranty_expiry"], unique=False)
    op.create_index("ix_assets_status", "assets", ["status"], unique=False)
    op.create_index("ix_assets_assigned_to_id", "assets", ["assigned_to_id"], unique=False)
    op.create_index("ix_assets_asset_action", "assets", ["asset_action"], unique=False)
    op.create_index("ix_assets_share_token", "assets", ["share_token"], unique=True)
    op.create_index("ix_assets_deleted_at", "assets", ["deleted_at"], unique=False)

    op.create_table(
        "asset_assignments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("assignee_sourcepoint_id", sa.Integer(), nullable=False),
        sa.Column("assignee_name", sa.String(length=150), nullable=True),
        sa.Column("assignee_email", sa.String(length=255), nullable=True),
        sa.Column("assigned_by_sourcepoint_id", sa.Integer(), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("returned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("return_condition", sa.String(length=30), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_asset_assignments_asset_current", "asset_assignments", ["asset_id", "returned_at"], unique=False)
    op.create_index("ix_asset_assignments_assignee_sourcepoint_id", "asset_assignments", ["assignee_sourcepoint_id"], unique=False)

    op.create_table(
        "asset_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("actor_sourcepoint_id", sa.Integer(), nullable=True),
        sa.Column("actor_name", sa.String(length=150), nullable=True),
        sa.Column("summary", sa.String(length=500), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_asset_events_asset_created", "asset_events", ["asset_id", "created_at"], unique=False)
    op.create_index("ix_asset_events_event_type", "asset_events", ["event_type"], unique=False)

    op.create_table(
        "asset_maintenance_work_orders",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("ticket_code", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("priority", sa.String(length=20), nullable=False),
        sa.Column("vendor_name", sa.String(length=150), nullable=True),
        sa.Column("assigned_technician_sourcepoint_id", sa.Integer(), nullable=True),
        sa.Column("opened_by_sourcepoint_id", sa.Integer(), nullable=True),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("asset_status_before_repair", sa.String(length=30), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cost", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("warranty_claim", sa.Boolean(), nullable=False),
        sa.Column("resolution_notes", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["asset_id"], ["assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("ticket_code"),
    )
    op.create_index("ix_asset_maintenance_asset_status", "asset_maintenance_work_orders", ["asset_id", "status"], unique=False)
    op.create_index("ix_asset_maintenance_work_orders_status", "asset_maintenance_work_orders", ["status"], unique=False)

    op.create_table(
        "asset_outbox_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("aggregate_id", sa.Integer(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_asset_outbox_pending", "asset_outbox_events", ["published_at", "available_at"], unique=False)
    op.create_index("ix_asset_outbox_events_aggregate_id", "asset_outbox_events", ["aggregate_id"], unique=False)


def downgrade() -> None:
    op.drop_table("asset_outbox_events")
    op.drop_table("asset_maintenance_work_orders")
    op.drop_table("asset_events")
    op.drop_table("asset_assignments")
    op.drop_table("assets")
