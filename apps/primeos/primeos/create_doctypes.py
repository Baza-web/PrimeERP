"""Phase 1 — first real primeos DocTypes (IMPLEMENTATION_ROADMAP.md, DATABASE_ARCHITECTURE.md §4, §9).

Run via `bench --site <site> execute primeos.create_doctypes.run`.
Creating a DocType document (not Customize Form) is how new DocTypes are normally added in code;
with developer_mode=1 Frappe exports the .json/.py files into this app automatically on insert.
"""

import frappe

MODULE = "Prime OS"

# Frappe's DocPerm doctype defaults every unlisted flag (delete, email, print, share, export) to 1 —
# so a role dict that only sets read/write/create/report still ends up with delete=1 unless delete
# is explicitly set to 0. Financial/sales records here follow DATABASE_ARCHITECTURE.md §1's
# "never delete, cancel/reverse instead" rule, so every non-System-Manager role below sets delete: 0
# explicitly rather than relying on omission.


def _make_doctype(name, fields, permissions=None, istable=0, autoname=None, title_field=None, extra=None):
	if frappe.db.exists("DocType", name):
		print("already exists:", name)
		return frappe.get_doc("DocType", name)

	doc_dict = {
		"doctype": "DocType",
		"name": name,
		"module": MODULE,
		"custom": 0,
		"istable": istable,
		"fields": fields,
		"permissions": permissions
		or [
			{
				"role": "System Manager",
				"read": 1,
				"write": 1,
				"create": 1,
				"delete": 1,
				"report": 1,
				"export": 1,
			}
		],
	}
	if autoname:
		doc_dict["autoname"] = autoname
	if title_field:
		doc_dict["title_field"] = title_field
	if extra:
		doc_dict.update(extra)

	doc = frappe.get_doc(doc_dict)
	doc.insert(ignore_permissions=True)
	frappe.db.commit()
	print("created DocType:", name)
	return doc


def create_payment_plan_installment_row():
	return _make_doctype(
		"Payment Plan Installment Row",
		istable=1,
		fields=[
			{
				"fieldname": "installment_no",
				"label": "Installment #",
				"fieldtype": "Int",
				"reqd": 1,
				"in_list_view": 1,
				"columns": 1,
			},
			{
				"fieldname": "period_label",
				"label": "Period",
				"fieldtype": "Data",
				"reqd": 1,
				"in_list_view": 1,
				"description": 'e.g. "Month 1", "On agreement signing"',
				"columns": 2,
			},
			{
				"fieldname": "percent_of_price",
				"label": "% of Price",
				"fieldtype": "Percent",
				"reqd": 1,
				"in_list_view": 1,
				"columns": 2,
			},
			{
				"fieldname": "due_date_basis",
				"label": "Due Date Basis",
				"fieldtype": "Select",
				"options": "Calendar Month from Agreement Date\nConstruction Milestone",
				"default": "Calendar Month from Agreement Date",
				"description": "DATABASE_ARCHITECTURE.md §4: which basis is the project default is still open (BRD.md item 13).",
				"in_list_view": 1,
				"columns": 2,
			},
		],
	)


def create_payment_plan_template():
	return _make_doctype(
		"Payment Plan Template",
		autoname="field:template_name",
		title_field="template_name",
		fields=[
			{
				"fieldname": "template_name",
				"label": "Template Name",
				"fieldtype": "Data",
				"reqd": 1,
				"unique": 1,
				"in_list_view": 1,
			},
			{
				"fieldname": "project",
				"label": "Project",
				"fieldtype": "Link",
				"options": "Project",
				"description": "Leave blank for a group-wide default template; set to scope it to one project.",
				"in_list_view": 1,
			},
			{
				"fieldname": "is_default",
				"label": "Is Default",
				"fieldtype": "Check",
				"default": "0",
				"in_list_view": 1,
			},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{
				"fieldname": "installments",
				"label": "Installments",
				"fieldtype": "Table",
				"options": "Payment Plan Installment Row",
				"reqd": 1,
			},
		],
		permissions=[
			{
				"role": "System Manager",
				"read": 1,
				"write": 1,
				"create": 1,
				"delete": 1,
				"report": 1,
				"export": 1,
			},
			{"role": "Sales Manager", "read": 1, "write": 1, "create": 1, "report": 1, "delete": 0},
		],
	)


