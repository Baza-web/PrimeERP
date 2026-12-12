# PRIME OS — Database Architecture (Initial Plan)

**Status:** Logical design only. No migrations exist yet (the database does not exist). A full entity-relationship diagram is produced in Phase 2 once the organizational/role model (see `BRD.md`) is confirmed — this document fixes conventions and schema boundaries so later phases are additive, not a redesign.

## 1. Engine and conventions

- PostgreSQL, one physical database, logically separated by **schema** (namespace) per business domain — not per company. Multi-tenancy (company/project isolation) is a row-level concern (`company_id` column + RLS policies), not a schema-per-tenant concern, so cross-company consolidated reporting (an explicit requirement) stays a simple authorized query rather than a cross-database join.
- Every table: `id UUID PRIMARY KEY DEFAULT gen_random_uuid()`, `created_at`, `updated_at`, `created_by`, `updated_by` (FK to `identity.users`).
- Tenant-scoped tables additionally carry `company_id` (FK to `organization.companies`), and `project_id` where the record is project-specific.
- Soft deletion (`deleted_at`) only where the business genuinely needs "undo"/recycle-bin behavior (e.g. draft documents) — not as a default. Financial and sales transaction history is **never deleted**, only reversed/adjusted with a linked record and audit entry, per Section 12 of the spec.
- Foreign keys are enforced at the database level, not just in application code. Indexes on every FK and on common filter columns (`company_id`, `project_id`, `status`, date columns used in reports).

## 2. Logical schemas (Section 7 of the master spec)

| Schema | Purpose |
|---|---|
| `core` | Shared enums, sequence/numbering config, system settings |
| `identity` | Users, credentials, sessions, MFA, login history |
| `organization` | Group → company → department/division/branch/project-entity hierarchy |
| `rbac` | Roles, permissions, scope assignments |
| `workflow` | Approval chain definitions, approval instances/history |
| `notifications` | Notification rules, delivery log |
| `audit` | Append-only change log (entity, record id, before/after, user, reason) |
| `documents` | Document metadata, versions, permissions, folder structure (files themselves in object storage) |
| `land` | Landowners, opportunities, due diligence, valuations, acquisition agreements, land bank register |
| `projects` | Project registration, budgets, timelines, milestones, approvals |
| `construction` | WBS, progress reports, contractors, site records, inspections, incidents |
| `engineering` | BOQ, quantity take-offs, variations, IPCs, drawing registers |
| `procurement` | Requisitions, RFQs, suppliers, purchase orders, GRNs, supplier invoices |
| `inventory` | Warehouses, stock items, stock movements, physical counts |
| `crm` | Customers (the single master customer record), interactions, KYC references |
| `property` | Projects' buildings/floors/units, pricing, availability status (atomic) |
| `sales` | Leads, opportunities, site visits, quotations, reservations, agreements, brokers, commissions, targets (full entity list in Section 7) |
| `collections` | Payment schedules, instalments, receipts, ageing |
| `finance` | Chart of accounts, GL, AP, AR, banking, fixed assets, budgets, project accounting |
| `hr` | Employees, contracts, attendance, leave, payroll, EPF/ETF config |
| `legal` | Agreements (all types), litigation, approvals/licences, compliance calendar |
| `customer-service` (schema name `csvc`) | Tickets, snag lists, handover checklists, warranty |
| `facility` | Asset register, maintenance schedules, service contracts |
| `marketing` | Campaigns, budgets, lead attribution, ROI |
| `risk` | Risk register, internal audit plans/findings |
| `analytics` | Materialized/derived reporting tables, dashboard definitions |
| `ai` | AI query logs, context/permission snapshots used per answer (for traceability) |
| `integrations` | External system credentials (encrypted), sync logs, webhook records |

## 3. Master-data duplication rule

Per Section 7 ("do not duplicate master customer or property records unnecessarily"):
- `crm.customers` is the single customer master. `sales`, `collections`, `legal` reference `crm.customer_id` by foreign key — they do not store a second copy of name/contact/KYC data.
- `property.units` is the single property master, including its availability status. `sales.reservations` and `sales.agreements` reference `property.unit_id`; they never maintain their own "is this unit available" flag.

## 4. Build order within the schema set

Follows the implementation roadmap (`IMPLEMENTATION_ROADMAP.md`):
1. `core`, `identity`, `organization`, `rbac`, `audit`, `workflow`, `notifications`, `documents` (Phase 2 — nothing else can be built without these).
2. `land`, `projects` (Phase 3).
3. `property`, `crm`, `sales`, `collections` (Phase 4).
4. `construction`, `engineering`, `procurement`, `inventory` (Phase 5).
5. `finance`, `hr` (Phase 6).
6. `customer-service`, `facility`, `legal`, `risk` (Phase 7).
7. `analytics`, `ai` (Phase 8).

## 5. Explicitly deferred to business confirmation (see `BRD.md`)

- Final role/permission list for `rbac` seed data.
- Chart of accounts structure and statutory tax/contribution codes for `finance`.
- Discount-approval thresholds and commission rule parameters for `sales` (the *tables* are designed now; the *values* are configuration, confirmed before go-live, never hard-coded).
