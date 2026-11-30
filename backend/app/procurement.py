from __future__ import annotations

import hashlib
import json
import secrets
from datetime import date, datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import AdminPrincipal, Principal
from app.config import get_settings
from app.database import get_db
from app.models import Asset, AssetEvent, AssetSerialRegistry
from app.procurement_models import (
    ProcurementEvent,
    PurchaseApprovalStep,
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseRequest,
    PurchaseRequestLine,
    PurchaseReceipt,
    Vendor,
)
from app.procurement_schemas import (
    ProcurementEventRead,
    PurchaseApprovalDecision,
    PurchaseApprovalRead,
    PurchaseOrderIssue,
    PurchaseOrderLineRead,
    PurchaseOrderRead,
    PurchaseOrderReceive,
    PurchaseReceiptRead,
    PurchaseRequestCreate,
    PurchaseRequestLineRead,
    PurchaseRequestRead,
    VendorCreate,
    VendorRead,
    VendorUpdate,
)

router = APIRouter(prefix="/api/v1", tags=["procurement"])
db_dependency = Depends(get_db)


def _tenant_id() -> str:
    return get_settings().tenant_id


def _get_vendor(db: Session, vendor_id: int, *, lock: bool = False) -> Vendor:
    stmt = select(Vendor).where(Vendor.id == vendor_id, Vendor.tenant_id == _tenant_id())
    if lock:
        stmt = stmt.with_for_update()
    vendor = db.scalar(stmt)
    if vendor is None:
        raise HTTPException(status_code=404, detail="Vendor not found.")
    return vendor


def _get_request(db: Session, request_id: int, *, lock: bool = False) -> PurchaseRequest:
    stmt = select(PurchaseRequest).where(
        PurchaseRequest.id == request_id,
        PurchaseRequest.tenant_id == _tenant_id(),
    )
    if lock:
        stmt = stmt.with_for_update()
    purchase_request = db.scalar(stmt)
    if purchase_request is None:
        raise HTTPException(status_code=404, detail="Purchase request not found.")
    return purchase_request


def _get_order(db: Session, order_id: int, *, lock: bool = False) -> PurchaseOrder:
    stmt = select(PurchaseOrder).where(
        PurchaseOrder.id == order_id,
        PurchaseOrder.tenant_id == _tenant_id(),
    )
    if lock:
        stmt = stmt.with_for_update()
    order = db.scalar(stmt)
    if order is None:
        raise HTTPException(status_code=404, detail="Purchase order not found.")
    return order


def _add_event(
    db: Session,
    principal: Principal,
    aggregate_type: str,
    aggregate_id: int,
    event_type: str,
    summary: str,
    details: dict | None = None,
) -> None:
    db.add(ProcurementEvent(
        tenant_id=_tenant_id(),
        aggregate_type=aggregate_type,
        aggregate_id=aggregate_id,
        event_type=event_type,
        actor_sourcepoint_id=principal.sourcepoint_user_id,
        actor_name=principal.name,
        summary=summary,
        details=details or {},
    ))


def _events(db: Session, aggregate_type: str, aggregate_id: int) -> list[ProcurementEventRead]:
    events = db.scalars(
        select(ProcurementEvent)
        .where(
            ProcurementEvent.tenant_id == _tenant_id(),
            ProcurementEvent.aggregate_type == aggregate_type,
            ProcurementEvent.aggregate_id == aggregate_id,
        )
        .order_by(ProcurementEvent.created_at.desc(), ProcurementEvent.id.desc())
        .limit(50)
    ).all()
    return [ProcurementEventRead.model_validate(event) for event in events]


