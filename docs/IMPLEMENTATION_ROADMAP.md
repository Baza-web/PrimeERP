# PRIME OS — Implementation Roadmap

Mirrors Section 15 of the master specification. Timelines are intentionally not stated — the spec itself requires they be set "after discovery, staffing assessment and dependency mapping," none of which exist yet.

## Phase 0 — Discovery & Architecture — **in progress (this delivery)**
- [x] Repository audit (`PROJECT_AUDIT.md`) — repository confirmed empty, greenfield build.
- [x] Proposed architecture (`ARCHITECTURE.md`).
- [x] Initial database/schema plan (`DATABASE_ARCHITECTURE.md`).
- [ ] Organizational structure validation — **blocked on business input**, see `BRD.md`.
- [ ] Role/permission list confirmation — **blocked on business input**, see `BRD.md`.
- [ ] Sign-off on recommended stack and monorepo layout.

## Phase 1 — Core Platform
- Monorepo scaffold (`apps/web`, `apps/api`, shared packages), CI skeleton, local Docker Compose (Postgres + Redis).
- Authentication (login, MFA, sessions, password policy), `organization` hierarchy, `rbac` framework, `audit` log, `workflow` engine skeleton, `notifications` skeleton, `documents` foundation (object storage integration).
- Depends on: confirmed role list (can start with a provisional role set and extend non-destructively).

## Phase 2 — Land & Project Management
- Land bank, land acquisition workflow, project registration, project budgets/approvals.

## Phase 3 — Property & Sales
- Property inventory with atomic reservation/availability guarantees.
- CRM (customer master).
- Full sales pipeline: leads → site visits → quotations → reservations → agreements → brokers/commissions → targets.
- Customer collections.
- This is the module given the most detail in the master spec (Section 10) and should receive the most design scrutiny once started — not shortcuts.

## Phase 4 — Construction & Procurement
- Construction management, engineering/QS, procurement, supplier management, inventory/warehouse, contractor management.

## Phase 5 — Finance & HR
- Multi-company accounting (GL/AP/AR/banking/fixed assets), project accounting, budget control, payroll, attendance, HR workflows.
- Requires confirmed chart of accounts and statutory rates (see `BRD.md`) before go-live, though schema and engine can be built against provisional configuration.

## Phase 6 — Customer & Group Operations
- Customer service, property handover, facility management, legal & compliance, risk & internal audit.

## Phase 7 — Intelligence & Automation
- Executive BI, AI Command Centre, forecasting, advanced reports, automation engine.

## Phase 8 — Enterprise Testing & Rollout
- Data migration (if a legacy system exists — see `BRD.md`), UAT, security assessment, performance testing, training, controlled rollout, production monitoring.

## Working method for every phase (non-negotiable, per Section 18)
Each feature is built as a complete vertical slice: database → backend service/API → validation → permissions → workflow → UI → notifications → audit trail → reports → automated tests, before being called done. A module is not "complete" because its screens render.
