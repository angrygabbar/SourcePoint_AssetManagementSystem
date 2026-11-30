from __future__ import annotations

import secrets
from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.audit import enqueue_event, record_event
from app.auth import AdminPrincipal, Principal
from app.config import get_settings
from app.database import get_db
from app.models import Asset, AssetEvent, AssetSerialRegistry, AssignmentHistory, MaintenanceWorkOrder, OutboxEvent
from app.policies import DEFAULT_TERMS_AND_CONDITIONS
from app.schemas import (
    AcceptTermsRequest,
    AssignmentRead,
    AssetCreate,
    AssetPage,
    AssetRead,
    AssetUpdate,
    AssignmentRequest,
    CancelRequest,
    EventRead,
    OutboxRead,
    PublicAssetRead,
    ResendNotificationRequest,
    ReturnRequest,
    SaleRequest,
    StatusChangeRequest,
    WorkOrderCreate,
    WorkOrderRead,
    WorkOrderUpdate,
)

router = APIRouter()
db_dependency = Depends(get_db)

ASSET_STATUSES = {"Active", "In Storage", "Under Repair", "Sold", "Retired", "Lost", "Cancelled"}
ASSET_CONDITIONS = {"New", "Good", "Fair", "Poor", "Damaged"}


def _tenant_query(db: Session, principal: Principal):
    return select(Asset).where(
        Asset.tenant_id == get_settings().tenant_id,
        Asset.deleted_at.is_(None),
    )


def _get_asset(db: Session, principal: Principal, public_id: UUID) -> Asset:
    asset = db.scalar(_tenant_query(db, principal).where(Asset.public_id == public_id))
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found.")
    return asset


def _asset_code() -> str:
    return f"SP-AST-{_utc_today():%Y%m%d}-{secrets.token_hex(8).upper()}"


def _new_share_token() -> str:
    return secrets.token_urlsafe(32)[:64]


def _utc_today() -> date:
    return datetime.now(timezone.utc).date()


def _close_assignment(db: Session, asset: Asset, condition: str | None, notes: str | None) -> None:
    current = db.scalar(
        select(AssignmentHistory)
        .where(AssignmentHistory.asset_id == asset.id, AssignmentHistory.returned_at.is_(None))
        .order_by(AssignmentHistory.assigned_at.desc())
    )
    if current:
        current.returned_at = datetime.now(timezone.utc)
        current.return_condition = condition
        current.notes = notes


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(db: Session = db_dependency) -> dict[str, str]:
    db.execute(select(1))
    return {"status": "ready"}


