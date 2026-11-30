"""Copy SourcePoint's legacy `asset` rows into this service without deleting source data.

Dry run is the default. Pass --apply only after reviewing the counts and backup state.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date, datetime, time, timezone

from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import get_settings  # noqa: E402
from app.models import Asset, AssetEvent, AssetSerialRegistry, AssignmentHistory  # noqa: E402


def normalize_url(url: str) -> str:
    url = url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    if url.startswith("postgresql+psycopg2://"):
        return "postgresql+psycopg://" + url[len("postgresql+psycopg2://"):]
    return url


def assignment_timestamp(value: date | datetime | None, fallback: datetime) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, date):
        return datetime.combine(value, time.min, tzinfo=timezone.utc)
    return fallback if fallback.tzinfo else fallback.replace(tzinfo=timezone.utc)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Commit new rows. Default is a read-only dry run.")
    args = parser.parse_args()

    source_url = normalize_url(os.environ.get("LEGACY_SOURCE_DATABASE_URL", ""))
    target_url = normalize_url(get_settings().database_url)
    if not source_url:
        parser.error("Set LEGACY_SOURCE_DATABASE_URL to the legacy SourcePoint database URL.")
    if source_url == target_url:
        parser.error("Legacy source and asset-service target URLs must be different databases.")

    source_engine = create_engine(source_url, pool_pre_ping=True)
    target_engine = create_engine(target_url, pool_pre_ping=True)
    source_columns = {column["name"] for column in inspect(source_engine).get_columns("asset")}
    required = {"id", "asset_code", "name", "asset_type"}
    if not required.issubset(source_columns):
        raise RuntimeError(f"Legacy `asset` table is missing required columns: {sorted(required - source_columns)}")

    user_join = ""
    selected_identity = ""
    if "user" in inspect(source_engine).get_table_names():
        user_join = ' LEFT JOIN "user" AS assignee ON assignee.id = a.assigned_to_id LEFT JOIN "user" AS authorizer ON authorizer.id = a.authorized_by_id'
        selected_identity = ", assignee.username AS _assigned_to_name, assignee.email AS _assigned_to_email, authorizer.username AS _authorized_by_name"

    legacy_fields = {column.name for column in Asset.__table__.columns}
    reserved = {"id", "public_id", "tenant_id", "legacy_asset_id", "assigned_to_name", "assigned_to_email", "authorized_by_name"}
    copy_fields = (legacy_fields & source_columns) - reserved
    tenant_id = get_settings().tenant_id
    inserted = 0
    already_imported = 0
    try:
        with source_engine.connect() as source_conn, Session(target_engine, autoflush=False, expire_on_commit=False) as target_session:
            existing_ids = set(target_session.scalars(
                select(Asset.legacy_asset_id).where(
                    Asset.tenant_id == tenant_id, Asset.legacy_asset_id.is_not(None)
                )
            ).all())
            existing_codes = set(target_session.scalars(
                select(Asset.asset_code).where(Asset.tenant_id == tenant_id)
            ).all())
            existing_serials = {
                serial.strip().upper() for serial in target_session.scalars(
                    select(Asset.serial_number).where(Asset.tenant_id == tenant_id, Asset.serial_number.is_not(None))
                ).all() if serial and serial.strip()
            }
            query = text(
                "SELECT a.*" + selected_identity + " FROM asset AS a" + user_join + " ORDER BY a.id"
            )
            for row in source_conn.execute(query).mappings():
                source_id = int(row["id"])
                if source_id in existing_ids:
                    already_imported += 1
                    continue
                asset_code = row["asset_code"]
                if asset_code in existing_codes:
                    raise RuntimeError(
                        f"Asset code {asset_code!r} already exists in the destination but is not mapped to legacy ID {source_id}; no import was committed."
                    )
                values = {key: row[key] for key in copy_fields if key in row}
                for key, value in values.items():
                    if isinstance(value, datetime) and value.tzinfo is None:
                        values[key] = value.replace(tzinfo=timezone.utc)
                if isinstance(values.get("currency"), str):
                    values["currency"] = values["currency"].strip().upper()
                values.update({
                    "tenant_id": tenant_id,
                    "legacy_asset_id": source_id,
                    "assigned_to_name": row.get("_assigned_to_name"),
                    "assigned_to_email": row.get("_assigned_to_email"),
                    "authorized_by_name": row.get("_authorized_by_name"),
                })
                asset = Asset(**values)
                target_session.add(asset)
                target_session.flush()
                normalized_serial = asset.serial_number.strip().upper() if asset.serial_number else ""
                if normalized_serial and normalized_serial not in existing_serials:
                    target_session.add(AssetSerialRegistry(
                        tenant_id=tenant_id,
                        asset_id=asset.id,
                        serial_number=normalized_serial,
                    ))
                    existing_serials.add(normalized_serial)
                target_session.add(AssetEvent(
                    asset_id=asset.id,
                    event_type="asset.legacy_imported",
                    summary="Legacy SourcePoint asset record copied into the isolated service.",
                    details={"legacy_asset_id": source_id, "legacy_asset_code": asset.asset_code},
                    created_at=assignment_timestamp(row.get("created_at"), datetime.now(timezone.utc)),
                ))
                if asset.assigned_to_id and asset.status == "Active":
                    target_session.add(AssignmentHistory(
                        asset_id=asset.id,
                        assignee_sourcepoint_id=asset.assigned_to_id,
                        assignee_name=asset.assigned_to_name,
                        assignee_email=asset.assigned_to_email,
                        assigned_by_sourcepoint_id=asset.authorized_by_id,
                        assigned_at=assignment_timestamp(asset.allocation_date, asset.created_at),
                    ))
                inserted += 1
                existing_ids.add(source_id)
                existing_codes.add(asset_code)

            if args.apply:
                target_session.commit()
            else:
                target_session.rollback()
    finally:
        source_engine.dispose()
        target_engine.dispose()

    print(f"Legacy asset rows found: {inserted + already_imported}")
    print(f"Already imported (skipped): {already_imported}")
    print(f"New rows {'committed' if args.apply else 'planned'}: {inserted}")
    if args.apply:
        print("SourcePoint legacy rows were left unchanged.")
    else:
        print("Dry run only: destination writes were rolled back. Review the counts, then rerun with --apply.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