def _request_read(db: Session, purchase_request: PurchaseRequest) -> PurchaseRequestRead:
    lines = db.scalars(
        select(PurchaseRequestLine)
        .where(PurchaseRequestLine.purchase_request_id == purchase_request.id)
        .order_by(PurchaseRequestLine.id)
    ).all()
    approvals = db.scalars(
        select(PurchaseApprovalStep)
        .where(PurchaseApprovalStep.purchase_request_id == purchase_request.id)
        .order_by(PurchaseApprovalStep.sequence)
    ).all()
    line_reads = [PurchaseRequestLineRead(
        id=line.id,
        name=line.name,
        asset_type=line.asset_type,
        category=line.category,
        brand=line.brand,
        model_number=line.model_number,
        description=line.description,
        quantity=line.quantity,
        estimated_unit_cost=line.estimated_unit_cost,
        estimated_line_total=(line.estimated_unit_cost * line.quantity).quantize(Decimal("0.01")),
    ) for line in lines]
    return PurchaseRequestRead(
        id=purchase_request.id,
        request_number=purchase_request.request_number,
        requester_sourcepoint_id=purchase_request.requester_sourcepoint_id,
        requester_name=purchase_request.requester_name,
        department=purchase_request.department,
        cost_center=purchase_request.cost_center,
        business_justification=purchase_request.business_justification,
        currency=purchase_request.currency,
        status=purchase_request.status,
        version=purchase_request.version,
        estimated_total=sum((line.estimated_line_total for line in line_reads), Decimal("0.00")),
        created_at=purchase_request.created_at,
        updated_at=purchase_request.updated_at,
        submitted_at=purchase_request.submitted_at,
        closed_at=purchase_request.closed_at,
        lines=line_reads,
        approvals=[PurchaseApprovalRead.model_validate(step) for step in approvals],
        events=_events(db, "purchase_request", purchase_request.id),
    )


def _order_read(db: Session, order: PurchaseOrder) -> PurchaseOrderRead:
    vendor = _get_vendor(db, order.vendor_id)
    purchase_request = _get_request(db, order.purchase_request_id)
    lines = db.scalars(
        select(PurchaseOrderLine)
        .where(PurchaseOrderLine.purchase_order_id == order.id)
        .order_by(PurchaseOrderLine.id)
    ).all()
    line_reads = [PurchaseOrderLineRead(
        id=line.id,
        purchase_request_line_id=line.purchase_request_line_id,
        name=line.name,
        asset_type=line.asset_type,
        category=line.category,
        brand=line.brand,
        model_number=line.model_number,
        description=line.description,
        quantity=line.quantity,
        received_quantity=line.received_quantity,
        unit_cost=line.unit_cost,
        line_total=(line.unit_cost * line.quantity).quantize(Decimal("0.01")),
    ) for line in lines]
    receipts = db.scalars(
        select(PurchaseReceipt)
        .where(PurchaseReceipt.purchase_order_id == order.id, PurchaseReceipt.tenant_id == _tenant_id())
        .order_by(PurchaseReceipt.received_at.desc(), PurchaseReceipt.id.desc())
    ).all()
    return PurchaseOrderRead(
        id=order.id,
        order_number=order.order_number,
        request_number=purchase_request.request_number,
        vendor_id=vendor.id,
        vendor_name=order.vendor_name_snapshot,
        vendor_legal_name=order.vendor_legal_name_snapshot,
        vendor_tax_identifier=order.vendor_tax_identifier_snapshot,
        vendor_email=order.vendor_email_snapshot,
        vendor_address=order.vendor_address_snapshot,
        vendor_payment_terms=order.vendor_payment_terms_snapshot,
        status=order.status,
        currency=order.currency,
        expected_delivery_date=order.expected_delivery_date,
        notes=order.notes,
        issued_by_sourcepoint_id=order.issued_by_sourcepoint_id,
        issued_at=order.issued_at,
        closed_at=order.closed_at,
        total=sum((line.line_total for line in line_reads), Decimal("0.00")),
        lines=line_reads,
        receipts=[PurchaseReceiptRead.model_validate(receipt) for receipt in receipts],
        events=_events(db, "purchase_order", order.id),
    )


def _new_code(prefix: str) -> str:
    return f"{prefix}-{datetime.now(timezone.utc):%Y%m%d}-{secrets.token_hex(8).upper()}"


@router.get("/identity")
def current_identity(principal: AdminPrincipal) -> dict[str, int | str]:
    return {
        "sourcepoint_user_id": principal.sourcepoint_user_id,
        "name": principal.name,
        "role": principal.role,
    }


