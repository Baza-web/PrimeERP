"""Phase 4 — Construction & Procurement (IMPLEMENTATION_ROADMAP.md, ARCHITECTURE.md §4;
DATABASE_ARCHITECTURE.md §4, §5; BRD.md item 13).

Run via `bench --site <site> execute primeos.create_doctypes_phase4.run`.

Two new modules, both checked against ERPNext's own modules.txt before use (per the Phase 2
"Projects" collision incident — see ARCHITECTURE.md): "Construction" and "Engineering" collide
with nothing in ERPNext's or Frappe's own module lists.

- "Construction" owns Construction Milestone and Site Progress Report — both brand-new,
  real-estate-specific doctypes ERPNext has no equivalent for.
- "Engineering" owns BOQ (Bill of Quantities) and its BOQ Item Row child table.

Procurement and Inventory are **not** new modules — per ARCHITECTURE.md §4/DATABASE_ARCHITECTURE.md
§4, these map to ERPNext's own Purchase Order/Receipt/Invoice/RFQ/Supplier/Warehouse/Stock Entry.
Purchase Order already ships a native `project` Link field (ERPNext core — confirmed by
inspecting purchase_order.json before adding anything, per the Phase 2 lesson of checking before
creating), so site material purchases are already scoped to a project out of the box; only
Warehouse needed a `project` Custom Field added, so a project's own site store can be scoped the
same way. `is_contractor`/`trade`/`license_no` Custom Fields on Supplier: a construction
contractor is, for payment/invoicing purposes, an ERPNext Supplier, not a duplicate master doctype.

This also closes the gap Phase 3 flagged and left open (DATABASE_ARCHITECTURE.md §4/§5, BRD.md
item 13): "Construction Milestone" has been a valid `due_date_basis` option on Payment Plan
Installment Row since Phase 3, but `resolve_installment_due_date()` always returned None for it,
since no milestone data model existed yet. A new `milestone` Link field on Payment Plan
Installment Row, plus the resolution logic in `payment_plan_utils.py`, close that gap for real.
"""

import frappe

from primeos.create_doctypes import _make_doctype

CONSTRUCTION_MODULE = "Construction"
ENGINEERING_MODULE = "Engineering"

SYSTEM_MANAGER_PERM = {
	"role": "System Manager",
	"read": 1,
	"write": 1,
	"create": 1,
	"delete": 1,
	"report": 1,
	"export": 1,
}


def create_module_defs():
	for module_name in (CONSTRUCTION_MODULE, ENGINEERING_MODULE):
		if frappe.db.exists("Module Def", module_name):
			print("already exists: Module Def", module_name)
			continue
		frappe.get_doc({"doctype": "Module Def", "module_name": module_name, "app_name": "primeos"}).insert(
			ignore_permissions=True
		)
		print("created Module Def:", module_name)
	frappe.db.commit()


# ---------------------------------------------------------------------------
# Construction module
# ---------------------------------------------------------------------------


def create_construction_milestone():
	return _make_doctype(
		"Construction Milestone",
		autoname="format:CM-{#####}",
		title_field="milestone_name",
		fields=[
			{"fieldname": "project", "label": "Project", "fieldtype": "Link", "options": "Project",
			 "reqd": 1, "in_list_view": 1, "in_standard_filter": 1},
			{"fieldname": "milestone_name", "label": "Milestone", "fieldtype": "Data", "reqd": 1,
			 "in_list_view": 1},
			{"fieldname": "sequence", "label": "Sequence", "fieldtype": "Int", "reqd": 1,
			 "in_list_view": 1,
			 "description": "Order within the project's milestone timeline (1, 2, 3, ...)."},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{"fieldname": "status", "label": "Status", "fieldtype": "Select",
			 "options": "Pending\nIn Progress\nCompleted\nDelayed", "default": "Pending",
			 "in_list_view": 1, "in_standard_filter": 1},
			{"fieldname": "percent_complete", "label": "% Complete", "fieldtype": "Percent"},
			{"fieldname": "section_break_1", "fieldtype": "Section Break"},
			{"fieldname": "target_date", "label": "Target Date", "fieldtype": "Date", "in_list_view": 1},
			{"fieldname": "column_break_2", "fieldtype": "Column Break"},
			{"fieldname": "actual_completion_date", "label": "Actual Completion Date", "fieldtype": "Date"},
			{"fieldname": "notes", "label": "Notes", "fieldtype": "Small Text"},
		],
		permissions=[
			SYSTEM_MANAGER_PERM,
			{"role": "Project Manager", "read": 1, "write": 1, "create": 1, "report": 1},
		],
		extra={"module": CONSTRUCTION_MODULE},
	)


