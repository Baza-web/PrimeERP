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

## 4. Payment / Installment Plans (`collections`)

Per `BRD.md` item 13, every property sale carries a **customizable, percentage-based installment schedule**, not a fixed one. Modeled as two `primeos` DocTypes:

- **`Payment Plan Template`** — a reusable, project-level default: a child table of ordered rows (`installment_no`, `period_label` e.g. "Month 1", `percent_of_price`). Confirmed starting default (per the client): Month 1 — 10%, Month 2 — 10%, Month 3 — 5%, then the remaining balance split evenly across the rest of the construction period (e.g. 4%/month) until 100%. A project can define its own template, or reuse the default.
- **`Sale Payment Plan`** — created per sale/agreement by copying a template's rows onto the record, so sales staff can then freely edit individual row percentages (or amounts) for that one customer — this is the "customizable according to client flexibility" requirement. Linked to the `Sale`/`Agreement` and to the `Customer` (ERPNext) and `Property Unit` (`primeos`) via Link fields, never duplicated data.
- **Validation:** on save, row percentages must sum to exactly 100% (rounding absorbed into the final installment) before the plan can be attached to a confirmed sale — enforced in a `validate()` hook, not just in the UI.
- **Due-date anchoring:** each row resolves to a concrete due date either as an offset from the agreement/booking date (calendar-month plan) or from a linked construction milestone (milestone-based plan) — both are supported by the schema; which one is the project's default is still open (`BRD.md` item 13).
- **Collections reporting** reads across all `Sale Payment Plan` rows to produce: (a) **Monthly Commitments** — total amount due across all active plans in the current period, and (b) **Pending** — unpaid/overdue installments per customer, cross-checked against ERPNext `Payment Entry` records reconciled to each row.

## 5. Multi-currency (exchange rate sync)

Prime Lands PLC's base currency is LKR, but Section 10.1's `International Sales Manager` role implies foreign-currency customers. Rather than a new DocType, this reuses Frappe/ERPNext's existing **`Currency Exchange`** doctype — already the mechanism ERPNext's accounting/sales documents use for multi-currency conversion — populated automatically instead of by manual entry:

- `apps/primeos/primeos/currency_sync.py`: `sync_exchange_rates()` fetches latest LKR-based rates and upserts a `Currency Exchange` record (both directions: LKR→X and X→LKR) for every **enabled** `Currency`. Registered as a daily `scheduler_events` hook; also exposed as a whitelisted `sync_exchange_rates_now()` for a manual "Sync Now" trigger. Idempotent per calendar day.
- Currently enabled currencies (ERPNext's own defaults for a Sri Lanka–based company, not hand-picked): LKR, USD, EUR, GBP, AUD, AED, JPY, INR, CNY, CHF. Adding a currency is just enabling it in Frappe's `Currency` list — no code change.
- **Source swapped, flagged, not silent:** the user pointed at `fawazahmed0/exchange-api` (a free, keyless, CC0-licensed JSON feed served from `cdn.jsdelivr.net` / `currency-api.pages.dev`). Those hosts are not reachable under this environment's current network policy. `open.er-api.com` — already allow-listed here, and functionally equivalent (free, keyless, daily-updated, includes LKR) — is used instead. To use the originally-named source, the environment's allowed hosts would need `cdn.jsdelivr.net` and/or `currency-api.pages.dev` added (a one-time approval).

## 6. Multi-company architecture

Prime Group operates more than one legal entity (confirmed: Prime Lands PLC plus at least one further "Private" company, with more under the group — exact names pending, see `BRD.md` item 1). Frappe/ERPNext is multi-company-native, so this is configuration, not a schema change:

- Every transactional doctype (Sales Order, Payment Entry, Property Unit's linked accounting docs, etc.) carries a mandatory `company` field in ERPNext already — each company's records are naturally siloed by this field, not by separate databases/schemas. One Frappe site, many `Company` records.
- Per-company independence this gives for free: own chart of accounts, own fiscal year, own bank accounts, own default currency, own numbering series, own users/role assignment via ERPNext's "User Permission" (restrict a user to only see documents of their assigned company/companies).
- **Consolidated / group view**: per the master spec's requirement that "authorized group executives must be able to view consolidated information," a company-scoped report can be rolled up across companies for users holding a to-be-defined "Group Executive" permission level — modeled in the Executive Dashboard mockup as a "Group Consolidated (All Companies)" option alongside each individual company.
- **UI pattern**: a company switcher in the app's topbar (mocked in `docs/design/executive-dashboard-mockup.html`) lets a user swap their working company context without leaving the page; an "Add Company" action is the entry point for onboarding a new entity once its legal details are confirmed.
- Adding a company in Frappe is a single `Company` doctype insert (same pattern used for Prime Lands PLC — see `ORG_SETUP.md` §1); no code change is needed to add Prime Group's remaining entities once they are named.

## 7. Build order

Follows the implementation roadmap (`IMPLEMENTATION_ROADMAP.md`):
1. Stand up Frappe + ERPNext on a site; configure Company, Departments, Roles (Phase 1 — core platform, now "configure the framework" rather than "build it").
2. Scaffold `primeos` app; build `land` and `projects` modules (Phase 2).
3. Build `property` and `sales_pipeline` modules on top of ERPNext's `Customer`/CRM (Phase 3) — the largest module, per the master spec's own emphasis.
4. Build `construction`, `engineering` modules; configure/extend ERPNext's procurement and stock modules (Phase 4).
5. Configure ERPNext's accounting (chart of accounts, tax templates) and HR/payroll modules (Phase 5).
6. Build `customer_service`, `facility`, `legal`, `risk` modules (Phase 6).
7. Reports/dashboards and the AI module (Phase 7).

## 8. Explicitly deferred to business confirmation (see `BRD.md`)

- Final role/permission list for Frappe Role seed data.
- ERPNext chart of accounts structure and statutory tax/contribution codes (VAT, EPF/ETF) — ERPNext ships configurable tax templates; Sri Lanka-specific rates are **not** assumed.
- Discount-approval thresholds and commission rule parameters for the `sales_pipeline` module (the DocTypes are designed now; the values are configuration, confirmed before go-live, never hard-coded).