@router.get("/vendors", response_model=list[VendorRead])
def list_vendors(
    principal: AdminPrincipal,
    db: Session = db_dependency,
    active_only: bool = False,
    limit: int = Query(default=100, ge=1, le=500),
):
    stmt = select(Vendor).where(Vendor.tenant_id == _tenant_id())
    if active_only:
        stmt = stmt.where(Vendor.is_active.is_(True))
    stmt = stmt.order_by(Vendor.name).limit(limit)
    return db.scalars(stmt).all()


@router.post("/vendors", response_model=VendorRead, status_code=status.HTTP_201_CREATED)
def create_vendor(payload: VendorCreate, principal: AdminPrincipal, db: Session = db_dependency):
    vendor = Vendor(
        tenant_id=_tenant_id(),
        vendor_code=_new_code("SP-VND"),
        created_by_sourcepoint_id=principal.sourcepoint_user_id,
        **payload.model_dump(),
    )
    db.add(vendor)
    db.flush()
    _add_event(db, principal, "vendor", vendor.id, "vendor.created", f"Vendor {vendor.name} registered.", {"vendor_code": vendor.vendor_code})
    db.commit()
    db.refresh(vendor)
    return vendor


@router.patch("/vendors/{vendor_id}", response_model=VendorRead)
def update_vendor(
    vendor_id: int,
    payload: VendorUpdate,
    principal: AdminPrincipal,
    db: Session = db_dependency,
):
    vendor = _get_vendor(db, vendor_id, lock=True)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status_code=422, detail="Provide at least one vendor field to update.")
    if any(changes.get(field) is None for field in ("name", "currency", "is_active") if field in changes):
        raise HTTPException(status_code=422, detail="Vendor name, currency, and active state cannot be cleared.")
    for key, value in changes.items():
        setattr(vendor, key, value)
    _add_event(db, principal, "vendor", vendor.id, "vendor.updated", f"Vendor {vendor.name} updated.", changes)
    db.commit()
    db.refresh(vendor)
    return vendor


@router.post("/purchase-requests", response_model=PurchaseRequestRead, status_code=status.HTTP_201_CREATED)
def create_purchase_request(
    payload: PurchaseRequestCreate,
    principal: AdminPrincipal,
    db: Session = db_dependency,
):
    if principal.sourcepoint_user_id in payload.approver_sourcepoint_ids:
        raise HTTPException(status_code=422, detail="A requester cannot approve their own purchase request.")
    purchase_request = PurchaseRequest(
        tenant_id=_tenant_id(),
        request_number=_new_code("SP-PR"),
        requester_sourcepoint_id=principal.sourcepoint_user_id,
        requester_name=principal.name,
        department=payload.department,
        cost_center=payload.cost_center,
        business_justification=payload.business_justification.strip(),
        currency=payload.currency,
        status="Draft",
    )
    db.add(purchase_request)
    db.flush()
    for line in payload.lines:
        db.add(PurchaseRequestLine(purchase_request_id=purchase_request.id, **line.model_dump()))
    approver_names = payload.approver_names or [f"SourcePoint user #{user_id}" for user_id in payload.approver_sourcepoint_ids]
    for sequence, (approver_id, approver_name) in enumerate(zip(payload.approver_sourcepoint_ids, approver_names), start=1):
        db.add(PurchaseApprovalStep(
            purchase_request_id=purchase_request.id,
            sequence=sequence,
            approver_sourcepoint_id=approver_id,
            approver_name=approver_name,
            status="Waiting",
        ))
    _add_event(db, principal, "purchase_request", purchase_request.id, "purchase_request.created", "Purchase request created as a draft.", {
        "request_number": purchase_request.request_number,
        "line_count": len(payload.lines),
        "approval_count": len(payload.approver_sourcepoint_ids),
    })
    db.commit()
    db.refresh(purchase_request)
    return _request_read(db, purchase_request)


