# Asset Management enterprise roadmap

This roadmap describes the current asset service and a staged path to an enterprise asset management suite. The current development tranche adds procurement foundations. It does not claim that the suite is complete; check the production deployment workflow for the live release state.

## Current service capabilities

- Tenant-scoped asset register with stable public IDs, optimistic concurrency, legacy ID mapping, soft delete, filtering, pagination, and lifecycle controls.
- Assignment and return history, handover and sale documents, sale acceptance, email outbox with retry, and per-asset audit history.
- Maintenance work orders with priority, warranty claims, service cost, resolution, and status restoration.
- Legacy asset importer that copies supported fields into a separate PostgreSQL database without modifying source rows.
- Separate API, database, migration job, notification worker, admin console, backup script, Docker Compose deployment, and SourcePoint SSO entry point.
- Procurement foundation added in this tranche: vendor records; purchase requests and item lines; sequential approval steps; request and order audit events; purchase order issuance; partial receipts; idempotent receipt submissions; received assets linked to purchase orders; and case-insensitive serial-number registration for new records.

## Procurement workflow delivered in this tranche

1. An administrator creates a draft request with a business reason, department/cost center, estimated item lines, currency, and ordered SourcePoint approver IDs.
2. The requester submits the request. The first approval becomes pending; later steps wait. A requester cannot approve their own request.
3. The assigned approver signs in and records an approval or a rejection with a reason. Approvals proceed one at a time. A rejected request skips later approvals.
4. An administrator issues one purchase order to an active vendor after the final approval. Vendor currency must match the request currency until FX handling exists.
5. Receiving records quantities, optional serial numbers, dates, warranty expiry, and location. Partial receipts are supported. Each received unit is created in the asset register as `In Storage`; receipt records link to the order and generated assets.
6. Receipt clients send an `Idempotency-Key`. Replaying the same key and body does not receive inventory twice; reusing a key with a different body returns a conflict.

Procurement changes use an additive database migration. The existing asset table remains the inventory source of record in the service. Legacy assets are not deleted or rewritten; the migration backfills the serial registry by canonical serial value while retaining the original serial value on the asset row.

## Enterprise gaps to close

### 1. Identity and authorization

- Replace the admin-only service policy with explicit roles and permissions such as requester, approver, procurement operator, receiver, asset custodian, auditor, and service administrator.
- Integrate an authorized SourcePoint user lookup so people select approvers by name/email and the service verifies that assigned users are active.
- Extend the signed SSO claims and SourcePoint gateway only after defining tenant, department, and location boundaries. The current console searches SourcePoint accounts and snapshots selected IDs and display names; the service does not maintain or synchronously revalidate a directory. Approvers must currently have administrator access.
- Add authorization tests for tenant separation, role boundaries, self-approval, and separation of duties.

### 2. Procurement controls

- Add configurable approval policies by amount, currency, cost center, asset category, and department. The current workflow takes a fixed ordered approver list and has no budget enforcement.
- Add quote collection and comparison, vendor onboarding/compliance evidence, contract and tax-document expiry, vendor risk review, purchase-order amendments, and controlled cancellation.
- Generate versioned purchase-order documents and delivery notices. The current workflow stores vendor contacts but does not email vendors or create signed PO PDFs.
- Add receiving discrepancy, return-to-vendor, and multi-location receiving workflows. Current receipts accept quantities and optional serials without a receiving inspection checklist.
- Add invoice capture and three-way matching among approved request, purchase order, receipt, and supplier invoice. Invoice and payment accounting remain outside this service today.
- Add FX rates and accounting policy before permitting purchase orders whose vendor and request currencies differ.

### 3. Asset lifecycle and financial controls

- Add configurable asset classes, required metadata, tag/barcode/QR label generation, bulk import/export, stock transfers, inventory counts, and audit reconciliation.
- Add a governed depreciation schedule, book-value ledger, impairment, capitalization thresholds, and disposal approval. Existing asset fields can store a method and useful life but there is no depreciation engine or accounting export.
- Extend maintenance with service-provider records, parts, labor, SLAs, preventive schedules, downtime, attachments, and cost history.
- Add warranty claims, insurance, licenses, certificates, and compliance evidence with renewal alerts and evidence retention rules.
- Add secure attachment storage with retention, malware scanning, access controls, and an audit trail. Procurement and assets currently store structured data only.

### 4. Tenant configuration and integrations

- Replace the single configured `TENANT_ID` with managed organizations and tenant-aware membership, policy, and configuration records.
- Synchronize organization, department, cost center, location, people, and lifecycle events with SourcePoint through versioned APIs or an outbox/event contract.
- Add integration contracts and reconciliation reports before retiring any legacy SourcePoint screens or data paths.
- Build separate configuration and secret management per deployment environment, and document module-level release and rollback procedures.

### 5. Operational readiness

- Add automated unit, API, migration, authorization, and end-to-end workflow tests. This development tranche has only received syntax and static configuration checks so far.
- Add structured business metrics, alerting for migration failures and outbox backlog, audit export, retention policies, and incident runbooks.
- Exercise backup restoration and disaster recovery, set recovery point/time objectives, and store encrypted backups off the Mac mini.
- Add load and concurrency checks for approvals, duplicate serial receipt, idempotent retries, and large inventory queries.
- Establish migration review, staged deployment, health verification, and rollback gates before publishing this tranche.

## Recommended delivery sequence

1. Review and deploy the procurement vertical slice behind a database backup and migration review; verify the existing asset count and sample legacy records after rollout.
2. Implement user-directory integration and granular authorization, then move approvers and receivers beyond administrator-only accounts.
3. Add policy-driven approval thresholds, budget controls, receiving inspection/discrepancy flows, and PO documents.
4. Add invoice matching, vendor compliance, attachments, and accounting exports.
5. Add asset audits, maintenance depth, depreciation, compliance, and multi-tenant configuration.
6. Complete automated security, migration, recovery, and load verification before describing the product as enterprise-ready.

## Release boundary for the current code

- The procurement migration is `0002_enterprise_procurement` and runs with the service's normal Alembic upgrade job.
- Existing data preservation is additive, but a production rollout still requires a database backup and reconciliation after migration.
- Production rollout is controlled by the dedicated repository's manual deploy workflow, which backs up the Asset Management PostgreSQL database before migration.
- Procurement is not yet an independent deployable service of its own. It is a bounded capability inside the independently deployable Asset Management service.
