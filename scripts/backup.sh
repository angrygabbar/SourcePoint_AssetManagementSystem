#!/usr/bin/env sh
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SERVICE_DIR=$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)
ENV_FILE=${ASSET_MANAGEMENT_ENV_FILE:-"$SERVICE_DIR/.env"}
BACKUP_DIR=${ASSET_MANAGEMENT_BACKUP_DIR:-"$SERVICE_DIR/backups"}
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
DESTINATION="$BACKUP_DIR/asset_management_$STAMP.dump"

if [ ! -r "$ENV_FILE" ]; then
    echo "Missing readable service environment file: $ENV_FILE" >&2
    exit 2
fi

umask 077
mkdir -p "$BACKUP_DIR"
cd "$SERVICE_DIR"
docker compose --project-name sourcepoint-asset-management --env-file "$ENV_FILE" -f "$SERVICE_DIR/compose.yaml" exec -T asset-db pg_dump -U asset_service -d asset_management -Fc > "$DESTINATION"
echo "Created asset-management backup: $DESTINATION"