@router.get("/purchase-requests", response_model=list[PurchaseRequestRead])
def list_purchase_requests(
    principal: AdminPrincipal,
    db: Session = db_dependency,
    request_status: str | None = Query(default=None, alias="status", max_length=30),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    stmt = select(PurchaseRequest).where(PurchaseRequest.tenant_id == _tenant_id())
    if request_status:
        stmt = stmt.where(PurchaseRequest.status == request_status)
    requests = db.scalars(stmt.order_by(PurchaseRequest.created_at.desc(), PurchaseRequest.id.desc()).offset(offset).limit(limit)).all()
    return [_request_read(db, item) for item in requests]


@router.get("/purchase-requests/{request_id}", response_model=PurchaseRequestRead)
def get_purchase_request(request_id: int, principal: AdminPrincipal, db: Session = db_dependency):
    return _request_read(db, _get_request(db, request_id))


@router.post("/purchase-requests/{request_id}/submit", response_model=PurchaseRequestRead)
def submit_purchase_request(request_id: int, principal: AdminPrincipal, db: Session = db_dependency):
    purchase_request = _get_request(db, request_id, lock=True)
    if purchase_request.requester_sourcepoint_id != principal.sourcepoint_user_id:
        raise HTTPException(status_code=403, detail="Only the requester can submit this purchase request.")
    if purchase_request.status != "Draft":
        raise HTTPException(status_code=409, detail="Only draft purchase requests can be submitted.")
    steps = db.scalars(
        select(PurchaseApprovalStep)
        .where(PurchaseApprovalStep.purchase_request_id == purchase_request.id)
        .order_by(PurchaseApprovalStep.sequence)
        .with_for_update()
    ).all()
    if not steps:
        raise HTTPException(status_code=409, detail="A purchase request needs at least one approval step.")
    steps[0].status = "Pending"
    purchase_request.status = "Pending Approval"
    purchase_request.submitted_at = datetime.now(timezone.utc)
    _add_event(db, principal, "purchase_request", purchase_request.id, "purchase_request.submitted", "Purchase request submitted for sequential approval.", {
        "first_approver_sourcepoint_id": steps[0].approver_sourcepoint_id,
    })
    db.commit()
    db.refresh(purchase_request)
    return _request_read(db, purchase_request)


@router.post("/purchase-requests/{request_id}/decision", response_model=PurchaseRequestRead)
def decide_purchase_request(
    request_id: int,
    payload: PurchaseApprovalDecision,
    principal: AdminPrincipal,
    db: Session = db_dependency,
):
    purchase_request = _get_request(db, request_id, lock=True)
    if purchase_request.status != "Pending Approval":
        raise HTTPException(status_code=409, detail="This purchase request is not awaiting approval.")
    if purchase_request.requester_sourcepoint_id == principal.sourcepoint_user_id:
        raise HTTPException(status_code=403, detail="A requester cannot approve their own purchase request.")
    step = db.scalar(
        select(PurchaseApprovalStep)
        .where(PurchaseApprovalStep.purchase_request_id == purchase_request.id, PurchaseApprovalStep.status == "Pending")
        .order_by(PurchaseApprovalStep.sequence)
        .with_for_update()
    )
    if step is None:
        raise HTTPException(status_code=409, detail="No active approval step exists for this request.")
    if step.approver_sourcepoint_id != principal.sourcepoint_user_id:
        raise HTTPException(status_code=403, detail="This request is assigned to a different approver.")
    step.status = "Approved" if payload.decision == "approve" else "Rejected"
    step.decision_comment = payload.comment
    step.decided_at = datetime.now(timezone.utc)
    if payload.decision == "reject":
        purchase_request.status = "Rejected"
        purchase_request.closed_at = step.decided_at
        db.query(PurchaseApprovalStep).filter(
            PurchaseApprovalStep.purchase_request_id == purchase_request.id,
            PurchaseApprovalStep.status == "Waiting",
        ).update({PurchaseApprovalStep.status: "Skipped"}, synchronize_session=False)
    else:
        next_step = db.scalar(
            select(PurchaseApprovalStep)
            .where(
                PurchaseApprovalStep.purchase_request_id == purchase_request.id,
                PurchaseApprovalStep.sequence > step.sequence,
                PurchaseApprovalStep.status == "Waiting",
            )
            .order_by(PurchaseApprovalStep.sequence)
            .with_for_update()
        )
        if next_step is None:
            purchase_request.status = "Approved"
        else:
            next_step.status = "Pending"
    _add_event(db, principal, "purchase_request", purchase_request.id, f"purchase_request.{payload.decision}d", f"Purchase request {payload.decision}d by approver {step.sequence}.", {
        "approval_step": step.sequence,
        "decision_comment": payload.comment,
        "request_status": purchase_request.status,
    })
    db.commit()
    db.refresh(purchase_request)
    return _request_read(db, purchase_request)


@router.post("/purchase-requests/{request_id}/cancel", response_model=PurchaseRequestRead)
def cancel_purchase_request(request_id: int, principal: AdminPrincipal, db: Session = db_dependency):
    purchase_request = _get_request(db, request_id, lock=True)
    if purchase_request.requester_sourcepoint_id != principal.sourcepoint_user_id:
        raise HTTPException(status_code=403, detail="Only the requester can cancel this purchase request.")
    if purchase_request.status not in {"Draft", "Pending Approval", "Approved"}:
        raise HTTPException(status_code=409, detail="This purchase request cannot be cancelled in its current state.")
    if db.scalar(select(PurchaseOrder.id).where(PurchaseOrder.purchase_request_id == purchase_request.id)):
        raise HTTPException(status_code=409, detail="The request already has a purchase order.")
    db.query(PurchaseApprovalStep).filter(
        PurchaseApprovalStep.purchase_request_id == purchase_request.id,
        PurchaseApprovalStep.status.in_(["Waiting", "Pending"]),
    ).update({PurchaseApprovalStep.status: "Skipped"}, synchronize_session=False)
    purchase_request.status = "Cancelled"
    purchase_request.closed_at = datetime.now(timezone.utc)
    _add_event(db, principal, "purchase_request", purchase_request.id, "purchase_request.cancelled", "Purchase request cancelled by its requester.")
    db.commit()
    db.refresh(purchase_request)
    return _request_read(db, purchase_request)


@router.post("/purchase-requests/{request_id}/issue-order", response_model=PurchaseOrderRead, status_code=status.HTTP_201_CREATED)
def issue_purchase_order(
    request_id: int,
    payload: PurchaseOrderIssue,
    principal: AdminPrincipal,
    db: Session = db_dependency,
):
    purchase_request = _get_request(db, request_id, lock=True)
    if purchase_request.status != "Approved":
        raise HTTPException(status_code=409, detail="A purchase order can only be issued for a fully approved request.")
    vendor = _get_vendor(db, payload.vendor_id, lock=True)
    if not vendor.is_active:
        raise HTTPException(status_code=409, detail="An inactive vendor cannot receive a new purchase order.")
    if vendor.currency != purchase_request.currency:
        raise HTTPException(status_code=422, detail="Vendor and request currencies must match until foreign-exchange handling is configured.")
    request_lines = db.scalars(
        select(PurchaseRequestLine)
        .where(PurchaseRequestLine.purchase_request_id == purchase_request.id)
        .order_by(PurchaseRequestLine.id)
    ).all()
    order = PurchaseOrder(
        tenant_id=_tenant_id(),
        order_number=_new_code("SP-PO"),
        purchase_request_id=purchase_request.id,
        vendor_id=vendor.id,
        vendor_name_snapshot=vendor.name,
        vendor_legal_name_snapshot=vendor.legal_name,
        vendor_tax_identifier_snapshot=vendor.tax_identifier,
        vendor_email_snapshot=vendor.email,
        vendor_address_snapshot=vendor.address,
        vendor_payment_terms_snapshot=vendor.payment_terms,
        status="Issued",
        currency=purchase_request.currency,
        expected_delivery_date=payload.expected_delivery_date,
        notes=payload.notes,
        issued_by_sourcepoint_id=principal.sourcepoint_user_id,
    )
    db.add(order)
    db.flush()
    for line in request_lines:
        db.add(PurchaseOrderLine(
            purchase_order_id=order.id,
            purchase_request_line_id=line.id,
            name=line.name,
            asset_type=line.asset_type,
            category=line.category,
            brand=line.brand,
            model_number=line.model_number,
            description=line.description,
            quantity=line.quantity,
            received_quantity=0,
            unit_cost=line.estimated_unit_cost,
        ))
    purchase_request.status = "Ordered"
    purchase_request.closed_at = datetime.now(timezone.utc)
    _add_event(db, principal, "purchase_request", purchase_request.id, "purchase_order.issued", f"Purchase order {order.order_number} issued to {vendor.name}.", {
        "order_id": order.id,
        "order_number": order.order_number,
        "vendor_id": vendor.id,
    })
    _add_event(db, principal, "purchase_order", order.id, "purchase_order.issued", f"Purchase order {order.order_number} issued.", {
        "request_number": purchase_request.request_number,
        "vendor_id": vendor.id,
    })
    db.commit()
    db.refresh(order)
    return _order_read(db, order)


@router.get("/purchase-orders", response_model=list[PurchaseOrderRead])
def list_purchase_orders(
    principal: AdminPrincipal,
    db: Session = db_dependency,
    order_status: str | None = Query(default=None, alias="status", max_length=30),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    stmt = select(PurchaseOrder).where(PurchaseOrder.tenant_id == _tenant_id())
    if order_status:
        stmt = stmt.where(PurchaseOrder.status == order_status)
    orders = db.scalars(stmt.order_by(PurchaseOrder.issued_at.desc(), PurchaseOrder.id.desc()).offset(offset).limit(limit)).all()
    return [_order_read(db, order) for order in orders]


@router.get("/purchase-orders/{order_id}", response_model=PurchaseOrderRead)
def get_purchase_order(order_id: int, principal: AdminPrincipal, db: Session = db_dependency):
    return _order_read(db, _get_order(db, order_id))


@router.post("/purchase-orders/{order_id}/receive", response_model=PurchaseOrderRead)
def receive_purchase_order(
    order_id: int,
    payload: PurchaseOrderReceive,
    principal: AdminPrincipal,
    db: Session = db_dependency,
    idempotency_key: str = Header(min_length=8, max_length=128, alias="Idempotency-Key"),
):
    fingerprint_payload = {"order_id": order_id, "payload": payload.model_dump(mode="json")}
    fingerprint = hashlib.sha256(json.dumps(fingerprint_payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    prior_receipt = db.scalar(select(PurchaseReceipt).where(
        PurchaseReceipt.tenant_id == _tenant_id(),
        PurchaseReceipt.idempotency_key == idempotency_key,
    ))
    if prior_receipt is not None:
        if prior_receipt.request_fingerprint != fingerprint:
            raise HTTPException(status_code=409, detail="This Idempotency-Key was already used for a different receipt.")
        return _order_read(db, _get_order(db, prior_receipt.purchase_order_id))
    order = _get_order(db, order_id, lock=True)
    # Recheck after taking the order lock so a concurrent retry observes the first commit.
    prior_receipt = db.scalar(select(PurchaseReceipt).where(
        PurchaseReceipt.tenant_id == _tenant_id(),
        PurchaseReceipt.idempotency_key == idempotency_key,
    ))
    if prior_receipt is not None:
        if prior_receipt.request_fingerprint != fingerprint:
            raise HTTPException(status_code=409, detail="This Idempotency-Key was already used for a different receipt.")
        return _order_read(db, _get_order(db, prior_receipt.purchase_order_id))
    if order.status not in {"Issued", "Partially Received"}:
        raise HTTPException(status_code=409, detail="Only open purchase orders can receive goods.")
    request = _get_request(db, order.purchase_request_id)
    vendor = _get_vendor(db, order.vendor_id)
    line_ids = [item.purchase_order_line_id for item in payload.lines]
    order_lines = db.scalars(
        select(PurchaseOrderLine)
        .where(PurchaseOrderLine.purchase_order_id == order.id, PurchaseOrderLine.id.in_(line_ids))
        .order_by(PurchaseOrderLine.id)
        .with_for_update()
    ).all()
    lines_by_id = {line.id: line for line in order_lines}
    if len(lines_by_id) != len(line_ids):
        raise HTTPException(status_code=422, detail="Every receipt line must belong to this purchase order.")
    serial_numbers = [serial for item in payload.lines for serial in (item.serial_numbers or [])]
    if len(serial_numbers) != len(set(serial_numbers)):
        raise HTTPException(status_code=422, detail="A serial number can be received only once in a receipt.")
    if serial_numbers:
        existing = db.scalars(select(Asset.serial_number).where(
            Asset.tenant_id == _tenant_id(),
            func.upper(Asset.serial_number).in_(serial_numbers),
        )).all()
        if existing:
            raise HTTPException(status_code=409, detail=f"Serial number already exists in inventory: {existing[0]}.")
    for receipt_line in payload.lines:
        order_line = lines_by_id[receipt_line.purchase_order_line_id]
        if receipt_line.quantity > order_line.quantity - order_line.received_quantity:
            raise HTTPException(status_code=409, detail=f"Receipt exceeds remaining quantity for {order_line.name}.")
        if receipt_line.serial_numbers is not None and len(receipt_line.serial_numbers) != receipt_line.quantity:
            raise HTTPException(status_code=422, detail="Provide exactly one serial number for each received unit, or omit serials.")

    receipt_details: list[dict] = []
    for receipt_line in payload.lines:
        order_line = lines_by_id[receipt_line.purchase_order_line_id]
        serials = receipt_line.serial_numbers or [None] * receipt_line.quantity
        received_asset_public_ids: list[str] = []
        for serial in serials:
            asset = Asset(
                tenant_id=_tenant_id(),
                asset_code=_new_code("SP-AST"),
                name=order_line.name,
                asset_type=order_line.asset_type,
                category=order_line.category,
                serial_number=serial,
                brand=order_line.brand,
                model_number=order_line.model_number,
                purchase_order_number=order.order_number,
                vendor_name=order.vendor_name_snapshot,
                purchase_date=receipt_line.received_date or datetime.now(timezone.utc).date(),
                purchase_price=order_line.unit_cost,
                currency=order.currency,
                warranty_expiry=receipt_line.warranty_expiry,
                status="In Storage",
                condition="New",
                location=receipt_line.location,
                department=receipt_line.department or request.department,
                cost_center=receipt_line.cost_center or request.cost_center,
                notes=f"Received from purchase order {order.order_number}.",
            )
            db.add(asset)
            db.flush()
            received_asset_public_ids.append(str(asset.public_id))
            if asset.serial_number:
                db.add(AssetSerialRegistry(
                    tenant_id=asset.tenant_id,
                    asset_id=asset.id,
                    serial_number=asset.serial_number,
                ))
            db.add(AssetEvent(
                asset_id=asset.id,
                event_type="asset.received",
                actor_sourcepoint_id=principal.sourcepoint_user_id,
                actor_name=principal.name,
                summary=f"Asset received against purchase order {order.order_number}.",
                details={"purchase_order_id": order.id, "purchase_order_number": order.order_number, "vendor_id": vendor.id},
            ))
        order_line.received_quantity += receipt_line.quantity
        receipt_details.append({
            "purchase_order_line_id": order_line.id,
            "quantity": receipt_line.quantity,
            "asset_public_ids": received_asset_public_ids,
        })
    remaining = db.scalar(select(PurchaseOrderLine.id).where(
        PurchaseOrderLine.purchase_order_id == order.id,
        PurchaseOrderLine.received_quantity < PurchaseOrderLine.quantity,
    ).limit(1))
    received_summary = [{"purchase_order_line_id": item.purchase_order_line_id, "quantity": item.quantity} for item in payload.lines]
    if remaining is None:
        order.status = "Received"
        order.closed_at = datetime.now(timezone.utc)
        request.status = "Received"
        request.closed_at = order.closed_at
    else:
        order.status = "Partially Received"
        request.status = "Partially Received"
    receipt = PurchaseReceipt(
        tenant_id=_tenant_id(),
        receipt_number=_new_code("SP-RCV"),
        purchase_order_id=order.id,
        idempotency_key=idempotency_key,
        request_fingerprint=fingerprint,
        received_by_sourcepoint_id=principal.sourcepoint_user_id,
        details={"lines": receipt_details, "order_status_after_receipt": order.status},
    )
    db.add(receipt)
    db.flush()
    _add_event(db, principal, "purchase_order", order.id, "purchase_order.received", f"Goods received against purchase order {order.order_number}.", {
        "lines": received_summary,
        "order_status": order.status,
    })
    _add_event(db, principal, "purchase_request", request.id, "purchase_order.received", f"Goods received against purchase order {order.order_number}.", {
        "order_id": order.id,
        "order_number": order.order_number,
        "lines": received_summary,
    })
    db.commit()
    db.refresh(order)
    return _order_read(db, order)
