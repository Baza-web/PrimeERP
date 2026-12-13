# PRIME OS — Database Architecture (Initial Plan)

**Status:** Revised for the Frappe/ERPNext pivot. Frappe does not use hand-designed relational schemas the way a custom NestJS/Prisma backend would — the database is **generated from DocType metadata** (Frappe's schema+form+permission unit). This document maps the master spec's logical schema list (Section 7) onto that paradigm, and records where it is ERPNext's existing schema vs. new `primeos` DocTypes.

## 1. Engine and conventions

- **MariaDB** (confirmed — see `BRD.md` item 10), one physical database per site (Frappe's standard model: one DB per tenant/site, not schema-per-domain). Multi-company scoping is handled Frappe-natively: ERPNext's `Company` doctype plus "Permission for Value" style controls already restrict a user's visible records to their assigned companies — the master spec's `company_id`-per-table requirement is satisfied by ERPNext's existing `company` Link field convention, which `primeos` DocTypes follow.
- Every Frappe DocType automatically gets: `name` (primary key, configurable auto-naming), `creation`, `modified`, `owner`, `modified_by` — this is Frappe's built-in equivalent of the spec's `id`/`created_at`/`updated_at`/`created_by`/`updated_by` convention. No custom base-table work needed.
- **Audit:** Frappe's `Version` doctype automatically stores a diff of every saved change to a submittable/tracked document — this satisfies Section 12's "posted transactions must not be silently overwritten" and the audit-trail requirement in Section 6.5, natively.
- **Immutability of financial/transactional history:** Frappe's **submittable DocTypes** (`is_submittable`) give documents a draft → submitted → cancelled lifecycle; a submitted document's values are locked, and reversal happens via a linked Cancellation or a Credit/Debit Note — never an in-place edit. ERPNext's accounting and stock documents already work this way; `primeos`'s sales agreements, reservations and commission records use the same pattern.
- **Foreign keys:** Frappe's `Link` field type is the equivalent — enforced at the application layer with referential-integrity checks on save/delete (Frappe does not generally use native SQL foreign-key constraints, by framework design). This is a deliberate deviation from the master spec's "foreign keys enforced at the database level" — flagged, not hidden: integrity is enforced by the framework consistently across all Frappe apps, including ERPNext itself.

## 2. Mapping the master spec's logical schema list (Section 7) onto Frappe apps/modules

| Master-spec schema | Where it lives |
|---|---|
| `core`, `identity`, `rbac` | Frappe framework core (User, Role, Role Profile, Permission Manager, Session) — **built-in**, configured not built. |
| `organization` | ERPNext's `Company`, `Department`, `Branch`, `Cost Center` — **built-in**, extended with any Prime Group–specific fields via Customize Form. |
| `workflow` | Frappe's `Workflow` doctype (states, transitions, role-based actions) — **built-in**, configured per business process. |
| `notifications` | Frappe's `Notification` doctype + Email Queue — **built-in**. |
| `audit` | Frappe's `Version` doctype — **built-in**, automatic. |
| `documents` | Frappe's `File` doctype + attachments, folder-like linking via `Document Type`/`Attach` fields — **built-in**. |
| `land`, `projects` (real-estate-specific parts), `construction`, `engineering`, `property`, `sales` pipeline, `collections` (real-estate-specific parts), `customer-service`/handover, `facility`, `legal`, `marketing`, `risk`, `ai` | **New `primeos` app** — custom DocTypes, one module per domain (see `ARCHITECTURE.md` §4). |
| `procurement`, `inventory` | **ERPNext**: Purchase Order/Receipt/Invoice, Request for Quotation, Supplier, Warehouse, Stock Entry, etc. — extended with real-estate-specific fields/doctypes only where ERPNext's generic manufacturing/retail model doesn't fit construction materials tracking. |
| `crm` (customer master) | **ERPNext's `Customer`/`Contact`/`Address`** doctypes are the single customer master; `primeos` adds real-estate-specific fields/child tables via Customize Form rather than a parallel customer table. |
| `finance` | **ERPNext**: Chart of Accounts, GL Entry, Payment Entry, Bank Account, Fixed Asset, Budget, Project (for project accounting). |
| `hr` | **ERPNext**: Employee, Attendance, Leave Application, Salary Structure, Salary Slip. |
| `analytics` | Frappe's Query Report / Report Builder / Dashboard doctypes, plus `primeos` custom reports where needed. |
| `integrations` | Frappe's `Integration Request` log pattern + custom `primeos` DocTypes for credential storage where a third-party integration needs its own config. |

## 3. Master-data duplication rule

Unchanged in intent: ERPNext's `Customer` is the single customer master, and `primeos`'s property/unit DocType is the single property master. Every `primeos` sales-pipeline DocType (Lead, Opportunity, Reservation, Agreement) references these via **Link fields**, never a second copy of name/contact/KYC or availability data. A property unit's availability state transition (Available → Reserved → Sold) is enforced through Frappe's document locking (`frappe.db.get_value(..., for_update=True)` inside a DB transaction) at the point of reservation, so two users cannot reserve the same unit — the hard database-level guarantee the master spec requires, implemented in Frappe's idiom rather than a raw SQL constraint.

**As built (Phase 3):** `Property Unit.reserve()` (`apps/primeos/primeos/property/doctype/property_unit/property_unit.py`) locks with `frappe.db.sql("SELECT status FROM \`tabProperty Unit\` WHERE name=%s FOR UPDATE", ...)`, not `get_value(for_update=True)` exactly as sketched above — same locking primitive, called directly so the fetched value is used for the check rather than relying on the ORM's own caching. Proven with a test that attempts a second reservation against an already-Reserved unit and asserts rejection with zero orphaned `Reservation` records.

## 4. Payment / Installment Plans (`collections`)

Per `BRD.md` item 13, every property sale carries a **customizable, percentage-based installment schedule**, not a fixed one. Modeled as two `primeos` DocTypes:

- **`Payment Plan Template`** — a reusable, project-level default: a child table of ordered rows (`installment_no`, `period_label` e.g. "Month 1", `percent_of_price`). Confirmed starting default (per the client): Month 1 — 10%, Month 2 — 10%, Month 3 — 5%, then the remaining balance split evenly across the rest of the construction period (e.g. 4%/month) until 100%. A project can define its own template, or reuse the default.
- **`Sale Payment Plan`** — created per sale/agreement by copying a template's rows onto the record, so sales staff can then freely edit individual row percentages (or amounts) for that one customer — this is the "customizable according to client flexibility" requirement. Linked to the `Sale`/`Agreement` and to the `Customer` (ERPNext) and `Property Unit` (`primeos`) via Link fields, never duplicated data.
- **Validation:** on save, row percentages must sum to exactly 100% (rounding absorbed into the final installment) before the plan can be attached to a confirmed sale — enforced in a `validate()` hook, not just in the UI.
- **Due-date anchoring:** each row resolves to a concrete due date either as an offset from the agreement/booking date (calendar-month plan) or from a linked construction milestone (milestone-based plan) — both are supported by the schema; which one is the project's default is still open (`BRD.md` item 13).
- **Collections reporting** reads across all `Sale Payment Plan` rows to produce: (a) **Monthly Commitments** — total amount due across all active plans in the current period, and (b) **Pending** — unpaid/overdue installments per customer, cross-checked against ERPNext `Payment Entry` records reconciled to each row.

**As built (Phase 3):** `Sale Payment Plan` gained an `anchor_date` field (set to the Sales Agreement's `agreement_date` by `create_payment_plan()`), and `Payment Plan Installment Row` gained `amount`, `due_date`, `paid_amount`, `linked_payment_entry` (`apps/primeos/primeos/create_doctypes_phase3_collections.py`, direct field additions — no new DocType or module). `resolve_installment_due_date()` (`primeos/prime_os/payment_plan_utils.py`) implements the calendar-month offset as `add_months(anchor_date, installment_no - 1)` and returns `None` for a Construction Milestone row — left unset rather than guessed, since no milestone data model exists yet (Phase 4). `Sale Payment Plan.resolve_due_dates()` applies this to every row and computes `amount` from `percent_of_price`; `record_payment(installment_row_name, payment_entry)` reconciles a row against a *submitted* ERPNext `Payment Entry`, reading `paid_amount` from the Payment Entry itself so a row can't be marked paid by a caller-supplied number. Row status (Pending/Overdue/Partially Paid/Paid) is computed on demand by `installment_status()`, never stored, so it can't go stale as `paid_amount` or the clock changes. `primeos.prime_os.collections_report` exposes `monthly_commitments(period=None)` and `pending(customer=None)` as whitelisted read APIs (raw SQL join across the two doctypes, so permission is checked explicitly via `frappe.has_permission("Sale Payment Plan", "read", throw=True)` rather than relying on the ORM's own per-doctype check, which a raw join bypasses). A **Collections** frontend screen renders both. One pre-existing environment gap found while testing `record_payment()` against a real `Payment Entry`: this site's ERPNext `Party Type` fixture (Customer/Supplier/Employee/Shareholder) was never seeded — normally created by ERPNext's setup wizard, skipped here since the site was built by script — which silently made every `Payment Entry` against a Customer or Supplier fail site-wide, not just this feature; fixed by seeding the same values ERPNext's own installer would have used. A related, same-cause gap (`Customer Group` is also empty, which blocks Frappe's own `bench run-tests --app primeos` test-fixture synthesis for the *whole app*) was found but left unfixed as outside this phase's scope.

## 5. Multi-currency (exchange rate sync)

Prime Lands PLC's base currency is LKR, but Section 10.1's `International Sales Manager` role implies foreign-currency customers. Rather than a new DocType, this reuses Frappe/ERPNext's existing **`Currency Exchange`** doctype — already the mechanism ERPNext's accounting/sales documents use for multi-currency conversion — populated automatically instead of by manual entry:

- `apps/primeos/primeos/currency_sync.py`: `sync_exchange_rates()` fetches latest LKR-based rates and upserts a `Currency Exchange` record (both directions: LKR→X and X→LKR) for every **enabled** `Currency`. Registered as a daily `scheduler_events` hook; also exposed as a whitelisted `sync_exchange_rates_now()` for a manual "Sync Now" trigger. Idempotent per calendar day.
- Currently enabled currencies (ERPNext's own defaults for a Sri Lanka–based company, not hand-picked): LKR, USD, EUR, GBP, AUD, AED, JPY, INR, CNY, CHF. Adding a currency is just enabling it in Frappe's `Currency` list — no code change.
- **Source swapped, flagged, not silent:** the user pointed at `fawazahmed0/exchange-api` (a free, keyless, CC0-licensed JSON feed served from `cdn.jsdelivr.net` / `currency-api.pages.dev`). Those hosts are not reachable under this environment's current network policy. `open.er-api.com` — already allow-listed here, and functionally equivalent (free, keyless, daily-updated, includes LKR) — is used instead. To use the originally-named source, the environment's allowed hosts would need `cdn.jsdelivr.net` and/or `currency-api.pages.dev` added (a one-time approval).

## 6. Multi-company architecture

Prime Group operates five named legal entities as of the client's confirmation (`BRD.md` item 1), each running its own projects and operations:

| Company | Type (as given) |
|---|---|
| Prime Lands Public Limited | Public (previously tracked as "Prime Lands PLC") |
| Prime Lands Private Limited | Private — distinct entity from the above, not a duplicate |
| Bhoomi Private Limited | Private |
| Prime Melwa (Pvt) Ltd | Private |
| Muse | Interior/fit-out company — exact legal suffix not given, not assumed |

More companies can be added at any time — this is explicitly an ongoing capability, not a one-time setup list. Frappe/ERPNext is multi-company-native, so this is configuration, not a schema change:

- Every transactional doctype (Sales Order, Payment Entry, Property Unit's linked accounting docs, etc.) carries a mandatory `company` field in ERPNext already — each company's records, including its own Projects, are naturally siloed by this field, not by separate databases/schemas. One Frappe site, many `Company` records.
- Per-company independence this gives for free: own chart of accounts, own fiscal year, own bank accounts, own default currency, own numbering series, own users/role assignment via ERPNext's "User Permission" (restrict a user to only see documents of their assigned company/companies).
- **Consolidated / group view**: per the master spec's requirement that "authorized group executives must be able to view consolidated information," a company-scoped report can be rolled up across all five (or more) companies for users holding a to-be-defined "Group Executive" permission level — modeled in the Executive Dashboard mockup as a "Group Consolidated (All Companies)" option alongside each individual company.
- **UI pattern**: a company switcher in the app's topbar (mocked in `docs/design/executive-dashboard-mockup.html`) lets a user swap their working company context without leaving the page; an "Add Company" action is the entry point for onboarding a new entity — kept live and reusable, since the client expects to add more over time.
- Adding a company in Frappe is a single `Company` doctype insert (same pattern used for Prime Lands Public Limited — see `ORG_SETUP.md` §1); no code change is needed to add further entities.
- Prime Melwa (Pvt) Ltd now carries three projects: Lotus Grove (Kandy, under construction) and two new ones confirmed by the client — **Prime Marina 1** and **Prime Marina 2**, both in Port City, Colombo. A group-wide **Projects** list screen (`docs/design/projects-mockup.html`) rolls up every project across all companies with company/status filters, so a new project is discoverable the moment it's added, not just from inside its own company's context.

## 6a. Sign-in

Mocked and tested (`docs/design/login-mockup.html`): a single sign-in screen for every role — Super Admin, Director and Staff all use the same form, since which companies a user sees is resolved after authentication via `User Permission` (§7), not chosen at login. Frappe's own session/auth (`frappe.auth`) is the real implementation target — no custom auth system is being built. Wrong credentials show an inline error rather than a native browser validation popup (deliberately: the first draft used `type="email"` with `required`, which silently blocked the custom error-state demo — fixed by switching to `type="text"` with the format check done in JS, since the real app's error state is server-driven, not a native browser constraint).

## 7. Access control: Super Admin, Directors, Staff

Confirmed requirement: a Super Admin sees every company's data; Directors and Staff are restricted to the company/companies they're assigned to. This maps directly onto two Frappe/ERPNext primitives already used elsewhere in this spec (§6) — no new permission engine needed:

- **`Role`** (already seeded, see `ORG_SETUP.md` §4) sets *what a user can do* (e.g. `Sales Manager`, `Finance Officer`). A new `Super Admin` role is added with Frappe's `System Manager`-equivalent scope.
- **`User Permission`** (Frappe's stock doctype, one row per user × allowed `Company` value) sets *which company's data a user can see*. A Super Admin simply has no `User Permission` restriction row — every company is visible by default once no row narrows it. A Director/Staff member gets one `User Permission` row per company they're allowed to access, so multi-company access is just multiple rows, not a special case.
- The **Admin Panel** (`docs/design/admin-panel-mockup.html`) is the UI for this: a Directors/Staff list showing each user's role, department and a "Company Access" column (an "All Companies" badge for Super Admins, one pill per assigned company otherwise — **a user can hold more than one company pill**, since the client confirmed some staff work across two companies in-house), with add/edit/delete actions. The add/edit form's "Super Admin" toggle checks and locks every company checkbox (since a Super Admin's access can't be narrowed); turning it off hands control back to a multi-select checklist of all five companies (§6) plus any added later.
- Deleting a user here maps to disabling the Frappe `User` record (not a hard delete), so historical documents they created/approved keep a valid reference — standard Frappe practice.
- This is the `rbac permission matrix` placeholder flagged in `BRD.md` item 2; the exact role → permission mapping beyond "company scoping" (e.g. which roles can approve discounts, see payroll, etc.) is still open per that item.

## 8. Sales Agent profiles, commission & performance

A dedicated `Sales Agent` doctype (extends/links to the `Employee` or stands alone for external brokers — both Section 10.1 roles include internal executives and external channel partners/brokers):

- **Profile**: name, photo, contact details, company, team/project assignment, reporting manager, join date — mirrors the left-hand agent list / right-hand profile panel in `docs/design/sales-agents-mockup.html`.
- **Commission Structure**: a child table of `(tier, condition, rate)` rows **per individual agent** (confirmed: rates vary agent-to-agent — e.g. 2%, 3%, 5% — not one fixed company-wide rate), same "configurable, not hard-coded" principle as the Payment Plan Template (§4). See `BRD.md` item 4.
- **Per-unit discount override**: separately from commission, the actual sale price can carry a discount set "as needed" per unit/customer (confirmed, not a fixed discount schedule) — modeled as an editable field on the sale/unit, shown in `docs/design/property-inventory-mockup.html`'s unit detail panel. Who is allowed to apply/approve a discount (an approval threshold per role) is still open (`BRD.md` item 4).
- **Performance tracking**: units sold (MTD/YTD) and sales value roll up from the agent's linked Sales Orders/Opportunities in the `sales_pipeline` module; commission earned/paid/pending is computed from confirmed sales against the agent's commission structure, reconciled against `Payment Entry` records for the "paid" vs. "pending" split shown in the mockup's Recent Deals table.
- A performance badge (Top Performer / On Target / Below Target / New) is a computed, threshold-based classification (not a stored field), so thresholds can be tuned without a schema change.

**As built (Phase 3):** `Sales Agent` is a real DocType (`sales_pipeline` module), standing alone rather than extending `Employee` — brokers and channel partners don't have one, and an internal executive's `Sales Agent` record links to their `User` optionally, so nothing forces a login to exist first. Its `Commission Tier Row` child table is exactly the per-agent, per-tier structure above. The condition-matching engine (evaluating each tier's free-text `condition`, e.g. "first 5 units/month") is still open per `BRD.md` item 4 — `applicable_commission_rate()` uses the agent's first/standard row rather than guessing a higher tier applies, so a commission is never silently overpaid by an unverified condition. A `Sales Target` DocType (units/value per agent per period, rolled up from submitted `Sales Agreement`s) covers the "targets" entity from the Section 10 list; the performance-badge classification itself is not yet built.

## 9. Project plans — master plan, floor plans, house plans, unit types, client view

Confirmed requirement: each project has defined unit types/sizes and needs its master site plan and floor plans uploaded, with a one-click way to show the client the master plan, floor plan(s) and everything else fed in when the project is updated.

- **`Project`** gains a child table of **Unit Types** (type name, size in sqft, bedroom count, unit count of that type, and a `kind` flag of `Apartment` or `House`) — each `Property Unit` (§2) links to one Unit Type, so a unit's plan is reached via its type rather than duplicated per unit.
- **Plan documents** (master site plan, one floor plan per apartment Unit Type, one house plan per house/villa Unit Type) are stored as standard Frappe **File** attachments linked to the Project / Unit Type record — no new storage layer, reusing Frappe's existing file/document handling (already relied on for `docs`/Documents module). Each upload keeps uploader and timestamp (Frappe's standard file metadata), so "fed in when we update each project" is naturally versioned.
- A boolean **"Include in client view"** flag per document controls what's visible in the client-facing share — internal-only drawings (e.g. structural/engineering plans) can be uploaded without being client-visible.
- **Mixed-use projects** (apartments + standalone houses/villas in one project) keep the apartment floor plans and house plans as two distinct, separately-labeled galleries rather than one undifferentiated "floor plan" bucket — confirmed by the client's own phrasing ("apartment / house plan") and modeled for Prime Marina 1 (`docs/design/project-plans-marina1-mockup.html`): 4 apartment unit types (Studio 550 sqft, 1BR 850 sqft, 2BR 1,450 sqft, 3BR Sky Residence 2,100 sqft) plus 2 house unit types (Marina Villa 3BR 3,200 sqft, Marina Villa 4BR 4,100 sqft), every size exact, none vague.
- **One-click client view**: a "Share with Client" action opens a read-only, branding-only view — master plan hero image, apartment floor plan gallery, and house plan gallery, no internal pricing/admin controls — exactly the single click the client described. Mocked in `docs/design/project-plans-mockup.html` (Cinnamon Heights, apartments only) and `docs/design/project-plans-marina1-mockup.html` (Prime Marina 1, apartments + houses). In the real app this is the same data rendered through a public/shareable link (or sent in-session to a customer-facing CRM view), not a separate copy of the content.
- **Prime Marina 2** has been registered as a project under Prime Melwa (Pvt) Ltd (shown in the Projects list, `docs/design/projects-mockup.html`) but the client gave no unit/size details for it yet — it is deliberately shown as "Planning · No Plans Yet" rather than filled in with invented unit types, consistent with the anti-fabrication rule applied elsewhere in this spec.

**As built (Phase 3), one deviation from the plan above:** Unit Type is a real, standalone DocType (`apps/primeos/primeos/property/doctype/unit_type/`), not a child table on `Project` as first sketched — a child table row can't itself hold `File`-attachment child rows cleanly for "one floor plan per Unit Type," so each Unit Type got its own `Plan Document` table instead, and a Custom Field (`plan_documents`, also a `Plan Document` table) was added to `Project` for the master site plan. The "Include in client view" flag and the apartment/house gallery split are exactly as planned. The one-click client view is implemented as a whitelisted API, `primeos.property.client_view.get_project_client_view(project)` — returns master plan + apartment/house galleries filtered to client-visible documents only — rather than a dedicated frontend screen yet; no Phase 3 frontend screen renders it, so "one click" is currently an API call away from being wired to a button, not yet a button itself.

## 10. Finance — group consolidated reporting

Confirmed requirement: a Finance screen showing the group's financial position, consolidated across companies (`docs/design/finance-mockup.html`).

- **KPIs**: Revenue, Expenses, Net Profit, Accounts Receivable, Cash Position and Overdue Payables — all roll up from the same per-company transactional doctypes already described in §6 (Sales Invoice, Payment Entry, Purchase Invoice, etc.), filtered by fiscal year and company, same pattern as the Executive Dashboard.
- **Revenue by Company** is shown honestly: companies with real recorded activity show a real figure; a company just onboarded with no transactions yet shows "No activity yet," never an invented number — the same anti-fabrication principle already applied to legal entity names is extended here to financial reporting.
- **Accounts Receivable Aging** (Current / 1–30 / 31–60 / 61–90 / 90+ days) reconciles to the same Accounts Receivable figure shown in the KPI row and on the Executive Dashboard's "Outstanding Collections" tile, so the same number is never shown two different ways across screens.
- The Chart of Accounts / tax template categories behind "Expense Breakdown" are illustrative only until `BRD.md` item 3 (statutory tax rates, chart of accounts) is resolved with the client.

## 11. Build order

Follows the implementation roadmap (`IMPLEMENTATION_ROADMAP.md`):
1. Stand up Frappe + ERPNext on a site; configure Company, Departments, Roles (Phase 1 — core platform, now "configure the framework" rather than "build it").
2. Scaffold `primeos` app; build `land` and `projects` modules (Phase 2).
3. Build `property` and `sales_pipeline` modules on top of ERPNext's `Customer`/CRM (Phase 3) — the largest module, per the master spec's own emphasis. **Done**: inventory, atomic reservation, the full pipeline through signed agreements/commissions, and Customer Collections reporting are all real and tested — see `IMPLEMENTATION_ROADMAP.md`.
4. Build `construction`, `engineering` modules; configure/extend ERPNext's procurement and stock modules (Phase 4).
5. Configure ERPNext's accounting (chart of accounts, tax templates) and HR/payroll modules (Phase 5).
6. Build `customer_service`, `facility`, `legal`, `risk` modules (Phase 6).
7. Reports/dashboards and the AI module (Phase 7).

## 12. Explicitly deferred to business confirmation (see `BRD.md`)

- Final role/permission list for Frappe Role seed data.
- ERPNext chart of accounts structure and statutory tax/contribution codes (VAT, EPF/ETF) — ERPNext ships configurable tax templates; Sri Lanka-specific rates are **not** assumed.
- Discount-approval thresholds and commission rule parameters for the `sales_pipeline` module — as of Phase 3, this is now built and enforced in code (`Discount Approval Threshold`, zero authority by default), not just designed; the actual threshold values per role, and the commission tier condition-matching rules, remain business configuration to be confirmed before go-live, never hard-coded.
