"""Phase 6 — Customer & Group Operations: Customer Service + Property Handover.

Per the user's own Phase 6 scoping decision ("Customer service + handover"), this phase covers
two of Phase 6's five original sub-domains. DATABASE_ARCHITECTURE.md §2 lumps customer-service,
handover, facility, legal and risk into one generic "new primeos app -- custom DocTypes" row
with no field-level design, there is no BRD item for any of them, and `docs/design/` has no
mockup either -- the same "undesigned, generic stub" situation Phase 5's HR portion was in.
Facility management, legal & compliance and risk & internal audit are left for a later phase
with real business input, same as Phase 5 deferred payroll/attendance *processing* screens.

Customer Service reuses ERPNext's own `Issue` doctype (module Support) rather than a parallel
`primeos` doctype -- it already ships customer/status/priority/issue_type/description/
resolution_details/company/project/opening_date, matching DATABASE_ARCHITECTURE.md's "single
master, no duplication" rule (the same reasoning already applied to Phase 3's Lead reuse and
Phase 5's Employee reuse). The only real-estate-specific thing missing is a link to which unit
a ticket concerns, added as a Custom Field -- never by editing issue.json/.py directly, per
ARCHITECTURE.md's established "extend core doctypes via Custom Field, never edit core files"
rule. Issue only ships permissions for ERPNext's own standard `Support Team` role, so Custom
DocPerm rows are added for this project's own `Customer Service Officer` role (the provisional
org chart's role for this, `ORG_SETUP.md` line 39) the same way -- via the standard Frappe
Custom DocPerm mechanism, never by editing issue.json's own permissions list.

Property Handover has no ERPNext equivalent, so it is a genuine new DocType. It lives in the
existing `Property` module (not a new one -- no module-name collision risk, same module Property
Unit/Unit Type already live in). It anchors on a *submitted* Sales Agreement (the existing
record of a confirmed sale: customer + unit + company + price) and tracks the standard,
well-understood real-estate handover workflow -- inspection, a snag/defects list, keys and
certificate issuance -- gated so a unit cannot be marked Handed Over while defects are still
open. That gate is generic, well-understood domain process knowledge (every property handover
anywhere works this way), not an invented company-specific policy, threshold or number.

Run via `bench --site <site> execute primeos.create_doctypes_phase6.run`.
"""

import frappe

from primeos.create_doctypes_phase3 import _make_doctype_in

PROPERTY_MODULE = "Property"


# ---------------------------------------------------------------------------
# Customer Service: ERPNext's own Issue doctype, extended (never a parallel DocType)
# ---------------------------------------------------------------------------


def create_issue_custom_field():
	if frappe.db.exists("Custom Field", {"dt": "Issue", "fieldname": "prime_property_unit"}):
		print("already exists: Custom Field Issue prime_property_unit")
		return
	frappe.get_doc(
		{
			"doctype": "Custom Field",
			"dt": "Issue",
			"fieldname": "prime_property_unit",
			"label": "Property Unit",
			"fieldtype": "Link",
			"options": "Property Unit",
			"insert_after": "project",
		}
	).insert(ignore_permissions=True)
	frappe.db.commit()
	print("created Custom Field: Issue prime_property_unit")


def grant_issue_custom_permissions():
	"""Issue's own shipped permissions are only `Support Team` (full) and `Projects User`
	(select only) -- neither is a role this project's org chart uses. setup_custom_perms()
	copies those standard rows into Custom DocPerm first (so they are preserved, not replaced),
	then this adds rows for `Customer Service Officer` (this ticket queue's real owner) and
	`System Manager` (this project's own convention: every DocType gets a System Manager row),
	exactly the same standard Frappe mechanism `frappe.permissions.add_permission()` uses.
	"""
	from frappe.core.doctype.doctype.doctype import validate_permissions_for_doctype
	from frappe.permissions import setup_custom_perms

	setup_custom_perms("Issue")

	to_create = {
		"Customer Service Officer": {
			"read": 1, "write": 1, "create": 1, "delete": 0, "report": 1, "export": 1,
			"print": 1, "email": 1, "share": 1,
		},
		"System Manager": {
			"read": 1, "write": 1, "create": 1, "delete": 1, "report": 1, "export": 1,
			"print": 1, "email": 1, "share": 1,
		},
	}
	created_any = False
	for role, flags in to_create.items():
		if frappe.db.exists("Custom DocPerm", {"parent": "Issue", "role": role, "permlevel": 0}):
			print("already exists: Custom DocPerm Issue", role)
			continue
		frappe.get_doc(
			{
				"doctype": "Custom DocPerm",
				"parent": "Issue",
				"parenttype": "DocType",
				"parentfield": "permissions",
				"role": role,
				"permlevel": 0,
				**flags,
			}
		).insert(ignore_permissions=True)
		print("created Custom DocPerm: Issue", role)
		created_any = True

	if created_any:
		validate_permissions_for_doctype("Issue")
		frappe.db.commit()


# ---------------------------------------------------------------------------
# Property Handover: new DocType (no ERPNext equivalent exists)
# ---------------------------------------------------------------------------


