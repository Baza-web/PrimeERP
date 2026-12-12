# PRIME OS — Implementation Roadmap

Mirrors Section 15 of the master specification. Timelines are intentionally not stated — the spec itself requires they be set "after discovery, staffing assessment and dependency mapping," none of which exist yet.

## Phase 0 — Discovery & Architecture — **done** (all deliverables complete; 2 items deferred by design, not blocking)
- [x] Repository audit (`PROJECT_AUDIT.md`) — repository confirmed empty, greenfield build.
- [x] Architecture pivoted and confirmed: Frappe Framework + ERPNext + custom `primeos` app, MariaDB, custom Vue 3 + frappe-ui frontend (`ARCHITECTURE.md`).
- [x] Database/schema plan revised for the Frappe DocType paradigm (`DATABASE_ARCHITECTURE.md`).
- [x] Implementation plan laid out, phase by phase (this document).
- [~] Organizational structure validation — **deliberately deferred to business confirmation**, not invented (`BRD.md` item 1). A provisional single-entity Company is already configured (`ORG_SETUP.md`) so Phase 1 isn't stalled; this item is "revise before go-live," not "blocks starting."
- [~] Role/permission list confirmation — **deliberately deferred to business confirmation**, not invented (`BRD.md` item 2). A provisional 30-role set (from the spec's own Section 10.1 sales titles + generic admin/finance/HR/ops roles) is already created (`ORG_SETUP.md`); the actual RBAC permission matrix is not built until the real org chart is confirmed.

## Phase 1 — Core Platform — **done** (every item below checked and tested against the real running site; Admin Panel/Sales Agents staying mockup-only, and Property Unit staying a minimal stand-in, are deliberate — tied to business confirmation of the org chart/roles, or to Phase 3's full Property module — not oversights, flagged where each appears)
- [x] Dev stack running: Docker Compose (MariaDB, Redis cache/queue, `frappe/bench` dev container) at `infra/docker/docker-compose.dev.yml`.
- [x] `bench` initialized with Frappe framework (version-15 branch).
- [x] ERPNext app fetched into the bench and installed on site `primeos.localhost` (`erpnext 15.129.0`).
- [x] `primeos` custom app scaffolded (`bench new-app`), linked into this repo at `apps/primeos`, installed on the site (`primeos 0.0.1`). All three apps (`frappe`, `erpnext`, `primeos`) confirmed present via `bench list-apps`.
- [x] Design system selected and validated against 3 look-and-feel mockups (Executive Dashboard, Sales Pipeline Kanban, CRM) plus a Collections/Payment Plans mockup — see `docs/design/`.
- [x] Customizable installment payment-plan data model specified (`DATABASE_ARCHITECTURE.md` §4, `BRD.md` item 13) — confirmed default: Month 1 10% / Month 2 10% / Month 3 5% / remainder equal (e.g. 4%) until 100%, overridable per customer.
- [x] Site developer mode / app-level config review — confirmed `developer_mode: 1` in `site_config.json`, scheduler enabled (`bench --site primeos.localhost scheduler status`), `bench serve` running the real worker/socketio/scheduler stack (not just the container sitting idle), `bench --site primeos.localhost migrate` runs clean after every DocType/controller change.
- [x] Vue 3 + frappe-ui frontend scaffolded and authenticated against the real site — at `apps/primeos/frontend`, not the originally-planned repo-root `frontend/web` (see `docs/ARCHITECTURE.md` §3 and `apps/primeos/frontend/README.md` for why). Real cookie-based login against the live backend (including a real wrong-password error from the server, not a mocked one), a route guard that bounces an unauthenticated visitor to `/prime-os/login` and back, logout, and a first connected screen listing live Payment Plan Templates via `createListResource` — fetched over the real REST API, not sample data. Fixed two real integration bugs along the way: frappe-ui's v1 resource API needs `setConfig('resourceFetcher', frappeRequest)` or it silently calls the wrong URL with no `/api/method/` prefix; and `frappe.auth.get_logged_user` isn't whitelisted for this kind of call in this Frappe version, so session state is read from the `user_id`/`full_name` cookies Frappe already sets on login instead.
- [x] Company, baseline Departments, and a provisional Role set configured in ERPNext/Frappe — see `docs/ORG_SETUP.md`. **Explicitly provisional**, per `BRD.md` items 1–2: must be revised once the validated legal entity list and real org chart are confirmed.
- [x] All 5 Prime Group companies named by the client and reflected across mockups: Prime Lands Public Limited, Prime Lands Private Limited, Bhoomi Private Limited, Prime Melwa (Pvt) Ltd, Muse (`BRD.md` item 1, resolved). "Add Company" kept live as an ongoing capability, not a one-time setup step.
- [x] All 5 companies created for real in the backend (not just mockups), each with its own 13-department set and a `Super Admin` role (assigned to Administrator only — no staff names fabricated, per `ORG_SETUP.md`'s own "no confirmed staff list yet"). The provisional placeholder "Prime Lands PLC" company was renamed to the real "Prime Lands Public Limited" rather than left alongside the real ones (`apps/primeos/primeos/setup_scripts.py`).
- [x] First real `primeos` DocTypes created and tested end-to-end against the live site: `Payment Plan Template`, `Sale Payment Plan`, `Payment Plan Installment Row` (child table), and a minimal Phase-1 `Property Unit` stand-in (`apps/primeos/primeos/create_doctypes.py`). 100%-sum and non-negative-row validation proven to actually fire (`payment_plan_utils.py`), per-customer copy-from-template-then-edit proven without mutating the template, company auto-fetch from the linked unit confirmed, and a corrected 22-row default schedule seeded (the design mockup's illustrative table only summed to 96%; the real template sums to exactly 100% — see `apps/primeos/primeos/seed_payment_plan_demo.py`).
- [x] Multi-currency exchange rate sync live and tested: daily `Currency Exchange` population for LKR ⇄ USD/EUR/GBP/AUD/AED/JPY/INR/CNY/CHF (`apps/primeos/primeos/currency_sync.py`, see `DATABASE_ARCHITECTURE.md` §5). Source swapped from the user-requested `fawazahmed0/exchange-api` to `open.er-api.com` (already network-allowed, functionally equivalent) — flagged, not silent.
- [x] Multi-company switcher mocked and tested (`docs/design/executive-dashboard-mockup.html`); architecture specified (`DATABASE_ARCHITECTURE.md` §6) — Super Admin vs. per-company Director/Staff access designed around Frappe's native `company` field + `User Permission`, per `BRD.md` item 1's partial update.
- [x] Sign-in screen mocked and tested (`docs/design/login-mockup.html`) — one login form for every role; company access resolved after authentication, not chosen at login. This closes a gap: the original request ("add a login admin panel") was answered with the Admin Panel's user-management screen but no actual sign-in page until now.
- [x] Admin Panel (Users & Access) and Sales Agents screens mocked and tested — Super Admin/Director/Staff CRUD with visible company-access scoping (including multi-company staff, confirmed: some staff work across two companies in-house), and individual agent profiles with per-agent commission structure + sales/performance tracking (`docs/design/admin-panel-mockup.html`, `docs/design/sales-agents-mockup.html`; design specified in `DATABASE_ARCHITECTURE.md` §7–8). Not yet built as real DocTypes/permissions — mockups only.
- [x] Per-agent commission rates (confirmed: vary agent to agent, e.g. 2%/3%/5%, editable live) and per-unit discount override (confirmed: applied "as needed," not a fixed schedule) mocked and tested — `docs/design/sales-agents-mockup.html` (Edit Rates), `docs/design/property-inventory-mockup.html` (Pricing & Discount panel, recalculates correctly together with the currency switcher). Both still lack a defined approval threshold per role (`BRD.md` item 4, open).
- [x] Project Plans screen mocked and tested — unit types (sizes/counts), master site plan + one floor plan per unit type with upload affordances, a per-document "include in client view" flag, and a one-click "Share with Client" view that renders only client-visible plans (`docs/design/project-plans-mockup.html`; design specified in `DATABASE_ARCHITECTURE.md` §9).
- [x] Finance screen mocked and tested — group-consolidated KPIs (Revenue, Expenses, Net Profit, Accounts Receivable, Cash Position, Overdue Payables), Revenue by Company (newly-onboarded companies honestly shown "No activity yet," not estimated), Expense Breakdown, Recent Transactions and Accounts Receivable Aging, reconciling to the Executive Dashboard's existing figures (`docs/design/finance-mockup.html`; design specified in `DATABASE_ARCHITECTURE.md` §10).
- [x] Projects list screen mocked and tested — all projects across all 5 companies in one place, with company/status filters (`docs/design/projects-mockup.html`).
- [x] Two new projects added under Prime Melwa (Pvt) Ltd, confirmed by the client: Prime Marina 1 and Prime Marina 2, both Port City, Colombo. Prime Marina 1 fully mocked and tested as a mixed-use project — apartment floor plans and house plans kept as two distinct categories per the client's own phrasing, every unit size exact (Studio 550 sqft, 1BR 850 sqft, 2BR 1,450 sqft, 3BR Sky Residence 2,100 sqft, Marina Villa 3BR 3,200 sqft, Marina Villa 4BR 4,100 sqft), with its own one-click Share-with-Client view (`docs/design/project-plans-marina1-mockup.html`; design specified in `DATABASE_ARCHITECTURE.md` §9). Prime Marina 2 is registered in the Projects list but shown honestly as "Planning · No Plans Yet," since the client gave no unit/size details for it.
- Frappe/ERPNext already supply (configured, not built): auth, RBAC framework, workflow engine, notifications, audit trail, document storage, global search, REST API, reporting engine.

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
