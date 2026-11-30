# SourcePoint Asset Management

An independently deployable asset inventory and lifecycle service. It owns its PostgreSQL database, migrations, API, admin console, and email notification worker. The SourcePoint Flask app acts as the authenticated entry point and issues a short-lived, role-bound SSO token for private API calls.

The old `/admin/assets` screens and `asset` table remain available during the migration. This service does not move or delete legacy rows until the importer is run with `--apply`.

## Run it independently

1. Copy `.env.example` to `.env`. Set a unique database password and a random SSO secret of at least 32 characters. Use the same SSO secret in the SourcePoint root `.env`.
2. Set the SMTP fields or `ASSET_MANAGEMENT_BREVO_API_KEY`, a verified sender address, and `ASSET_MANAGEMENT_PUBLIC_BASE_URL` if assignment, buyer terms, and receipt emails should be sent. The public URL should use the SourcePoint hostname that will serve `/asset-management-share/<token>`.
3. Start the service from this directory:

   ```sh
   docker compose up --build -d
   ```

   The API is bound to `127.0.0.1:5010`; its health endpoints are `/health` and `/ready`. Set `ENVIRONMENT=development` to expose the interactive API documentation at `/docs` for local development.

The `asset_management_db` named volume is separate from SourcePoint's Postgres volume. The API container runs as an unprivileged user. The worker dispatches email events from a PostgreSQL outbox and retries temporary delivery failures with backoff.

Create a compressed database backup with `ASSET_MANAGEMENT_ENV_FILE="$HOME/.config/sourcepoint/asset-management.env" ASSET_MANAGEMENT_BACKUP_DIR=/path/to/protected/backups ./scripts/backup.sh`. Keep the backup directory outside this repository and copy backups to a second protected location. Schedule the script from the Mac Mini's host scheduler after verifying Docker is running.

## GitHub Actions and Mac mini deployment

This repository has separate workflows for CI, image publishing, production deployment, and manual start/stop operations:

- `ci.yml` checks Python syntax, validates both Compose configurations, and builds the container on pull requests and pushes to `main`.
- `publish-image.yml` publishes multi-platform `linux/amd64` and `linux/arm64` images to GHCR for pushes to `main` and version tags (`v*`). Images receive commit-specific tags in the form `sha-<short-sha>` as well as branch or version tags; the build also attaches SBOM and provenance attestations.
- `deploy-production.yml` is manually started with an image tag. It pulls that exact image on the Mac mini, runs the database migration, updates this Compose project, and checks API readiness.
- `operations.yml` provides manual `start`, `stop`, `restart`, and `status` actions. `stop` leaves the database running.

### One-time GitHub setup

1. Protect `main` so production code changes go through pull requests and the `Validate service and container` check passes. In repository settings, create a `production` environment. Restrict deployments to `main` or release tags and add a required reviewer if that control is available on your GitHub plan.
2. On the Mac mini, install and run a GitHub Actions self-hosted runner with the custom label `sourcepoint-deploy`. Give only this repository access to it. Install Docker and the Compose plugin, and ensure the Docker daemon is available to the runner account.
3. Create `$HOME/.config/sourcepoint/asset-management.env` from `.env.example`; replace every placeholder, set the actual SourcePoint Docker network, and make the file readable and writable only by the runner account (`chmod 600`). Keep this file off Git and out of workflow logs.
4. Ensure the SourcePoint container and asset service share the configured Docker network. The API stays host-bound to loopback; the SourcePoint gateway reaches it over that private network.
5. Push this repository's `main` branch. CI runs and the image workflow publishes a GHCR package. Start `deploy-production.yml` with a generated `sha-...` tag for the first deployment.

The deployment workflow needs `packages: read` to pull the GHCR image; the publish workflow uses the repository-scoped `GITHUB_TOKEN` with `packages: write`. Keep the package linked to this repository or explicitly grant this repository read access. Do not run pull-request workflows on the Mac mini runner: use GitHub-hosted runners for code from pull requests, and reserve the Mac mini runner for trusted deployment/operations workflows.

