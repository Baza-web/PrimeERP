# PRIME OS — Recommended Architecture (Proposed)

**Status:** Proposed. Confirms the master spec's "preferred stack" (Section 4) as the default for a greenfield build, since no existing architecture constrains the choice. Pending explicit sign-off before Phase 2 scaffolding begins.

## 1. High-level approach

A **modular monolith**, not microservices, as the spec directs ("do not introduce unnecessary microservices at the beginning"). One deployable backend, one deployable frontend, one PostgreSQL database with clearly separated logical schemas per business domain. Module boundaries are enforced by code structure and documented API/service contracts, not by network separation — this keeps transactional integrity (e.g. an atomic property reservation check) simple while still letting modules be extracted into services later if a genuine scaling need appears.

## 2. Technology stack

- **Frontend:** Next.js (App Router) + React + TypeScript + Tailwind CSS, TanStack Query for server state, React Hook Form + Zod for forms/validation.
- **Backend:** NestJS + TypeScript, REST API, OpenAPI (Swagger) documentation generated from decorators, BullMQ (Redis-backed) for background jobs.
- **Database:** PostgreSQL. UUID primary keys, FK constraints, indexes on all foreign keys and common filter columns, `created_at`/`updated_at`/`created_by`/`updated_by` on every table, row-level security for company/project scoping where appropriate.
- **Infra:** Docker + docker-compose for local/dev; Nginx (or equivalent) reverse proxy; S3-compatible private object storage for documents; Redis for caching, queues and sessions; automated encrypted backups; centralized logging/monitoring; CI/CD.

**Open decision:** target hosting (cloud provider vs. private/on-prem datacenter) is not yet specified — see `BRD.md`. Infrastructure config is deferred until that is confirmed; it does not block application-layer development.

## 3. Repository layout (proposed monorepo)

```
PrimeERP/
  apps/
    web/              # Next.js frontend
    api/               # NestJS backend
  packages/
    shared-types/      # DTOs / Zod schemas shared between web and api
    ui/                 # Shared design-system components
  infra/
    docker/
    nginx/
  docs/                 # This documentation set
```

pnpm workspaces recommended for the monorepo (fast installs, strict dependency boundaries between packages).

## 4. Backend module structure

Each NestJS module owns one business domain (mirrors the logical DB schemas in `DATABASE_ARCHITECTURE.md`):

```
apps/api/src/
  core/            # bootstrapping, config, exceptions
  identity/        # auth, users, sessions, MFA
  organization/    # group/company/department/project hierarchy
  rbac/            # roles, permissions, scoping
  workflow/        # configurable approval engine
  notifications/
  documents/
  audit/
  land/
  projects/
  construction/
  engineering/      # QS / BOQ
  procurement/
  inventory/
  crm/
  property/
  sales/            # the full sales pipeline (Section 10)
  collections/
  finance/
  hr/
  legal/
  customer-service/
  facility/
  marketing/
  risk/
  ai/
  analytics/
  integrations/
```

Cross-module access goes through each module's exported service interface, never direct repository/table access into another module's schema. This is what "do not create disconnected modules" and "avoid direct database coupling between unrelated modules" (Sections 1, 4) mean in practice.

## 5. Module dependency map (text form)

```
identity, rbac, organization  ← depended on by everything (who you are, what company/project you're in, what you may do)
workflow, notifications, audit, documents  ← shared services, used by every business module
land → projects → (construction, engineering, property)
property → sales → (crm, collections, finance)
sales → marketing (lead attribution), legal (agreements), documents (KYC/agreements)
construction → engineering → procurement → inventory → finance (cost postings)
hr → finance (payroll postings)
customer-service, facility ← triggered after sales/property handover
risk, analytics, ai  ← read across all modules, permission-aware, write nothing back except their own records
```

## 6. Multi-company & permission model (framework)

- Every tenant-scoped table carries `company_id` (and `project_id` where relevant). No cross-company read without an explicit "consolidated view" permission.
- RBAC: permission = (action: view/create/edit/delete/approve/reject/export/...) × (scope: group/company/department/project/region/record-ownership). The concrete role list and permission matrix (Section 6.2 of the spec) require the organization's actual role list — tracked as an open item in `BRD.md`; the framework (tables, guards, decorators) is built now, the matrix content is filled once confirmed.
- Separation of duties is enforced at the workflow-engine level (an approver role is never automatically also an initiator for restricted financial transactions), configurable per approval chain.

## 7. Sales pipeline integration (Section 10) — design note

The sales module is the largest in the spec and the one explicitly most detailed. It is designed to depend on, not duplicate, master data:

- **Customer** records live once, in `crm`; `sales` references them, never copies them.
- **Property** availability lives once, in `property`, with a single atomic status/transaction path (DB-level locking/transactions) so a unit can never be reserved or sold twice — this is a hard database constraint, not an application-level check only.
- **Agreements, quotations, reservations** are `sales`-owned records that reference `crm.customer_id` and `property.unit_id`.
- **Collections/Finance** read `sales_orders`/`sales_agreements` to generate the customer ledger; `sales` never posts directly to the general ledger — it emits events the `finance` module's AR service consumes.
- **Commission** calculation reads `sales` + `finance` payment-confirmation state before marking a commission "earned" — never on deal closure alone, per the spec's explicit rule that commercial close ≠ all obligations met.

## 8. API design

REST, versioned under `/api/v1`, documented with OpenAPI/Swagger generated from NestJS decorators. Each module exposes its own controller set; DTOs validated with class-validator/Zod at the boundary. Mutations that are workflow-governed (approvals, discounts, reservations) go through the `workflow` module rather than mutating target records directly.

## 9. What Phase 0 explicitly does **not** include

Per Section 19 ("do not start rebuilding the entire application before presenting the audit and implementation plan"): no code scaffolding, no database migrations, and no deployment configuration are created in this pass. This document and its companions (`DATABASE_ARCHITECTURE.md`, `IMPLEMENTATION_ROADMAP.md`, `BRD.md`) are the Phase 0 deliverable.
