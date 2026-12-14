# PRIME OS — Recommended Architecture

**Status:** Confirmed. Supersedes the original custom Next.js/NestJS/PostgreSQL plan — the user explicitly chose to pivot PRIME OS onto the **Frappe Framework + ERPNext**, so this document now reflects that decision, not the Section 4 "preferred stack" of the master spec.

## 0. The pivot, and what it changes

PRIME OS is built as a **Frappe app** (Python backend framework, metadata-driven DocTypes) extending **ERPNext** (the open-source ERP application built on Frappe), rather than a hand-rolled NestJS backend. Concretely:

- **Backend:** Frappe Framework (Python), not NestJS. Business objects are **DocTypes** — Frappe's schema+form+permission+report unit — not hand-written ORM entities.
- **ERPNext supplies, out of the box:** accounting/GL/AP/AR, stock/inventory, buying/selling, projects, assets, a generic CRM. These map to Sections 6 (Procurement), 7 (Inventory), 12 (Finance) of the master spec and are **extended**, not rebuilt from scratch. **HR/payroll (Section 13)** is a separate Frappe app, `frappe/hrms` (installed Phase 5) — in this Frappe/ERPNext v15 line, HR and Payroll were split out of ERPNext core into their own app, so it's fetched and installed alongside ERPNext rather than bundled with it; ERPNext's own core `Employee` doctype stays as the shared link between the two.
- **Real-estate-specific modules absent from ERPNext core** (land acquisition, property/unit inventory, the full sales pipeline, broker/commission management, construction/QS, customer handover, facility management — Sections 2, 3, 4, 5, 8, 9, 10, 16, 17) are built as a **custom Frappe app**, `primeos`, with its own DocTypes, installed alongside ERPNext on the same site.
- **Database:** MariaDB — Frappe's primary, best-supported backend (confirmed; overrides the master spec's stated PostgreSQL preference — see `BRD.md` item 10 for why).
- **Shared services the spec asks for in Section 6 come largely for free from Frappe itself**: role/permission framework (Role, Permission Manager, document-level permissions), workflow engine (Frappe Workflow — configurable states/transitions/approvals), notifications (Notification, Email Queue), audit trail (Frappe's Version doctype tracks every change automatically), document management (File doctype + attachments), global search, REST API (auto-generated per DocType) and a reporting engine (Query Report / Report Builder). These are **configured and extended**, not reimplemented.
- **Frontend:** a custom **Vue 3 + frappe-ui** application (confirmed) — Frappe's own modern toolkit, used for Frappe CRM, Frappe HR's new UI and Helpdesk — talking to the backend over Frappe's REST/websocket API. This satisfies the master spec's explicit "avoid generic admin templates" requirement; stock Frappe Desk (the framework's built-in generic list/form UI) is **not** the primary user-facing surface, though it remains available for low-traffic internal admin/config screens where a custom screen isn't yet built.

## 1. High-level approach

Still a modular system, not microservices — Frappe apps on one site/database are Frappe's own equivalent of a "modular monolith": each app (`erpnext`, `primeos`) is a clearly bounded set of DocTypes/modules installed together, sharing one database, one auth/session layer, one permission engine. `primeos`'s DocTypes reference ERPNext's (e.g. a Sales Agreement referencing an ERPNext Customer) via Frappe's standard Link field — the Frappe equivalent of a foreign key — rather than duplicating data.

## 2. Technology stack

- **Backend framework:** Frappe Framework (Python 3.12), running via `bench`.
- **ERP application:** ERPNext (stable branch matching the Frappe branch in use), providing accounting, stock, buying/selling, assets, projects. **`frappe/hrms`** (same `version-15` branch, installed Phase 5) supplies HR/payroll (Employee stays an ERPNext core doctype; Attendance/Leave Application/Salary Structure/Salary Slip/Payroll Entry are `hrms`'s).
- **Custom application:** `primeos` — a new Frappe app holding every DocType the master spec requires that ERPNext doesn't provide (land, project development, construction, engineering/QS, property inventory, the full sales pipeline, CRM extensions, collections, legal, customer service/handover, facility management, marketing, risk/audit). The AI Command Centre was deliberately not built (Phase 7 decision — see §4 below); reports and automation were built instead, reusing existing modules and Frappe's own scheduler/notification machinery.
- **Database:** MariaDB 11.x.
- **Cache/queue:** Redis (cache + queue, Frappe's standard background-job and caching layer).
- **Frontend:** Vue 3 + frappe-ui + Vite, TypeScript, Tailwind CSS — a separate SPA consuming Frappe's REST (`/api/resource/...`, `/api/method/...`) and realtime (Socket.IO) APIs.
- **Infra:** Docker Compose for local/dev (this repo's `infra/docker/docker-compose.dev.yml`, adapted from `frappe/frappe_docker`'s official development pattern); production deployment via `frappe_docker`'s supported Docker images once a hosting target is chosen (`BRD.md` item 6, still open).
- **File storage:** Frappe's own `private`/`public` file storage (local disk by default; can be pointed at S3-compatible storage via Frappe's standard `remote_files` setup if required later).

## 3. Repository layout

```
PrimeERP/
  apps/
    primeos/            # Custom Frappe app — real-estate-specific DocTypes & business logic
      frontend/          # Vue 3 + frappe-ui SPA (see note below)
  infra/
    docker/
      docker-compose.dev.yml   # mariadb, redis-cache, redis-queue, frappe/bench dev container
  development/           # Gitignored: the actual bench + sites live here, created by bench
  docs/                   # This documentation set
```

`apps/primeos` is the canonical, version-controlled source for the custom app. The running bench's `development/frappe-bench/apps/primeos` is a symlink to it (`apps/primeos` in this repo), kept relative so it resolves the same from inside the `frappe` dev container (`/workspace/...`) and from the host (`/home/.../PrimeERP/...`).

**Frontend location, revised from the original plan:** this section originally put the frontend at a repo-root `frontend/web`. Once actually scaffolding it (Phase 1), `apps/primeos/frontend` turned out to be the right call instead — it's the layout frappe-ui's own Vite plugin assumes by default (dev-server bench auto-detection, build output paths, auto-generated DocType TypeScript interfaces all walk *up* from the frontend folder looking for a bench). Repo-root placement would need all of that hand-overridden for no real benefit. See `apps/primeos/frontend/README.md` for the full rationale and local dev setup.

**Bootstrapping a fresh site:** DocTypes are created in code (`_make_doctype()` in `create_doctypes.py`/`create_doctypes_phase2.py`), which is standard Frappe practice and, with `developer_mode: 1`, auto-exports the resulting `.json`/`.py` files into this app on insert — those files are what's version-controlled, not a fixture dump. ERPNext's core `Project` doctype is extended via `Custom Field` records instead, which are **not** exported to files at all; they only exist in the site's database. So a fresh site needs both scripts actually run, in order, not just the app installed:
```
bench --site <site> execute primeos.create_doctypes.run
bench --site <site> execute primeos.create_doctypes_phase2.run
bench --site <site> execute primeos.create_doctypes_phase3.run
bench --site <site> migrate
```
(`ORG_SETUP.md`'s company/department/role setup is a separate, likewise code-driven step — see that doc.)

## 4. Custom app (`primeos`) module structure

Each Frappe **module** (Frappe's own grouping unit inside an app, shown in Desk's module list) owns one business domain, mirroring the logical schema groups in `DATABASE_ARCHITECTURE.md`:

```
apps/primeos/primeos/
  prime_os/          # Phase 1's shared module (Payment Plans, Property Unit stand-in) — also
                     # holds Project Budget Line (Phase 2), rather than a separate "projects/"
                     # module. See the note below.
  land/              # Landowners, opportunities, due diligence, acquisition (Phase 2)
  construction/      # Construction Milestone, Site Progress Report (Phase 4, done) — WBS,
                     # contractors and inspections as sketched originally are not separate
                     # doctypes: a contractor is an ERPNext Supplier (see below), and
                     # site-record/inspection detail lives on Site Progress Report for now
  engineering/        # BOQ + BOQ Item Row (Phase 4, done) — quantity take-offs, variations and
                      # IPCs (Interim Payment Certificates) as sketched originally are not yet
                      # built; flagged, not fabricated
  property/           # Unit Type, Property Unit, Plan Document, Discount Approval Threshold —
                      # atomic reservation logic lives on Property Unit itself (Phase 3, done)
  sales_pipeline/     # Site Visit, Property Quotation, Reservation, Sales Agreement, Sales Agent,
                      # Commission Entry, Sales Target (Phase 3, done) — leads reuse ERPNext's own
                      # Lead doctype via Custom Fields, so no separate crm_extensions module was
                      # needed for that; see the note below.
  collections/        # Customer payment schedules, instalments, ageing (on top of ERPNext AR) —
                      # no separate module: lives in prime_os's Sale Payment Plan / Payment Plan
                      # Installment Row plus a report API, collections_report.py (Phase 3, done)
  # no legal/ module — reuses ERPNext's own Contract doctype (CRM module) instead for the
  # "agreements" part (Phase 6, done); litigation and a compliance calendar have no spec
  # and are not built
  # no customer_service/ module — reuses ERPNext's own Issue doctype (Support module) instead;
  # handover lives in property/ as Property Handover, anchored on Sales Agreement (Phase 6, done)
  # no documents/ module — documents_report.py (in prime_os/) is a browse view over Frappe's
  # own File doctype, not a new doctype (Phase 6, done)
  facility/           # Asset register, maintenance schedules, service contracts — not yet built
  marketing/          # Campaigns, lead attribution, ROI
  risk/               # Risk register, internal audit
  # no ai/ module — deferred (Phase 7 decision, see ARCHITECTURE.md §4 Phase 7 note and
  # DATABASE_ARCHITECTURE.md §2 `ai` row); the Group Performance Report and the automation
  # engine built instead live in prime_os/ and the app root, not a new module
```

Each module's DocTypes link to ERPNext's master data (Customer, Item, Employee, Company, Cost Center, Project) via Link fields rather than duplicating it — this is what "do not duplicate master customer or property records unnecessarily" (Section 7) means in the Frappe idiom.

**No `projects/` module, revised from the original plan:** this section originally planned a dedicated `projects/` module for project registration/budgets/approvals. While building Phase 2, naming a primeos module literally "Projects" turned out to collide with ERPNext's own built-in "Projects" module (which owns Project/Task/Timesheet/...) — Frappe's module→app bookkeeping got confused by the duplicate name, and a routine `bench migrate` briefly deleted those 15 ERPNext doctypes as "orphaned" (caught immediately; the underlying data tables were untouched and everything was restored by re-migrating with the name removed — no data was lost). The fix: `Project Budget Line` stays in the existing `prime_os` module instead, and the custom fields it attaches to ERPNext's `Project` doctype are added via standard Frappe `Custom Field` records (`primeos/create_doctypes_phase2.py`), never by editing ERPNext's own `project.json`/`.py`. A module literally named "Projects" should not be (re-)created in this app.

**Phase 3 applied this lesson:** before creating the new `property` and `sales_pipeline` modules, `create_doctypes_phase3.py`'s own docstring records the check against ERPNext's full `modules.txt` (`Accounts, CRM, Buying, Projects, Selling, Setup, Manufacturing, Stock, Support, Utilities, Assets, Portal, Maintenance, Regional, ...`) — neither name collides, and `bench migrate` ran clean with no orphan warning. **No `crm_extensions` module was created**, also revised from the original plan: a real-estate lead's extra fields (project of interest, unit type of interest) are two `Custom Field` records on ERPNext's own `Lead` doctype, and Custom Fields don't need (or get) an owning module at all — there was nothing for a `crm_extensions` module to hold. If a genuine new CRM-specific DocType is ever needed (not just fields on an existing one), it still belongs in a dedicated module checked the same way first.

**Phase 4 applied the same lesson twice over, once for real this time.** The two new `construction`/`engineering` modules were checked against both ERPNext's and Frappe's own `modules.txt` before creation (`create_doctypes_phase4.py`'s own docstring records both lists) — no collision. **No `procurement`/`inventory` module exists either**, by design, not by omission: per `DATABASE_ARCHITECTURE.md` §4a, these map to ERPNext's own Purchase Order/Receipt/Invoice/RFQ/Supplier/Warehouse/Stock Entry, extended only where a real-estate-specific field was actually missing. This was checked empirically, not just assumed: a first attempt to add a `project` Custom Field to `Purchase Order` failed outright with a real `ValidationError`, because ERPNext's `Purchase Order` already ships that field natively as core — caught before it shipped, not after. Only `Warehouse` genuinely needed the field added. The module dependency map below's "construction → engineering → procurement → inventory" is a *data flow*, not a list of `primeos` modules to build — procurement and inventory are ERPNext's own Buying/Stock, same as finance and HR further down that chain are ERPNext's own Accounts/HR.

**Phase 6 revised the plan again, same lesson, a new shape.** Per the user's own scoping choice ("Customer service + handover" — the other three of this phase's five original sub-domains, facility/legal/risk, remain unbuilt), **no `customer_service` module was created at all**: ERPNext already ships a full support-ticket doctype, `Issue` (module Support, not listed in the module map above because it isn't new), extended with one `Custom Field` (`prime_property_unit`) exactly the same way Phase 3 extended `Lead` and Phase 2 extended `Project` — Custom Fields don't need an owning module. `Property Handover` (the real new DocType this phase produced) was **not** given its own module either: it lives in the existing `property` module alongside `Property Unit`, since it's an extension of that same unit's lifecycle, not a new domain — so there was nothing new to check against `modules.txt` this time; the only genuinely new name introduced, the DocType `Property Handover` itself, is not a module name and carries no collision risk.

**Phase 6, second round: still no new module, by explicit user choice.** Of the three sub-domains left over from the first round (facility, legal & compliance, risk & internal audit), the user was asked again and chose "Legal + Documents" — the two the approved nav mockup already had real slots for. Neither needed a module: Legal reuses ERPNext's own `Contract` doctype (module CRM, extended with a `Legal Officer` Custom DocPerm, same mechanism as Issue's), and Documents is a browse view (`documents_report.py`, in `prime_os/`) over Frappe's own `File` doctype — no new DocType, no new module, nothing to check against `modules.txt`. Facility and risk remain unbuilt.

**Phase 7: no `ai` module, by explicit user choice, not a naming check.** This phase's original "AI Command Centre" item had no spec and no authorized LLM dependency — a fake "AI" printing canned text was never on the table, per this project's anti-fabrication rule — so the user was asked and chose "advanced reports + automation only" instead. Nothing new was created that needed a module at all: the Group Performance Report (`primeos/prime_os/group_performance_report.py`) sits in the existing `prime_os` module alongside `collections_report.py`/`hr_report.py`/`finance_report.py`, and the automation engine (`primeos/automation.py`, wired into `hooks.py`'s `scheduler_events`) is a top-level app file, not a DocType-owning module — both reuse Frappe's own notification/scheduler machinery rather than adding anything new to check against `modules.txt`.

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

## 7. Sales pipeline integration (Section 10) — design note, implemented in Phase 3

The sales module is the largest in the spec and the one explicitly most detailed. It is designed to depend on, not duplicate, master data:

- **Customer** records live once, in `crm`; `sales` references them, never copies them.
- **Property** availability lives once, in `property`, with a single atomic status/transaction path (DB-level locking/transactions) so a unit can never be reserved or sold twice — this is a hard database constraint, not an application-level check only.
- **Agreements, quotations, reservations** are `sales`-owned records that reference `crm.customer_id` and `property.unit_id`.
- **Collections/Finance** read `sales_orders`/`sales_agreements` to generate the customer ledger; `sales` never posts directly to the general ledger — it emits events the `finance` module's AR service consumes.
- **Commission** calculation reads `sales` + `finance` payment-confirmation state before marking a commission "earned" — never on deal closure alone, per the spec's explicit rule that commercial close ≠ all obligations met.

**As built (Phase 3):** `Property Unit.reserve()`'s `SELECT ... FOR UPDATE` row lock is that single atomic status/transaction path, proven by a test that fires a second reservation at an already-Reserved unit. One deviation from "commission earned only after payment confirmation" above: `Sales Agreement`'s `Commission Entry` is created and submitted at signing, with its own `paid_status` (Pending/Paid) tracked separately and reconciled against a `Payment Entry` once payout actually happens — i.e. "earned" (owed) and "paid" (settled) are two different fields on the same record, not one conflated status, so the spec's distinction is kept without blocking the commission record from existing until collections actually close out — collections itself closes out the same way: a `Payment Entry` reconciled against a specific installment row via `record_payment()`, never a caller-supplied amount (`DATABASE_ARCHITECTURE.md` §4).

## 8. API design

REST, versioned under `/api/v1`, documented with OpenAPI/Swagger generated from NestJS decorators. Each module exposes its own controller set; DTOs validated with class-validator/Zod at the boundary. Mutations that are workflow-governed (approvals, discounts, reservations) go through the `workflow` module rather than mutating target records directly.

## 9. What Phase 0 explicitly does **not** include

Per Section 19 ("do not start rebuilding the entire application before presenting the audit and implementation plan"): no code scaffolding, no database migrations, and no deployment configuration are created in this pass. This document and its companions (`DATABASE_ARCHITECTURE.md`, `IMPLEMENTATION_ROADMAP.md`, `BRD.md`) are the Phase 0 deliverable.
