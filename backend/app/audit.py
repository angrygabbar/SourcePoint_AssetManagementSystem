from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.auth import Principal
from app.models import Asset, AssetEvent, OutboxEvent


def _json_safe(value: Any) -> Any:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return value


def record_event(
    db: Session,
    asset: Asset,
    principal: Principal | None,
    event_type: str,
    summary: str,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        AssetEvent(
            asset_id=asset.id,
            event_type=event_type,
            actor_sourcepoint_id=principal.sourcepoint_user_id if principal else None,
            actor_name=principal.name if principal else "Public link",
            summary=summary,
            details=_json_safe(details or {}),
        )
    )


def enqueue_event(db: Session, asset: Asset, event_type: str, payload: dict[str, Any]) -> None:
    db.add(OutboxEvent(event_type=event_type, aggregate_id=asset.id, payload=_json_safe(payload)))