def create_site_progress_report():
	return _make_doctype(
		"Site Progress Report",
		autoname="format:SPR-{#####}",
		fields=[
			{"fieldname": "project", "label": "Project", "fieldtype": "Link", "options": "Project",
			 "reqd": 1, "in_list_view": 1, "in_standard_filter": 1},
			{"fieldname": "report_date", "label": "Report Date", "fieldtype": "Date", "reqd": 1,
			 "default": "Today", "in_list_view": 1},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{"fieldname": "overall_percent_complete", "label": "Overall % Complete", "fieldtype": "Percent",
			 "in_list_view": 1},
			{"fieldname": "submitted_by", "label": "Submitted By", "fieldtype": "Link", "options": "User",
			 "default": "__user", "read_only": 1},
			{"fieldname": "section_break_1", "fieldtype": "Section Break"},
			{"fieldname": "narrative", "label": "Narrative", "fieldtype": "Text"},
		],
		permissions=[
			SYSTEM_MANAGER_PERM,
			{"role": "Project Manager", "read": 1, "write": 1, "create": 1, "report": 1},
		],
		extra={"module": CONSTRUCTION_MODULE},
	)


# ---------------------------------------------------------------------------
# Engineering module
# ---------------------------------------------------------------------------


def create_boq_item_row():
	return _make_doctype(
		"BOQ Item Row",
		istable=1,
		fields=[
			{"fieldname": "category", "label": "Category", "fieldtype": "Data", "in_list_view": 1, "columns": 2},
			{"fieldname": "description", "label": "Description", "fieldtype": "Data", "reqd": 1,
			 "in_list_view": 1, "columns": 3},
			{"fieldname": "uom", "label": "UOM", "fieldtype": "Data", "in_list_view": 1, "columns": 1},
			{"fieldname": "quantity", "label": "Quantity", "fieldtype": "Float", "reqd": 1,
			 "in_list_view": 1, "columns": 1},
			{"fieldname": "rate", "label": "Rate", "fieldtype": "Currency", "reqd": 1,
			 "in_list_view": 1, "columns": 1},
			{"fieldname": "amount", "label": "Amount", "fieldtype": "Currency", "read_only": 1,
			 "in_list_view": 1, "columns": 2},
		],
		extra={"module": ENGINEERING_MODULE},
	)


def create_boq():
	return _make_doctype(
		"BOQ",
		autoname="format:BOQ-{#####}",
		fields=[
			{"fieldname": "project", "label": "Project", "fieldtype": "Link", "options": "Project",
			 "reqd": 1, "in_list_view": 1, "in_standard_filter": 1},
			{"fieldname": "company", "label": "Company", "fieldtype": "Link", "options": "Company",
			 "read_only": 1, "in_list_view": 1},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{"fieldname": "status", "label": "Status", "fieldtype": "Select",
			 "options": "Draft\nApproved", "default": "Draft", "read_only": 1, "in_list_view": 1,
			 "in_standard_filter": 1},
			{"fieldname": "total_amount", "label": "Total Amount", "fieldtype": "Currency",
			 "read_only": 1, "in_list_view": 1},
			{"fieldname": "section_break_1", "fieldtype": "Section Break"},
			{"fieldname": "items", "label": "Items", "fieldtype": "Table", "options": "BOQ Item Row"},
			{"fieldname": "section_break_2", "fieldtype": "Section Break"},
			{"fieldname": "approved_by", "label": "Approved By", "fieldtype": "Link", "options": "User",
			 "read_only": 1},
			{"fieldname": "column_break_2", "fieldtype": "Column Break"},
			{"fieldname": "approved_on", "label": "Approved On", "fieldtype": "Datetime", "read_only": 1},
		],
		permissions=[
			SYSTEM_MANAGER_PERM,
			{"role": "Project Manager", "read": 1, "write": 1, "create": 1, "report": 1},
		],
		extra={"module": ENGINEERING_MODULE},
	)