def create_property_handover_defect():
	return _make_doctype_in(
		PROPERTY_MODULE,
		"Property Handover Defect",
		istable=1,
		fields=[
			{
				"fieldname": "description",
				"label": "Defect",
				"fieldtype": "Small Text",
				"reqd": 1,
				"in_list_view": 1,
				"columns": 4,
			},
			{
				"fieldname": "severity",
				"label": "Severity",
				"fieldtype": "Select",
				"options": "Minor\nMajor",
				"default": "Minor",
				"in_list_view": 1,
				"columns": 2,
			},
			{
				"fieldname": "status",
				"label": "Status",
				"fieldtype": "Select",
				"options": "Open\nRectified",
				"default": "Open",
				"in_list_view": 1,
				"columns": 2,
			},
			{
				"fieldname": "rectified_date",
				"label": "Rectified On",
				"fieldtype": "Date",
				"in_list_view": 1,
				"columns": 2,
			},
		],
	)


def create_property_handover():
	return _make_doctype_in(
		PROPERTY_MODULE,
		"Property Handover",
		autoname="format:PH-{YYYY}-{#####}",
		fields=[
			{
				"fieldname": "sales_agreement",
				"label": "Sales Agreement",
				"fieldtype": "Link",
				"options": "Sales Agreement",
				"reqd": 1,
				"in_list_view": 1,
				"description": "Must be a submitted Sales Agreement -- a unit is not handed over until its sale is confirmed.",
			},
			{
				"fieldname": "property_unit",
				"label": "Property Unit",
				"fieldtype": "Link",
				"options": "Property Unit",
				"read_only": 1,
				"fetch_from": "sales_agreement.property_unit",
				"in_list_view": 1,
			},
			{
				"fieldname": "customer",
				"label": "Customer",
				"fieldtype": "Link",
				"options": "Customer",
				"read_only": 1,
				"fetch_from": "sales_agreement.customer",
				"in_list_view": 1,
			},
			{
				"fieldname": "company",
				"label": "Company",
				"fieldtype": "Link",
				"options": "Company",
				"read_only": 1,
				"fetch_from": "sales_agreement.company",
			},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{
				"fieldname": "status",
				"label": "Status",
				"fieldtype": "Select",
				"options": "Scheduled\nInspection Completed\nDefects Pending\nReady for Handover\nHanded Over\nOn Hold",
				"default": "Scheduled",
				"in_list_view": 1,
			},
			{"fieldname": "scheduled_date", "label": "Scheduled Date", "fieldtype": "Date"},
			{"fieldname": "inspection_date", "label": "Inspection Date", "fieldtype": "Date"},
			{"fieldname": "handover_date", "label": "Handover Date", "fieldtype": "Date"},
			{"fieldname": "section_break_1", "fieldtype": "Section Break", "label": "Defects / Snag List"},
			{
				"fieldname": "defects",
				"label": "Defects",
				"fieldtype": "Table",
				"options": "Property Handover Defect",
			},
			{"fieldname": "section_break_2", "fieldtype": "Section Break", "label": "Keys & Certificate"},
			{"fieldname": "keys_issued", "label": "Keys Issued", "fieldtype": "Check"},
			{
				"fieldname": "handover_certificate_number",
				"label": "Handover Certificate #",
				"fieldtype": "Data",
			},
			{"fieldname": "column_break_2", "fieldtype": "Column Break"},
			{"fieldname": "remarks", "label": "Remarks", "fieldtype": "Small Text"},
		],
		permissions=[
			{
				"role": "System Manager", "read": 1, "write": 1, "create": 1, "delete": 1,
				"report": 1, "export": 1, "print": 1, "email": 1, "share": 1,
			},
			{
				"role": "Project Manager", "read": 1, "write": 1, "create": 1, "delete": 0,
				"report": 1, "export": 1, "print": 1, "email": 1, "share": 1,
			},
			{
				"role": "Customer Service Officer", "read": 1, "write": 0, "create": 0, "delete": 0,
				"report": 1, "export": 1, "print": 1, "email": 1, "share": 0,
			},
			{
				"role": "Sales Manager", "read": 1, "write": 0, "create": 0, "delete": 0,
				"report": 1, "export": 1, "print": 1, "email": 1, "share": 0,
			},
		],
	)


def add_handed_over_unit_status():
	"""Property Unit's own status Select (Available/Reserved/Sold) gets a 4th option so
	inventory reporting can distinguish sold-but-not-yet-handed-over from handed-over units.
	primeos's own DocType, so this edits the DocType document directly -- unlike Issue above,
	there is no "never edit the source" restriction here."""
	doc = frappe.get_doc("DocType", "Property Unit")
	status_field = next(f for f in doc.fields if f.fieldname == "status")
	if "Handed Over" in (status_field.options or "").split("\n"):
		print("Property Unit.status already has Handed Over")
		return
	status_field.options = status_field.options.rstrip("\n") + "\nHanded Over"
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	print("added Handed Over to Property Unit.status")


def run():
	create_issue_custom_field()
	grant_issue_custom_permissions()

	create_property_handover_defect()
	create_property_handover()
	add_handed_over_unit_status()
