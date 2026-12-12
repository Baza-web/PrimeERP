# PRIME OS — Organization Setup (Company, Departments, Roles)

**Status: provisional.** Per `BRD.md` items 1 and 2, the validated legal entity list and the real org chart/role list have not been confirmed by Prime Group / Prime Lands PLC. This configuration is a reasonable, reversible starting scaffold so Phase 1 work (RBAC, workflow, dashboards) isn't blocked — not a final answer. Nothing here was invented beyond what the master spec already named or what is required for the framework to function; where the spec gave no names, generic placeholders are used and flagged below.

Configured directly on the dev site (`primeos.localhost`) via `bench console`, since the ERPNext setup wizard bundles assumptions (fiscal year, defaults) we'd rather set explicitly. Scripts used are not committed (one-off, run against a specific site) — this doc records exactly what was created so it can be reproduced or audited.

## 1. Company

| Field | Value | Note |
|---|---|---|
| Company name | Prime Lands PLC | Per `BRD.md` item 1's resolved default — the one confirmed entity. No subsidiary/associate/JV entities created. |
| Abbreviation | PLP | Required by Frappe/ERPNext for account/record naming. |
| Default currency | LKR | Enabled on the site (was disabled by default). |
| Country | Sri Lanka | |
| Chart of accounts | ERPNext's generic **"Standard"** template | **Not** a real Sri Lankan statutory chart of accounts — per `BRD.md` item 3, no tax rates or a confirmed CoA exist yet. This must be replaced with an accountant-reviewed CoA before go-live. |

## 2. Fiscal Years

Created `2026` (2026-01-01 → 2026-12-31) and `2027` (2027-01-01 → 2027-12-31) — a generic calendar-year assumption, not a confirmed financial year. Revise if Prime Lands PLC uses a non-calendar fiscal year.

## 3. Departments

A root group department ("All Departments") plus 13 provisional departments, chosen to roughly mirror the master spec's module list (Section 5) since no real org chart exists yet:

Executive & Group Management, Sales & Marketing, CRM & Customer Service, Land & Project Development, Construction, Engineering & Quantity Surveying, Procurement & Supply Chain, Inventory & Warehouse, Finance & Accounts, Human Resources, Legal & Compliance, IT & Systems, Facilities Management.

No sub-departments, divisions, regions, or branches configured — the spec's "configurable organizational hierarchy" (Section 3) is available in Frappe's `Department` tree doctype whenever that detail is confirmed.

## 4. Roles

Two groups of `Role` records were created (names only — **no permission matrix was configured**; `BRD.md` item 2 explicitly blocks the `rbac` permission matrix on a confirmed org chart, so these roles exist to be assignable later, with Frappe/ERPNext's default permissions until a real matrix is built):

**Sales organization structure — verbatim from the master spec, Section 10.1:**
Group Sales Director, Company Sales Director, Regional Sales Manager, Project Sales Manager, Sales Operations Manager, Sales Manager*, Team Leader, Sales Executive, Sales Coordinator, Digital Sales Manager, International Sales Manager, Call Centre Executive, Broker Relationship Manager, Channel Partner, Sales Administrator.

*`Sales Manager` and `HR Manager` already existed as ERPNext/Frappe standard roles — reused rather than duplicated.

**Generic admin/finance/HR/ops roles — provisional, not named anywhere in the spec, added only so each module area has at least one assignable role:**
Group Chief Executive Officer, Group Chief Financial Officer, Finance Manager, Finance Officer, HR Manager*, HR Officer, Project Manager, Site Engineer, Quantity Surveyor, Procurement Officer, Inventory Controller, Legal Officer, Customer Service Officer, Facility Manager, IT Administrator.

30 custom roles total, verified present via `frappe.db.exists`. **This generic list is the part most likely to change** once the real org chart (`BRD.md` item 2) is confirmed — expect roles to be renamed, merged, or reporting lines added via Frappe's Role Profile / User Permission layer at that point.

## 5. What this does not do

- No employees, users, or user-role assignments were created — there's no confirmed staff list yet.
- No permission rules (doctype-level read/write/submit/cancel grants per role) were configured — Frappe/ERPNext's shipped defaults apply until the RBAC matrix (`BRD.md` item 2) is designed.
- No reporting-line hierarchy between roles — Section 10.1 only lists titles, not a reporting structure.
- No workflow states/transitions were touched.