@router.get("/api/v1/dashboard")
def dashboard(principal: AdminPrincipal, db: Session = db_dependency):
    base = select(Asset).where(
        Asset.tenant_id == get_settings().tenant_id,
        Asset.deleted_at.is_(None),
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    counts = {}
    for lifecycle_status in sorted(ASSET_STATUSES):
        counts[lifecycle_status.lower().replace(" ", "_")] = db.scalar(
            select(func.count()).where(
                Asset.tenant_id == get_settings().tenant_id,
                Asset.deleted_at.is_(None),
                Asset.status == lifecycle_status,
            )
        ) or 0
    assigned = db.scalar(select(func.count()).where(
        Asset.tenant_id == get_settings().tenant_id,
        Asset.deleted_at.is_(None),
        Asset.assigned_to_id.is_not(None),
        Asset.status == "Active",
    )) or 0
    today = _utc_today()
    warranty_window = date.fromordinal(today.toordinal() + 30)
    expiring = db.scalar(select(func.count()).where(
        Asset.tenant_id == get_settings().tenant_id,
        Asset.deleted_at.is_(None),
        Asset.warranty_expiry >= today,
        Asset.warranty_expiry <= warranty_window,
    )) or 0
    value_rows = db.execute(select(Asset.currency, func.sum(Asset.purchase_price)).where(
        Asset.tenant_id == get_settings().tenant_id,
        Asset.deleted_at.is_(None),
        Asset.status.in_(["Active", "In Storage", "Under Repair"]),
    ).group_by(Asset.currency)).all()
    book_values = {currency: str(value or Decimal("0.00")) for currency, value in value_rows}
    single_currency = next(iter(book_values), "INR") if len(book_values) <= 1 else None
    return {
        "total_assets": total,
        "assigned_assets": assigned,
        "warranty_expiring_30_days": expiring,
        "active_book_value": book_values.get(single_currency, "0.00") if single_currency else None,
        "active_book_value_currency": single_currency,
        "active_book_value_by_currency": book_values,
        "by_status": counts,
    }


@router.get("/api/v1/assets", response_model=AssetPage)
def list_assets(
    principal: AdminPrincipal,
    db: Session = db_dependency,
    q: str | None = Query(default=None, max_length=200),
    status_filter: str | None = Query(default=None, alias="status", max_length=30),
    asset_type: str | None = Query(default=None, max_length=50),
    assigned_to_id: int | None = Query(default=None, gt=0),
    location: str | None = Query(default=None, max_length=200),
    warranty_expiring_before: date | None = None,
    include_deleted: bool = False,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    stmt = select(Asset).where(Asset.tenant_id == get_settings().tenant_id)
    if not include_deleted:
        stmt = stmt.where(Asset.deleted_at.is_(None))
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(
            Asset.asset_code.ilike(pattern), Asset.name.ilike(pattern),
            Asset.serial_number.ilike(pattern), Asset.brand.ilike(pattern),
            Asset.model_number.ilike(pattern), Asset.assigned_to_name.ilike(pattern),
        ))
    if status_filter:
        stmt = stmt.where(Asset.status == status_filter)
    if asset_type:
        stmt = stmt.where(Asset.asset_type == asset_type)
    if assigned_to_id is not None:
        stmt = stmt.where(Asset.assigned_to_id == assigned_to_id)
    if location:
        stmt = stmt.where(Asset.location.ilike(f"%{location.strip()}%"))
    if warranty_expiring_before:
        stmt = stmt.where(Asset.warranty_expiry <= warranty_expiring_before)

    count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
    total = db.scalar(count_stmt) or 0
    assets = db.scalars(stmt.order_by(Asset.updated_at.desc(), Asset.id.desc()).offset(offset).limit(limit)).all()
    return AssetPage(items=assets, total=total, limit=limit, offset=offset)


@router.post("/api/v1/assets", response_model=AssetRead, status_code=status.HTTP_201_CREATED)
def create_asset(payload: AssetCreate, principal: AdminPrincipal, db: Session = db_dependency):
    data = payload.model_dump()
    if data["status"] not in {"Active", "In Storage"}:
        raise HTTPException(422, "Create the asset in Active or In Storage, then use lifecycle actions to change status.")
    if data["condition"] not in ASSET_CONDITIONS:
        raise HTTPException(422, "Unsupported asset condition.")
    data["asset_code"] = data.get("asset_code") or _asset_code()
    if not data.get("terms_and_conditions"):
        data["terms_and_conditions"] = DEFAULT_TERMS_AND_CONDITIONS
    if data.get("serial_number") and db.scalar(select(Asset.id).where(
        Asset.tenant_id == get_settings().tenant_id,
        func.upper(Asset.serial_number) == data["serial_number"],
    )):
        raise HTTPException(status_code=409, detail="An asset with this serial number is already registered.")
    asset = Asset(tenant_id=get_settings().tenant_id, **data)
    db.add(asset)
    db.flush()
    if asset.serial_number:
        db.add(AssetSerialRegistry(tenant_id=asset.tenant_id, asset_id=asset.id, serial_number=asset.serial_number))
    record_event(db, asset, principal, "asset.created", "Asset added to inventory.", {"asset_code": asset.asset_code})
    db.commit()
    db.refresh(asset)
    return asset


@router.get("/api/v1/assets/{public_id}", response_model=AssetRead)
def get_asset(public_id: UUID, principal: AdminPrincipal, db: Session = db_dependency):
    return _get_asset(db, principal, public_id)


@router.get("/api/v1/assets/by-legacy-id/{legacy_id}", response_model=AssetRead)
def get_asset_by_legacy_id(legacy_id: int, principal: AdminPrincipal, db: Session = db_dependency):
    asset = db.scalar(_tenant_query(db, principal).where(Asset.legacy_asset_id == legacy_id))
    if asset is None:
        raise HTTPException(status_code=404, detail="Legacy asset not found.")
    return asset


@router.patch("/api/v1/assets/{public_id}", response_model=AssetRead)
def update_asset(
    public_id: UUID,
    payload: AssetUpdate,
    principal: AdminPrincipal,
    db: Session = db_dependency,
    if_match: str | None = Header(default=None, alias="If-Match"),
):
    asset = _get_asset(db, principal, public_id)
    if if_match:
        expected = if_match.strip('"')
        if expected.isdigit() and int(expected) != asset.version:
            raise HTTPException(status_code=409, detail="Asset changed since it was loaded. Refresh and retry.")
    changes = payload.model_dump(exclude_unset=True)
    if "status" in changes and changes["status"] != asset.status:
        raise HTTPException(status_code=409, detail="Use the status transition endpoint to change asset lifecycle state.")
    sale_fields = {"sold_to_name", "sold_to_email", "sold_date", "sale_price"}
    if sale_fields.intersection(changes) and asset.asset_action != "sold":
        raise HTTPException(status_code=409, detail="Use the sale action to record an asset sale.")
    if asset.asset_action == "sold" and changes.get("sold_to_email", asset.sold_to_email) is None:
        raise HTTPException(status_code=422, detail="A buyer email is required for a sold asset.")
    if "condition" in changes and changes["condition"] not in ASSET_CONDITIONS:
        raise HTTPException(status_code=422, detail="Unsupported asset condition.")
    if "serial_number" in changes and changes["serial_number"] != asset.serial_number:
        if changes["serial_number"] and db.scalar(select(Asset.id).where(
            Asset.tenant_id == asset.tenant_id,
            func.upper(Asset.serial_number) == changes["serial_number"],
            Asset.id != asset.id,
        )):
            raise HTTPException(status_code=409, detail="An asset with this serial number is already registered.")
    sensitive_sale_fields = {
        "name", "asset_type", "serial_number", "brand", "model_number", "condition",
        "processor", "ram", "storage_spec", "display", "graphics", "operating_system",
        "battery", "color", "sold_to_name", "sold_to_email", "sold_date", "sale_price",
        "terms_and_conditions",
    }
    before = {key: getattr(asset, key) for key in changes}
    actual_changes = {key for key in changes if before[key] != changes[key]}
    for key, value in changes.items():
        setattr(asset, key, value)
    if "serial_number" in changes and changes["serial_number"] != before.get("serial_number"):
        registry = db.scalar(select(AssetSerialRegistry).where(AssetSerialRegistry.asset_id == asset.id).with_for_update())
        if asset.serial_number:
            if registry is None:
                db.add(AssetSerialRegistry(tenant_id=asset.tenant_id, asset_id=asset.id, serial_number=asset.serial_number))
            else:
                registry.serial_number = asset.serial_number
        elif registry is not None:
            db.delete(registry)
    if "sold_to_email" in changes and asset.sold_to_email:
        asset.sold_to_email = asset.sold_to_email.strip().lower()
    if asset.asset_action == "sold" and sensitive_sale_fields.intersection(actual_changes):
        if "terms_and_conditions" in changes and not changes["terms_and_conditions"]:
            asset.terms_and_conditions = DEFAULT_TERMS_AND_CONDITIONS
        asset.sale_terms_email_sent_at = None
        asset.sale_terms_accepted_at = None
        asset.sale_terms_accepted_ip = None
        asset.sale_terms_acceptance_user_agent = None
        asset.delivery_receipt_sent_at = None
        asset.share_token = _new_share_token()
        enqueue_event(db, asset, "asset.sale_terms.requested", {
            "email": asset.sold_to_email,
            "share_token": asset.share_token,
        })
    after = {key: getattr(asset, key) for key in changes}
    changed = {key: {"from": str(before[key]), "to": str(after[key])} for key in changes if before[key] != after[key]}
    if changed:
        record_event(db, asset, principal, "asset.updated", "Asset details updated.", changed)
    db.commit()
    db.refresh(asset)
    return asset


@router.post("/api/v1/assets/{public_id}/assign", response_model=AssetRead)
def assign_asset(public_id: UUID, payload: AssignmentRequest, principal: AdminPrincipal, db: Session = db_dependency):
    asset = _get_asset(db, principal, public_id)
    if asset.status not in {"Active", "In Storage"}:
        raise HTTPException(status_code=409, detail=f"An asset in {asset.status} status cannot be assigned.")
    previous_assignee = asset.assigned_to_id
    _close_assignment(db, asset, "Good", "Assignment changed" if previous_assignee else None)
    asset.asset_action = "assigned"
    asset.assigned_to_id = payload.assignee_sourcepoint_id
    asset.assigned_to_name = payload.assignee_name
    asset.assigned_to_email = payload.assignee_email
    asset.authorized_by_id = principal.sourcepoint_user_id
    asset.authorized_by_name = principal.name
    asset.allocation_date = _utc_today()
    asset.status = "Active"
    asset.share_token = _new_share_token()
    db.add(AssignmentHistory(
        asset_id=asset.id,
        assignee_sourcepoint_id=payload.assignee_sourcepoint_id,
        assignee_name=payload.assignee_name,
        assignee_email=payload.assignee_email,
        assigned_by_sourcepoint_id=principal.sourcepoint_user_id,
        notes=payload.notes,
    ))
    record_event(db, asset, principal, "asset.assigned", "Asset assigned to a SourcePoint user.", {
        "assignee_sourcepoint_id": payload.assignee_sourcepoint_id,
        "previous_assignee_sourcepoint_id": previous_assignee,
    })
    enqueue_event(db, asset, "asset.assignment.created", {
        "asset_public_id": str(asset.public_id), "asset_code": asset.asset_code,
        "assignee_sourcepoint_id": payload.assignee_sourcepoint_id,
        "assignee_name": payload.assignee_name, "assignee_email": payload.assignee_email,
        "share_token": asset.share_token,
    })
    db.commit()
    db.refresh(asset)
    return asset


@router.post("/api/v1/assets/{public_id}/return", response_model=AssetRead)
def return_asset(public_id: UUID, payload: ReturnRequest, principal: AdminPrincipal, db: Session = db_dependency):
    asset = _get_asset(db, principal, public_id)
    if asset.asset_action != "assigned" or asset.assigned_to_id is None:
        raise HTTPException(status_code=409, detail="This asset has no active assignment to return.")
    if asset.status != "Active":
        raise HTTPException(status_code=409, detail=f"An asset in {asset.status} status cannot be returned through the normal handover flow.")
    if payload.return_condition and payload.return_condition not in ASSET_CONDITIONS:
        raise HTTPException(status_code=422, detail="Unsupported return condition.")
    _close_assignment(db, asset, payload.return_condition, payload.notes)
    previous = asset.assigned_to_id
    asset.asset_action = None
    asset.assigned_to_id = None
    asset.assigned_to_name = None
    asset.assigned_to_email = None
    asset.allocation_date = None
    asset.share_token = None
    asset.condition = payload.return_condition or asset.condition
    asset.status = "In Storage"
    record_event(db, asset, principal, "asset.returned", "Assigned asset returned to inventory.", {
        "previous_assignee_sourcepoint_id": previous, "return_condition": payload.return_condition,
    })
    db.commit()
    db.refresh(asset)
    return asset


@router.post("/api/v1/assets/{public_id}/sell", response_model=AssetRead)
def sell_asset(public_id: UUID, payload: SaleRequest, principal: AdminPrincipal, db: Session = db_dependency):
    asset = _get_asset(db, principal, public_id)
    if asset.status not in {"Active", "In Storage"}:
        raise HTTPException(status_code=409, detail=f"An asset in {asset.status} status cannot be sold.")
    _close_assignment(db, asset, "Good", "Asset sold")
    asset.asset_action = "sold"
    asset.assigned_to_id = None
    asset.assigned_to_name = None
    asset.assigned_to_email = None
    asset.allocation_date = None
    asset.sold_to_name = payload.sold_to_name
    asset.sold_to_email = payload.sold_to_email.strip().lower()
    asset.sold_date = payload.sold_date or _utc_today()
    asset.sale_price = payload.sale_price
    asset.terms_and_conditions = payload.terms_and_conditions or asset.terms_and_conditions
    asset.status = "Sold"
    asset.authorized_by_id = principal.sourcepoint_user_id
    asset.authorized_by_name = principal.name
    asset.sale_terms_email_sent_at = None
    asset.sale_terms_accepted_at = None
    asset.sale_terms_accepted_ip = None
    asset.sale_terms_acceptance_user_agent = None
    asset.delivery_receipt_sent_at = None
    asset.share_token = _new_share_token()
    record_event(db, asset, principal, "asset.sold", "Asset marked as sold; buyer acceptance is pending.", {
        "buyer_email": asset.sold_to_email, "sale_price": str(asset.sale_price) if asset.sale_price is not None else None,
    })
    enqueue_event(db, asset, "asset.sale_terms.requested", {
        "asset_public_id": str(asset.public_id), "asset_code": asset.asset_code,
        "buyer_name": asset.sold_to_name, "buyer_email": asset.sold_to_email,
        "share_token": asset.share_token,
    })
    db.commit()
    db.refresh(asset)
    return asset


@router.post("/api/v1/assets/{public_id}/cancel", response_model=AssetRead)
def cancel_asset(public_id: UUID, payload: CancelRequest, principal: AdminPrincipal, db: Session = db_dependency):
    asset = _get_asset(db, principal, public_id)
    if asset.status == "Cancelled":
        raise HTTPException(status_code=409, detail="Asset is already cancelled.")
    recipient_email = asset.sold_to_email if asset.asset_action == "sold" else asset.assigned_to_email
    _close_assignment(db, asset, None, payload.reason)
    asset.status = "Cancelled"
    asset.cancelled_at = datetime.now(timezone.utc)
    asset.cancellation_reason = payload.reason
    asset.share_token = None
    asset.sale_terms_email_sent_at = None
    asset.sale_terms_accepted_at = None
    asset.sale_terms_accepted_ip = None
    asset.sale_terms_acceptance_user_agent = None
    asset.delivery_receipt_sent_at = None
    record_event(db, asset, principal, "asset.cancelled", "Asset allocation or sale cancelled.", {"reason": payload.reason})
    enqueue_event(db, asset, "asset.cancelled", {
        "asset_public_id": str(asset.public_id), "asset_code": asset.asset_code,
        "recipient_email": recipient_email, "reason": payload.reason,
    })
    db.commit()
    db.refresh(asset)
    return asset


@router.post("/api/v1/assets/{public_id}/resend-notification", response_model=AssetRead)
def resend_notification(
    public_id: UUID,
    payload: ResendNotificationRequest,
    principal: AdminPrincipal,
    db: Session = db_dependency,
):
    asset = _get_asset(db, principal, public_id)
    kind = payload.notification_type
    if kind == "assignment":
        if asset.asset_action != "assigned" or not asset.assigned_to_id or not asset.assigned_to_email:
            raise HTTPException(status_code=409, detail="This asset has no active assignment email recipient.")
        if not asset.share_token:
            asset.share_token = _new_share_token()
        event_type = "asset.assignment.created"
        event_payload = {
            "asset_public_id": str(asset.public_id), "asset_code": asset.asset_code,
            "assignee_sourcepoint_id": asset.assigned_to_id,
            "assignee_name": asset.assigned_to_name, "assignee_email": asset.assigned_to_email,
            "share_token": asset.share_token,
        }
    elif kind == "sale_terms":
        if asset.asset_action != "sold" or not asset.sold_to_email:
            raise HTTPException(status_code=409, detail="This asset has no active sale terms recipient.")
        if asset.sale_terms_accepted_at:
            raise HTTPException(status_code=409, detail="Sale terms have already been accepted; resend the receipt instead.")
        if not asset.share_token:
            asset.share_token = _new_share_token()
        event_type = "asset.sale_terms.requested"
        event_payload = {
            "asset_public_id": str(asset.public_id), "asset_code": asset.asset_code,
            "buyer_name": asset.sold_to_name, "buyer_email": asset.sold_to_email,
            "share_token": asset.share_token,
        }
    else:
        if asset.asset_action != "sold" or not asset.sold_to_email or not asset.sale_terms_accepted_at:
            raise HTTPException(status_code=409, detail="An accepted asset sale is required to resend a delivery receipt.")
        event_type = "asset.delivery_receipt.requested"
        event_payload = {
            "asset_public_id": str(asset.public_id), "asset_code": asset.asset_code,
            "buyer_name": asset.sold_to_name, "buyer_email": asset.sold_to_email,
        }
    enqueue_event(db, asset, event_type, event_payload)
    record_event(db, asset, principal, "notification.resend_requested", f"Resend requested for {kind} notification.", {
        "notification_type": kind,
    })
    db.commit()
    db.refresh(asset)
    return asset


@router.post("/api/v1/assets/{public_id}/status", response_model=AssetRead)
def change_status(
    public_id: UUID,
    payload: StatusChangeRequest,
    principal: AdminPrincipal,
    db: Session = db_dependency,
):
    asset = _get_asset(db, principal, public_id)
    target = payload.status
    reason = payload.reason
    transitions = {
        "Active": {"In Storage", "Under Repair", "Retired", "Lost"},
        "In Storage": {"Active", "Under Repair", "Retired", "Lost"},
        "Under Repair": {"Active", "In Storage", "Retired", "Lost"},
        "Lost": {"Active", "Retired"},
    }
    if target not in ASSET_STATUSES or target not in transitions.get(asset.status, set()):
        raise HTTPException(status_code=409, detail=f"Transition from {asset.status} to {target} is not allowed.")
    if target == "Active":
        active_work_orders = db.scalar(select(func.count()).where(
            MaintenanceWorkOrder.asset_id == asset.id,
            MaintenanceWorkOrder.status.in_(["Open", "In Progress", "Waiting for Parts"]),
        )) or 0
        if active_work_orders:
            raise HTTPException(status_code=409, detail="Resolve or cancel open maintenance work orders before marking this asset active.")
    previous = asset.status
    asset.status = target
    record_event(db, asset, principal, "asset.status_changed", f"Asset status changed from {previous} to {target}.", {
        "from": previous, "to": target, "reason": reason,
    })
    db.commit()
    db.refresh(asset)
    return asset


@router.delete("/api/v1/assets/{public_id}", status_code=status.HTTP_204_NO_CONTENT)
def archive_asset(public_id: UUID, principal: AdminPrincipal, db: Session = db_dependency):
    asset = _get_asset(db, principal, public_id)
    asset.deleted_at = datetime.now(timezone.utc)
    asset.share_token = None
    record_event(db, asset, principal, "asset.archived", "Asset archived from active inventory.")
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/api/v1/assets/{public_id}/history", response_model=list[EventRead])
def asset_history(public_id: UUID, principal: AdminPrincipal, db: Session = db_dependency):
    asset = _get_asset(db, principal, public_id)
    return db.scalars(
        select(AssetEvent).where(AssetEvent.asset_id == asset.id).order_by(AssetEvent.created_at.desc())
    ).all()


@router.get("/api/v1/assets/{public_id}/assignments", response_model=list[AssignmentRead])
def assignment_history(public_id: UUID, principal: AdminPrincipal, db: Session = db_dependency):
    asset = _get_asset(db, principal, public_id)
    return db.scalars(
        select(AssignmentHistory).where(AssignmentHistory.asset_id == asset.id).order_by(AssignmentHistory.assigned_at.desc())
    ).all()


@router.get("/api/v1/operations/outbox", response_model=list[OutboxRead])
def outbox_status(
    principal: AdminPrincipal,
    db: Session = db_dependency,
    limit: int = Query(default=50, ge=1, le=200),
):
    return db.scalars(
        select(OutboxEvent).order_by(OutboxEvent.published_at.is_(None).desc(), OutboxEvent.created_at.desc()).limit(limit)
    ).all()


@router.post("/api/v1/operations/outbox/{event_id}/retry", response_model=OutboxRead)
def retry_outbox_event(event_id: int, principal: AdminPrincipal, db: Session = db_dependency):
    event = db.get(OutboxEvent, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Outbox event not found.")
    if event.published_at is not None:
        raise HTTPException(status_code=409, detail="Only pending or failed outbox events can be retried.")
    if event.available_at > datetime.now(timezone.utc) and not event.last_error:
        raise HTTPException(status_code=409, detail="This notification is currently being processed.")
    event.attempts = 0
    event.last_error = None
    event.available_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(event)
    return event


@router.get("/api/v1/assets/{public_id}/maintenance", response_model=list[WorkOrderRead])
def list_work_orders(public_id: UUID, principal: AdminPrincipal, db: Session = db_dependency):
    asset = _get_asset(db, principal, public_id)
    return db.scalars(
        select(MaintenanceWorkOrder).where(MaintenanceWorkOrder.asset_id == asset.id).order_by(MaintenanceWorkOrder.opened_at.desc())
    ).all()


@router.post("/api/v1/assets/{public_id}/maintenance", response_model=WorkOrderRead, status_code=201)
def create_work_order(public_id: UUID, payload: WorkOrderCreate, principal: AdminPrincipal, db: Session = db_dependency):
    asset = _get_asset(db, principal, public_id)
    if asset.status not in {"Active", "In Storage", "Under Repair"}:
        raise HTTPException(status_code=409, detail=f"An asset in {asset.status} status cannot enter maintenance.")
    ticket_code = f"AST-MNT-{_utc_today():%Y%m%d}-{secrets.token_hex(8).upper()}"
    previous_status = asset.status
    work_order = MaintenanceWorkOrder(
        asset_id=asset.id,
        ticket_code=ticket_code,
        opened_by_sourcepoint_id=principal.sourcepoint_user_id,
        asset_status_before_repair=previous_status if previous_status in {"Active", "In Storage"} else None,
        **payload.model_dump(),
    )
    db.add(work_order)
    if asset.status in {"Active", "In Storage"}:
        asset.status = "Under Repair"
    db.flush()
    record_event(db, asset, principal, "asset.maintenance.opened", f"Maintenance work order {ticket_code} opened.", {
        "work_order_id": work_order.id, "status_before": previous_status,
    })
    db.commit()
    db.refresh(work_order)
    return work_order


@router.patch("/api/v1/assets/{public_id}/maintenance/{work_order_id}", response_model=WorkOrderRead)
def update_work_order(
    public_id: UUID,
    work_order_id: int,
    payload: WorkOrderUpdate,
    principal: AdminPrincipal,
    db: Session = db_dependency,
):
    asset = _get_asset(db, principal, public_id)
    work_order = db.scalar(select(MaintenanceWorkOrder).where(
        MaintenanceWorkOrder.id == work_order_id, MaintenanceWorkOrder.asset_id == asset.id,
    ))
    if work_order is None:
        raise HTTPException(status_code=404, detail="Maintenance work order not found.")
    changes = payload.model_dump(exclude_unset=True)
    previous_status = work_order.status
    for key, value in changes.items():
        setattr(work_order, key, value)
    if work_order.status != previous_status:
        work_order.resolved_at = (
            datetime.now(timezone.utc)
            if work_order.status in {"Resolved", "Cancelled"}
            else None
        )
    db.flush()
    open_orders = db.scalar(select(func.count()).where(
        MaintenanceWorkOrder.asset_id == asset.id,
        MaintenanceWorkOrder.status.in_(["Open", "In Progress", "Waiting for Parts"]),
    )) or 0
    if open_orders and asset.status in {"Active", "In Storage"}:
        asset.status = "Under Repair"
    elif not open_orders and asset.status == "Under Repair":
        previous_lifecycle_status = db.scalar(
            select(MaintenanceWorkOrder.asset_status_before_repair)
            .where(
                MaintenanceWorkOrder.asset_id == asset.id,
                MaintenanceWorkOrder.asset_status_before_repair.in_(["Active", "In Storage"]),
            )
            .order_by(MaintenanceWorkOrder.opened_at.desc())
            .limit(1)
        )
        asset.status = previous_lifecycle_status or "Active"
    record_event(db, asset, principal, "asset.maintenance.updated", f"Maintenance work order {work_order.ticket_code} updated.", changes)
    db.commit()
    db.refresh(work_order)
    return work_order


@router.get("/api/v1/public/assets/{token}", response_model=PublicAssetRead)
def public_asset(token: str, db: Session = db_dependency):
    asset = db.scalar(select(Asset).where(
        Asset.share_token == token,
        Asset.tenant_id == get_settings().tenant_id,
        Asset.deleted_at.is_(None),
        Asset.status != "Cancelled",
    ))
    if asset is None or not (asset.assigned_to_id or asset.sold_to_email):
        raise HTTPException(status_code=404, detail="This asset link is unavailable.")
    return asset


@router.post("/api/v1/public/assets/{token}/accept")
def accept_sale_terms(token: str, payload: AcceptTermsRequest, request: Request, db: Session = db_dependency):
    asset = db.scalar(select(Asset).where(
        Asset.share_token == token,
        Asset.tenant_id == get_settings().tenant_id,
        Asset.deleted_at.is_(None),
    ))
    if asset is None or asset.asset_action != "sold" or not asset.sold_to_email:
        raise HTTPException(status_code=404, detail="This asset sale is unavailable.")
    if not payload.accept_terms:
        raise HTTPException(status_code=400, detail="Confirm that you accept the terms and conditions.")
    if asset.sale_terms_accepted_at is None:
        forwarded = request.headers.get("x-forwarded-for", request.client.host if request.client else "")
        asset.sale_terms_accepted_at = datetime.now(timezone.utc)
        asset.sale_terms_accepted_ip = forwarded.split(",")[0].strip()[:64]
        asset.sale_terms_acceptance_user_agent = request.headers.get("user-agent", "")[:255]
        record_event(db, asset, None, "asset.sale_terms.accepted", "Buyer accepted the asset sale terms.", {
            "buyer_email": asset.sold_to_email,
        })
        enqueue_event(db, asset, "asset.delivery_receipt.requested", {
            "asset_public_id": str(asset.public_id), "asset_code": asset.asset_code,
            "buyer_name": asset.sold_to_name, "buyer_email": asset.sold_to_email,
        })
        db.commit()
    return {"accepted": True, "accepted_at": asset.sale_terms_accepted_at}