Production deployment remains manual through `deploy-production.yml`. Before applying a migration, the workflow writes a compressed PostgreSQL backup under `$HOME/.config/sourcepoint/backups/asset-management`. To roll back the application image, dispatch the deployment workflow again using the previous `sha-...` tag. Database migrations should remain backward-compatible; restoring database data is a separate recovery operation.

## Connect it to SourcePoint

The root application now registers a small SSO proxy. It preserves the SourcePoint admin session, enforces active and approved admin access, and creates a 2 minute HMAC signed token with the `asset-management` audience. The standalone API validates issuer, audience, role, signature, and expiry on each private request.

For containers on the same Docker network:

1. Find the network used by the running SourcePoint web container (for the current compose file, inspect `sourcepoint_app` with `docker inspect sourcepoint_app --format '{{json .NetworkSettings.Networks}}'`).
2. Put the matching network name in `SOURCEPOINT_DOCKER_NETWORK` in this service's `.env`.
3. Put these values in the SourcePoint root `.env`, using the same secret as this service:

   ```dotenv
   ASSET_MANAGEMENT_API_URL=http://asset-api:8000
   ASSET_MANAGEMENT_SSO_SECRET=<same random secret as asset service>
   ```

4. Start this service with the integration overlay:

   ```sh
   docker compose -f compose.yaml -f compose.sourcepoint.yaml up --build -d
   ```

5. Open `https://<your-sourcepoint-host>/asset-management` as an approved SourcePoint administrator.

The standalone compose file keeps the service API bound to host loopback. The integration overlay gives the SourcePoint container a private Docker network path and does not require publishing the API on a public interface. Public, capability-token asset documents use `/asset-management-share/<token>` and the public API proxy only exposes those token-scoped document and acceptance endpoints.

## Legacy data migration

The importer reads the existing SourcePoint `asset` table through a separate database connection and writes to the asset service database. It never deletes, updates, or inserts anything into the source database. It preserves:

- Every legacy `asset.id` as `legacy_asset_id`, alongside the original asset code.
- Purchase, warranty, condition, hardware specification, assignment, sale, terms acceptance, cancellation, share token, notes, and timestamp fields.
- SourcePoint user IDs for assignee and authorizer, plus their current display names and email addresses when the legacy `user` table is readable. The service deliberately does not create a database foreign key into SourcePoint.
- Current assignment state as one assignment-history row. Previous assignment events cannot be reconstructed because the legacy schema did not keep assignment history.

Set the legacy database URL to a read-only account that can select from `asset` and `user`. Run the importer from the integrated API container so both databases are reachable:

```sh
docker compose -f compose.yaml -f compose.sourcepoint.yaml exec \
  -e LEGACY_SOURCE_DATABASE_URL='postgresql+psycopg://reader:URL_ENCODED_PASSWORD@db:5432/sourcepoint_dev_db' \
  asset-api python scripts/import_legacy_assets.py
```

This is a dry run. Review the row counts, back up both databases, then rerun with `--apply`:

```sh
docker compose -f compose.yaml -f compose.sourcepoint.yaml exec \
  -e LEGACY_SOURCE_DATABASE_URL='postgresql+psycopg://reader:URL_ENCODED_PASSWORD@db:5432/sourcepoint_dev_db' \
  asset-api python scripts/import_legacy_assets.py --apply
```

The importer is idempotent by `legacy_asset_id`. Existing imported IDs are skipped. A destination asset-code conflict with a different legacy ID stops the transaction rather than overwriting either record. Imported share tokens remain in the new database; existing public emails still resolve through the legacy SourcePoint route until their URLs are explicitly migrated.

## API surface

Private endpoints require the SourcePoint SSO bearer token. The SourcePoint gateway supplies it; API clients should not store it longer than its 2 minute lifetime.

