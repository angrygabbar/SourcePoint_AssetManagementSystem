from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic import EmailStr


class AssetFields(BaseModel):
    asset_code: str | None = Field(default=None, min_length=1, max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=150)
    asset_type: str | None = Field(default=None, min_length=1, max_length=50)
    category: str | None = Field(default=None, max_length=80)
    serial_number: str | None = Field(default=None, max_length=200)
    brand: str | None = Field(default=None, max_length=100)
    model_number: str | None = Field(default=None, max_length=150)
    manufacturer: str | None = Field(default=None, max_length=150)
    purchase_order_number: str | None = Field(default=None, max_length=100)
    vendor_name: str | None = Field(default=None, max_length=150)
    purchase_date: date | None = None
    purchase_price: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    currency: str = Field(default="INR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    warranty_expiry: date | None = None
    status: str = Field(default="Active", max_length=30)
    condition: str = Field(default="New", max_length=30)
    processor: str | None = Field(default=None, max_length=200)
    ram: str | None = Field(default=None, max_length=100)
    storage_spec: str | None = Field(default=None, max_length=200)
    display: str | None = Field(default=None, max_length=200)
    graphics: str | None = Field(default=None, max_length=200)
    operating_system: str | None = Field(default=None, max_length=100)
    battery: str | None = Field(default=None, max_length=100)
    color: str | None = Field(default=None, max_length=50)
    location: str | None = Field(default=None, max_length=200)
    department: str | None = Field(default=None, max_length=120)
    cost_center: str | None = Field(default=None, max_length=80)
    terms_and_conditions: str | None = None
    notes: str | None = None
    depreciation_method: str | None = Field(default=None, max_length=30)
    useful_life_months: int | None = Field(default=None, ge=1, le=1200)
    residual_value: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    is_sensitive: bool = False
    custom_fields: dict[str, Any] = Field(default_factory=dict)

    @field_validator("asset_code", "name", "asset_type", "category", "brand", "model_number", mode="before")
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value

    @field_validator("serial_number", mode="before")
    @classmethod
    def normalize_serial_number(cls, value: Any) -> Any:
        return (value.strip().upper() or None) if isinstance(value, str) else value

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: Any) -> Any:
        return value.strip().upper() if isinstance(value, str) else value


class AssetCreate(AssetFields):
    name: str = Field(min_length=1, max_length=150)
    asset_type: str = Field(min_length=1, max_length=50)


class AssetUpdate(AssetFields):
    asset_code: str | None = Field(default=None, min_length=1, max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=150)
    asset_type: str | None = Field(default=None, min_length=1, max_length=50)
    sold_to_name: str | None = Field(default=None, max_length=150)
    sold_to_email: EmailStr | None = None
    sold_date: date | None = None
    sale_price: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)


class AssetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    public_id: UUID
    legacy_asset_id: int | None
    asset_code: str
    name: str
    asset_type: str
    category: str | None
    serial_number: str | None
    brand: str | None
    model_number: str | None
    manufacturer: str | None
    purchase_order_number: str | None
    vendor_name: str | None
    purchase_date: date | None
    purchase_price: Decimal | None
    currency: str
    warranty_expiry: date | None
    status: str
    condition: str
    processor: str | None
    ram: str | None
    storage_spec: str | None
    display: str | None
    graphics: str | None
    operating_system: str | None
    battery: str | None
    color: str | None
    asset_action: str | None
    assigned_to_id: int | None
    assigned_to_name: str | None
    assigned_to_email: str | None
    authorized_by_id: int | None
    authorized_by_name: str | None
    allocation_date: date | None
    location: str | None
    department: str | None
    cost_center: str | None
    sold_to_name: str | None
    sold_to_email: str | None
    sold_date: date | None
    sale_price: Decimal | None
    terms_and_conditions: str | None
    sale_terms_email_sent_at: datetime | None
    sale_terms_accepted_at: datetime | None
    sale_terms_accepted_ip: str | None
    sale_terms_acceptance_user_agent: str | None
    delivery_receipt_sent_at: datetime | None
    cancelled_at: datetime | None
    cancellation_reason: str | None
    share_token: str | None
    notes: str | None
    depreciation_method: str | None
    useful_life_months: int | None
    residual_value: Decimal | None
    is_sensitive: bool
    custom_fields: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    version: int


