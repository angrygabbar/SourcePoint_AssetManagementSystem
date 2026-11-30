from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator


class VendorCreate(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    legal_name: str | None = Field(default=None, max_length=220)
    contact_name: str | None = Field(default=None, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    tax_identifier: str | None = Field(default=None, max_length=80)
    address: str | None = None
    payment_terms: str | None = Field(default=None, max_length=120)
    currency: str = Field(default="INR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")

    @field_validator("name", "legal_name", "contact_name", "phone", "tax_identifier", "payment_terms", mode="before")
    @classmethod
    def strip_optional_text(cls, value: Any) -> Any:
        return value.strip() or None if isinstance(value, str) else value

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: Any) -> Any:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("tax_identifier", mode="before")
    @classmethod
    def normalize_tax_identifier(cls, value: Any) -> Any:
        return value.strip().upper() or None if isinstance(value, str) else value


class VendorUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    legal_name: str | None = Field(default=None, max_length=220)
    contact_name: str | None = Field(default=None, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    tax_identifier: str | None = Field(default=None, max_length=80)
    address: str | None = None
    payment_terms: str | None = Field(default=None, max_length=120)
    currency: str | None = Field(default=None, min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    is_active: bool | None = None

    @field_validator("name", "legal_name", "contact_name", "phone", "tax_identifier", "payment_terms", mode="before")
    @classmethod
    def strip_optional_text(cls, value: Any) -> Any:
        return value.strip() or None if isinstance(value, str) else value

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: Any) -> Any:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("tax_identifier", mode="before")
    @classmethod
    def normalize_tax_identifier(cls, value: Any) -> Any:
        return value.strip().upper() or None if isinstance(value, str) else value


class VendorRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    vendor_code: str
    name: str
    legal_name: str | None
    contact_name: str | None
    email: str | None
    phone: str | None
    tax_identifier: str | None
    address: str | None
    payment_terms: str | None
    currency: str
    is_active: bool
    created_by_sourcepoint_id: int | None
    created_at: datetime
    updated_at: datetime


class PurchaseRequestLineCreate(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    asset_type: str = Field(min_length=2, max_length=50)
    category: str | None = Field(default=None, max_length=80)
    brand: str | None = Field(default=None, max_length=100)
    model_number: str | None = Field(default=None, max_length=150)
    description: str | None = None
    quantity: int = Field(ge=1, le=1000)
    estimated_unit_cost: Decimal = Field(ge=0, max_digits=14, decimal_places=2)

    @field_validator("name", "asset_type", "category", "brand", "model_number", mode="before")
    @classmethod
    def strip_line_text(cls, value: Any) -> Any:
        return value.strip() or None if isinstance(value, str) else value


class PurchaseRequestCreate(BaseModel):
    department: str | None = Field(default=None, max_length=120)
    cost_center: str | None = Field(default=None, max_length=80)
    business_justification: str = Field(min_length=10, max_length=5000)
    currency: str = Field(default="INR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    approver_sourcepoint_ids: list[int] = Field(min_length=1, max_length=10)
    approver_names: list[str] | None = Field(default=None, min_length=1, max_length=10)
    lines: list[PurchaseRequestLineCreate] = Field(min_length=1, max_length=50)

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: Any) -> Any:
        return value.strip().upper() if isinstance(value, str) else value

    @field_validator("department", "cost_center", mode="before")
    @classmethod
    def strip_request_text(cls, value: Any) -> Any:
        return value.strip() or None if isinstance(value, str) else value

    @field_validator("approver_sourcepoint_ids")
    @classmethod
    def require_unique_approvers(cls, value: list[int]) -> list[int]:
        if any(user_id <= 0 for user_id in value) or len(value) != len(set(value)):
            raise ValueError("Approver IDs must be positive and unique.")
        return value

    @field_validator("business_justification")
    @classmethod
    def require_justification_text(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 10:
            raise ValueError("Business justification must contain at least 10 non-space characters.")
        return cleaned

    @model_validator(mode="after")
    def match_approver_names(self) -> "PurchaseRequestCreate":
        if self.approver_names is not None and len(self.approver_names) != len(self.approver_sourcepoint_ids):
            raise ValueError("Approver names must align with the ordered approver IDs.")
        if self.approver_names is not None and any(not name.strip() for name in self.approver_names):
            raise ValueError("Approver display names cannot be empty.")
        if self.approver_names is not None and any(len(name.strip()) > 150 for name in self.approver_names):
            raise ValueError("Approver display names must be 150 characters or fewer.")
        if self.approver_names is not None:
            self.approver_names = [name.strip() for name in self.approver_names]
        return self


class PurchaseRequestLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    asset_type: str
    category: str | None
    brand: str | None
    model_number: str | None
    description: str | None
    quantity: int
    estimated_unit_cost: Decimal
    estimated_line_total: Decimal


class PurchaseApprovalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sequence: int
    approver_sourcepoint_id: int
    approver_name: str | None
    status: str
    decision_comment: str | None
    decided_at: datetime | None


class ProcurementEventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    event_type: str
    actor_sourcepoint_id: int | None
    actor_name: str | None
    summary: str
    details: dict[str, Any]
    created_at: datetime


class PurchaseRequestRead(BaseModel):
    id: int
    request_number: str
    requester_sourcepoint_id: int
    requester_name: str
    department: str | None
    cost_center: str | None
    business_justification: str
    currency: str
    status: str
    version: int
    estimated_total: Decimal
    created_at: datetime
    updated_at: datetime
    submitted_at: datetime | None
    closed_at: datetime | None
    lines: list[PurchaseRequestLineRead]
    approvals: list[PurchaseApprovalRead]
    events: list[ProcurementEventRead]


class PurchaseOrderIssue(BaseModel):
    vendor_id: int = Field(gt=0)
    expected_delivery_date: date | None = None
    notes: str | None = Field(default=None, max_length=5000)


class PurchaseOrderLineRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    purchase_request_line_id: int
    name: str
    asset_type: str
    category: str | None
    brand: str | None
    model_number: str | None
    description: str | None
    quantity: int
    received_quantity: int
    unit_cost: Decimal
    line_total: Decimal


class PurchaseReceiptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    receipt_number: str
    received_by_sourcepoint_id: int
    received_at: datetime
    details: dict[str, Any]


class PurchaseOrderRead(BaseModel):
    id: int
    order_number: str
    request_number: str
    vendor_id: int
    vendor_name: str
    vendor_legal_name: str | None
    vendor_tax_identifier: str | None
    vendor_email: str | None
    vendor_address: str | None
    vendor_payment_terms: str | None
    status: str
    currency: str
    expected_delivery_date: date | None
    notes: str | None
    issued_by_sourcepoint_id: int
    issued_at: datetime
    closed_at: datetime | None
    total: Decimal
    lines: list[PurchaseOrderLineRead]
    receipts: list[PurchaseReceiptRead]
    events: list[ProcurementEventRead]


class PurchaseApprovalDecision(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    comment: str | None = Field(default=None, max_length=3000)

    @model_validator(mode="after")
    def require_rejection_reason(self) -> "PurchaseApprovalDecision":
        if self.decision == "reject" and not (self.comment or "").strip():
            raise ValueError("A rejection reason is required.")
        if self.comment is not None:
            self.comment = self.comment.strip() or None
        return self


class PurchaseOrderReceiveLine(BaseModel):
    purchase_order_line_id: int = Field(gt=0)
    quantity: int = Field(ge=1, le=1000)
    serial_numbers: list[str] | None = Field(default=None, max_length=1000)
    received_date: date | None = None
    warranty_expiry: date | None = None
    location: str | None = Field(default=None, max_length=200)
    department: str | None = Field(default=None, max_length=120)
    cost_center: str | None = Field(default=None, max_length=80)

    @field_validator("serial_numbers")
    @classmethod
    def normalize_serials(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned = [serial.strip().upper() for serial in value]
        if any(not serial for serial in cleaned) or len(cleaned) != len(set(cleaned)):
            raise ValueError("Serial numbers must be non-empty and unique within the receipt.")
        return cleaned


class PurchaseOrderReceive(BaseModel):
    lines: list[PurchaseOrderReceiveLine] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def unique_order_lines(self) -> "PurchaseOrderReceive":
        ids = [line.purchase_order_line_id for line in self.lines]
        if len(ids) != len(set(ids)):
            raise ValueError("A purchase order line can appear only once per receipt.")
        return self