| Area | Endpoint | Purpose |
|---|---|---|
| Overview | `GET /api/v1/dashboard` | Inventory counts, assignment count, warranty window and active book value |
| Inventory | `GET /api/v1/assets` | Search, filter, paginate, and optionally include archived rows |
| Inventory | `POST /api/v1/assets`, `GET /api/v1/assets/{public_id}`, `PATCH /api/v1/assets/{public_id}` | Create, read and update asset details |
| Legacy mapping | `GET /api/v1/assets/by-legacy-id/{legacy_id}` | Resolve an imported record from its old integer ID |
| Lifecycle | `POST /api/v1/assets/{public_id}/assign`, `/return`, `/sell`, `/cancel`, `/status` | Change custody and lifecycle with audit entries |
| Notifications | `POST /api/v1/assets/{public_id}/resend-notification` | Queue an assignment email, unaccepted sale terms, or accepted-sale receipt again |
| Maintenance | `GET/POST /api/v1/assets/{public_id}/maintenance`, `PATCH .../{work_order_id}` | Track repair tickets, priority, vendor, cost, warranty claim and resolution |
| Audit | `GET /api/v1/assets/{public_id}/history`, `/assignments` | Review lifecycle events and assignment history |
| Archive | `DELETE /api/v1/assets/{public_id}` | Soft delete; the row and history remain in the database |
| Public document | `GET /api/v1/public/assets/{share_token}`, `POST .../{share_token}/accept` | View a token-scoped handover/sale document and record sale terms acceptance |
| Procurement vendors | `GET/POST /api/v1/vendors`, `PATCH /api/v1/vendors/{id}` | Create, list, update, and deactivate tenant-scoped vendors |
| Purchase requests | `GET/POST /api/v1/purchase-requests`, `GET /api/v1/purchase-requests/{id}` | Create equipment requests with a business case, item lines, currency, and ordered approvers |
| Request workflow | `POST /api/v1/purchase-requests/{id}/submit`, `/decision`, `/cancel` | Submit, approve/reject sequentially, or cancel with audit history; requesters cannot approve themselves |
| Purchase orders | `GET /api/v1/purchase-orders`, `GET /api/v1/purchase-orders/{id}`, `POST /api/v1/purchase-requests/{id}/issue-order` | Issue one vendor order only after final approval, with vendor details snapshotted onto the order |
| Receiving | `POST /api/v1/purchase-orders/{id}/receive` | Receive full or partial quantities; send an `Idempotency-Key`; each received unit becomes an In Storage asset linked to its order and receipt |

The procurement console searches active SourcePoint administrator accounts for approval-chain selection. The service still uses its admin-only SSO policy and does not revalidate a synchronized user directory. Receiving serial numbers are normalized and protected against duplicates, including concurrent receipt and manual registration; migration `0002_enterprise_procurement` reserves existing serials without changing legacy asset rows. Historic procurement documents and invoices from the monolith are not imported by this migration. See [ENTERPRISE_ROADMAP.md](ENTERPRISE_ROADMAP.md) for the remaining enterprise scope.

Assets have service-owned integer IDs plus stable UUID public IDs. `If-Match: <version>` protects update requests against stale edits. Database optimistic locking also returns `409` on concurrent changes. Lifecycle and maintenance changes are audited. Maintenance records remember whether the asset was active or in storage before repair, so closing the last open work order restores its prior lifecycle state. Assignment, sale terms, cancellation, and delivery receipt messages are committed to the transactional outbox with the asset update.

## Service boundary and cutover

This repository owns the asset-service API, database schema and migrations, admin console, notification worker, deployment stack, and CI/CD workflows. The SourcePoint Flask application remains the identity gateway and reverse proxy; its SSO bridge and route configuration live in the separate SourcePoint repository. The service has no direct database foreign key to SourcePoint users.

The legacy Flask asset routes are intentionally not disabled. A safe data cutover still requires a backup, successful importer apply, inventory count/code/share-token reconciliation, SMTP setup, and a deployment window to direct users to `/asset-management`. Until that process is complete, the old records and links remain in the legacy application.