def create_property_unit():
	"""Minimal Phase-1 stand-in: just enough for Sale Payment Plan to link a real unit.
	The full Property module (unit types, discount override, plans, client view —
	DATABASE_ARCHITECTURE.md §9) is Phase 3 per the build order; this is pulled forward
	only as far as Payment Plans needs it, not the full module.
	"""
	return _make_doctype(
		"Property Unit",
		autoname="field:unit_code",
		title_field="unit_code",
		fields=[
			{
				"fieldname": "unit_code",
				"label": "Unit Code",
				"fieldtype": "Data",
				"reqd": 1,
				"unique": 1,
				"in_list_view": 1,
				"description": 'e.g. "A-12"',
			},
			{
				"fieldname": "project",
				"label": "Project",
				"fieldtype": "Link",
				"options": "Project",
				"reqd": 1,
				"in_list_view": 1,
			},
			{
				"fieldname": "company",
				"label": "Company",
				"fieldtype": "Link",
				"options": "Company",
				"reqd": 1,
				"in_list_view": 1,
			},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{
				"fieldname": "unit_type",
				"label": "Unit Type",
				"fieldtype": "Data",
				"description": "Plain text for now — becomes a Link to a Unit Type child/doctype once the Project Plans module (§9) is built in Phase 3.",
			},
			{"fieldname": "size_sqft", "label": "Size (sqft)", "fieldtype": "Float"},
			{
				"fieldname": "status",
				"label": "Status",
				"fieldtype": "Select",
				"options": "Available\nReserved\nSold",
				"default": "Available",
				"in_list_view": 1,
			},
			{"fieldname": "section_break_1", "fieldtype": "Section Break"},
			{"fieldname": "list_price", "label": "List Price", "fieldtype": "Currency"},
		],
		permissions=[
			{
				"role": "System Manager",
				"read": 1,
				"write": 1,
				"create": 1,
				"delete": 1,
				"report": 1,
				"export": 1,
			},
			{"role": "Sales Manager", "read": 1, "write": 1, "create": 1, "report": 1, "delete": 0},
		],
	)


def create_sale_payment_plan():
	return _make_doctype(
		"Sale Payment Plan",
		autoname="format:SPP-{YYYY}-{#####}",
		title_field="customer",
		fields=[
			{
				"fieldname": "customer",
				"label": "Customer",
				"fieldtype": "Link",
				"options": "Customer",
				"reqd": 1,
				"in_list_view": 1,
			},
			{
				"fieldname": "property_unit",
				"label": "Property Unit",
				"fieldtype": "Link",
				"options": "Property Unit",
				"reqd": 1,
				"in_list_view": 1,
			},
			{
				"fieldname": "company",
				"label": "Company",
				"fieldtype": "Link",
				"options": "Company",
				"reqd": 1,
				"fetch_from": "property_unit.company",
				"in_list_view": 1,
			},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{
				"fieldname": "template",
				"label": "Based On Template",
				"fieldtype": "Link",
				"options": "Payment Plan Template",
				"description": "Pick a template, then use \"Copy From Template\" to populate the rows below — they're then freely editable for this one customer (BRD.md item 13).",
			},
			{"fieldname": "total_price", "label": "Total Price", "fieldtype": "Currency", "reqd": 1},
			{"fieldname": "section_break_1", "fieldtype": "Section Break", "label": "Installments"},
			{
				"fieldname": "installments",
				"label": "Installments",
				"fieldtype": "Table",
				"options": "Payment Plan Installment Row",
				"reqd": 1,
			},
		],
		permissions=[
			{
				"role": "System Manager",
				"read": 1,
				"write": 1,
				"create": 1,
				"delete": 1,
				"report": 1,
				"export": 1,
			},
			{"role": "Sales Manager", "read": 1, "write": 1, "create": 1, "report": 1, "delete": 0},
			{"role": "Sales Executive", "read": 1, "write": 1, "create": 1, "delete": 0},
		],
	)


def fix_existing_permissions():
	"""One-off repair for DocTypes already inserted before `delete: 0` was added explicitly above
	(Frappe's DocPerm defaults any unlisted flag, including delete, to 1)."""
	fixes = {
		"Payment Plan Template": ["Sales Manager"],
		"Property Unit": ["Sales Manager"],
		"Sale Payment Plan": ["Sales Manager", "Sales Executive"],
	}
	for doctype, roles in fixes.items():
		doc = frappe.get_doc("DocType", doctype)
		changed = False
		for perm in doc.permissions:
			if perm.role in roles and perm.delete:
				perm.delete = 0
				changed = True
		if changed:
			doc.save()
			print("fixed delete=0 for", doctype, roles)
		else:
			print("no change needed for", doctype)
	frappe.db.commit()


def run():
	create_payment_plan_installment_row()
	create_payment_plan_template()
	create_property_unit()
	create_sale_payment_plan()
	print("DONE. DocTypes now present:", frappe.get_all("DocType", filters={"module": MODULE}, pluck="name"))