# ---------------------------------------------------------------------------
# Payment Plan Installment Row: milestone wiring (closes the Phase 3 gap)
# ---------------------------------------------------------------------------


def add_installment_row_milestone_field():
	doc = frappe.get_doc("DocType", "Payment Plan Installment Row")
	existing = {f.fieldname for f in doc.fields}
	if "milestone" in existing:
		print("Payment Plan Installment Row already has milestone")
		return
	doc.append("fields", {
		"fieldname": "milestone",
		"label": "Construction Milestone",
		"fieldtype": "Link",
		"options": "Construction Milestone",
		"insert_after": "due_date_basis",
		"description": "Required when Due Date Basis is \"Construction Milestone\" — the due date "
		"is then resolved from this milestone's actual completion date (or target date, if not "
		"yet complete) instead of a calendar-month offset.",
	})
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	print("added milestone field to Payment Plan Installment Row")


# ---------------------------------------------------------------------------
# Procurement / Inventory: extend ERPNext, never duplicate (ARCHITECTURE.md §4)
# ---------------------------------------------------------------------------


def add_supplier_contractor_fields():
	fields = [
		{"dt": "Supplier", "fieldname": "is_contractor", "label": "Is Contractor",
		 "fieldtype": "Check", "insert_after": "is_transporter",
		 "description": "A construction contractor is a Supplier for payment/invoicing purposes — "
		 "this flags it rather than duplicating a parallel Contractor master."},
		{"dt": "Supplier", "fieldname": "trade", "label": "Trade",
		 "fieldtype": "Select",
		 "options": "\nMain Contractor\nCivil\nMEP\nElectrical\nPlumbing\nFinishing\nOther",
		 "insert_after": "is_contractor", "depends_on": "eval:doc.is_contractor"},
		{"dt": "Supplier", "fieldname": "license_no", "label": "Contractor License No",
		 "fieldtype": "Data", "insert_after": "trade", "depends_on": "eval:doc.is_contractor"},
	]
	for f in fields:
		if frappe.db.exists("Custom Field", {"dt": f["dt"], "fieldname": f["fieldname"]}):
			print("already exists: Custom Field", f["dt"], f["fieldname"])
			continue
		frappe.get_doc({"doctype": "Custom Field", **f}).insert(ignore_permissions=True)
		print("created Custom Field:", f["dt"], f["fieldname"])
	frappe.db.commit()


def add_project_linkage_fields():
	# Purchase Order already ships a native `project` Link field (ERPNext core, confirmed by
	# inspecting purchase_order.json) — no Custom Field needed there; a site material purchase can
	# already be scoped to a project out of the box. Only Warehouse needs one added.
	fields = [
		{"dt": "Warehouse", "fieldname": "project", "label": "Project", "fieldtype": "Link",
		 "options": "Project", "insert_after": "company",
		 "description": "Set for a project's own site store/warehouse."},
	]
	for f in fields:
		if frappe.db.exists("Custom Field", {"dt": f["dt"], "fieldname": f["fieldname"]}):
			print("already exists: Custom Field", f["dt"], f["fieldname"])
			continue
		frappe.get_doc({"doctype": "Custom Field", **f}).insert(ignore_permissions=True)
		print("created Custom Field:", f["dt"], f["fieldname"])
	frappe.db.commit()


def run():
	create_module_defs()
	create_construction_milestone()
	create_site_progress_report()
	create_boq_item_row()
	create_boq()
	add_installment_row_milestone_field()
	add_supplier_contractor_fields()
	add_project_linkage_fields()
	print(
		"DONE. Construction/Engineering DocTypes:",
		frappe.get_all("DocType", filters={"module": ["in", [CONSTRUCTION_MODULE, ENGINEERING_MODULE]]}, pluck="name"),
	)