class AssetPage(BaseModel):
    items: list[AssetRead]
    total: int
    limit: int
    offset: int


class AssignmentRequest(BaseModel):
    assignee_sourcepoint_id: int = Field(gt=0)
    assignee_name: str | None = Field(default=None, max_length=150)
    assignee_email: EmailStr | None = None
    notes: str | None = None


class ReturnRequest(BaseModel):
    return_condition: str | None = Field(default=None, max_length=30)
    notes: str | None = None


class SaleRequest(BaseModel):
    sold_to_name: str | None = Field(default=None, max_length=150)
    sold_to_email: EmailStr
    sold_date: date | None = None
    sale_price: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    terms_and_conditions: str | None = None


class CancelRequest(BaseModel):
    reason: str | None = None


class ResendNotificationRequest(BaseModel):
    notification_type: str = Field(pattern="^(assignment|sale_terms|receipt)$")


class StatusChangeRequest(BaseModel):
    status: str
    reason: str | None = None


class AssignmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    assignee_sourcepoint_id: int
    assignee_name: str | None
    assignee_email: str | None
    assigned_by_sourcepoint_id: int | None
    assigned_at: datetime
    returned_at: datetime | None
    return_condition: str | None
    notes: str | None


class WorkOrderCreate(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    description: str | None = None
    priority: str = Field(default="Normal", pattern="^(Low|Normal|High|Urgent)$")
    vendor_name: str | None = Field(default=None, max_length=150)
    assigned_technician_sourcepoint_id: int | None = Field(default=None, gt=0)
    cost: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    warranty_claim: bool = False


class WorkOrderUpdate(BaseModel):
    status: str | None = Field(default=None, pattern="^(Open|In Progress|Waiting for Parts|Resolved|Cancelled)$")
    priority: str | None = Field(default=None, pattern="^(Low|Normal|High|Urgent)$")
    vendor_name: str | None = Field(default=None, max_length=150)
    assigned_technician_sourcepoint_id: int | None = Field(default=None, gt=0)
    cost: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    warranty_claim: bool | None = None
    resolution_notes: str | None = None


class WorkOrderRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    ticket_code: str
    title: str
    description: str | None
    status: str
    priority: str
    vendor_name: str | None
    assigned_technician_sourcepoint_id: int | None
    opened_by_sourcepoint_id: int | None
    opened_at: datetime
    asset_status_before_repair: str | None
    resolved_at: datetime | None
    cost: Decimal | None
    warranty_claim: bool
    resolution_notes: str | None


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    asset_id: int
    event_type: str
    actor_sourcepoint_id: int | None
    actor_name: str | None
    summary: str
    details: dict[str, Any]
    created_at: datetime


class OutboxRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    aggregate_id: int
    created_at: datetime
    available_at: datetime
    published_at: datetime | None
    attempts: int
    last_error: str | None


class PublicAssetRead(BaseModel):
    asset_code: str
    name: str
    asset_type: str
    category: str | None
    serial_number: str | None
    brand: str | None
    model_number: str | None
    manufacturer: str | None
    status: str
    condition: str
    location: str | None
    assigned_to_name: str | None
    authorized_by_name: str | None
    allocation_date: date | None
    purchase_date: date | None
    purchase_price: Decimal | None
    warranty_expiry: date | None
    processor: str | None
    ram: str | None
    storage_spec: str | None
    display: str | None
    graphics: str | None
    operating_system: str | None
    battery: str | None
    color: str | None
    terms_and_conditions: str | None
    notes: str | None
    asset_action: str | None
    sold_to_name: str | None
    sold_to_email: str | None
    sold_date: date | None
    sale_price: Decimal | None
    currency: str
    sale_terms_accepted_at: datetime | None
    delivery_receipt_sent_at: datetime | None


class AcceptTermsRequest(BaseModel):
    accept_terms: bool
