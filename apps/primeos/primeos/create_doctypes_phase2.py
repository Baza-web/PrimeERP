"""Phase 2 — Land & Project Management (IMPLEMENTATION_ROADMAP.md, ARCHITECTURE.md §4).

Run via `bench --site <site> execute primeos.create_doctypes_phase2.run`.

Land Parcel / Landowner live in a new "Land" module (ARCHITECTURE.md's documented per-domain
module split — Phase 1 used one shared "Prime OS" module for speed; Phase 2 begins following the
originally-planned split). Project Budget Line stays in the existing "Prime OS" module rather than
a new "Projects" module: a module named "Projects" collides with ERPNext's own built-in "Projects"
module (Project/Task/Timesheet/...) and briefly caused `bench migrate` to delete those doctypes as
"orphaned" during this phase's own development — recovered with no data loss, but the name is now
avoided for good (see ARCHITECTURE.md).
"""

import frappe

from primeos.create_doctypes import _make_doctype

LAND_MODULE = "Land"
PRIME_OS_MODULE = "Prime OS"

SYSTEM_MANAGER_PERM = {
	"role": "System Manager",
	"read": 1,
	"write": 1,
	"create": 1,
	"delete": 1,
	"report": 1,
	"export": 1,
}


def create_land_module_def():
	"""Frappe's migrate only re-syncs a Module Def for a module that already has at least one
	doctype folder with content; a brand-new, still-empty module (like "Land" here, before its
	first doctype exists) needs its Module Def inserted explicitly first."""
	if frappe.db.exists("Module Def", LAND_MODULE):
		print("already exists: Module Def", LAND_MODULE)
		return
	frappe.get_doc({"doctype": "Module Def", "module_name": LAND_MODULE, "app_name": "primeos"}).insert(
		ignore_permissions=True
	)
	frappe.db.commit()
	print("created Module Def:", LAND_MODULE)


def create_land_manager_role():
	if frappe.db.exists("Role", "Land Manager"):
		print("already exists: Role Land Manager")
		return
	frappe.get_doc({"doctype": "Role", "role_name": "Land Manager"}).insert(ignore_permissions=True)
	frappe.db.commit()
	print("created Role: Land Manager")


def create_landowner():
	return _make_doctype(
		"Landowner",
		autoname="field:owner_name",
		title_field="owner_name",
		fields=[
			{
				"fieldname": "owner_name",
				"label": "Owner Name",
				"fieldtype": "Data",
				"reqd": 1,
				"unique": 1,
				"in_list_view": 1,
			},
			{
				"fieldname": "owner_type",
				"label": "Owner Type",
				"fieldtype": "Select",
				"options": "Individual\nCompany",
				"default": "Individual",
				"in_list_view": 1,
			},
			{
				"fieldname": "nic_or_reg_no",
				"label": "NIC / Company Reg No",
				"fieldtype": "Data",
				"in_list_view": 1,
			},
			{"fieldname": "company", "label": "Dealing Company", "fieldtype": "Link", "options": "Company", "reqd": 1, "in_list_view": 1},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{"fieldname": "phone", "label": "Phone", "fieldtype": "Data"},
			{"fieldname": "email", "label": "Email", "fieldtype": "Data"},
			{"fieldname": "address", "label": "Address", "fieldtype": "Small Text"},
		],
		permissions=[
			SYSTEM_MANAGER_PERM,
			{"role": "Land Manager", "read": 1, "write": 1, "create": 1, "report": 1, "delete": 0},
			{"role": "Group Chief Executive Officer", "read": 1, "report": 1, "delete": 0},
		],
		extra={"module": LAND_MODULE},
	)


def create_land_parcel_owner_row():
	return _make_doctype(
		"Land Parcel Owner Row",
		istable=1,
		fields=[
			{
				"fieldname": "landowner",
				"label": "Landowner",
				"fieldtype": "Link",
				"options": "Landowner",
				"reqd": 1,
				"in_list_view": 1,
				"columns": 2,
			},
			{
				"fieldname": "share_percent",
				"label": "Ownership Share %",
				"fieldtype": "Percent",
				"reqd": 1,
				"in_list_view": 1,
				"columns": 1,
			},
		],
		extra={"module": LAND_MODULE},
	)


def create_land_due_diligence_item():
	return _make_doctype(
		"Land Due Diligence Item",
		istable=1,
		fields=[
			{
				"fieldname": "item",
				"label": "Item",
				"fieldtype": "Data",
				"reqd": 1,
				"in_list_view": 1,
				"description": 'e.g. "Title Search", "Survey Plan", "Encumbrance Certificate"',
				"columns": 3,
			},
			{
				"fieldname": "status",
				"label": "Status",
				"fieldtype": "Select",
				"options": "Pending\nIn Progress\nCleared\nIssue Found",
				"default": "Pending",
				"in_list_view": 1,
				"columns": 2,
			},
			{
				"fieldname": "assigned_to",
				"label": "Assigned To",
				"fieldtype": "Link",
				"options": "User",
				"in_list_view": 1,
				"columns": 2,
			},
			{
				"fieldname": "target_date",
				"label": "Target Date",
				"fieldtype": "Date",
				"in_list_view": 1,
				"columns": 2,
			},
			{"fieldname": "remarks", "label": "Remarks", "fieldtype": "Small Text"},
		],
		extra={"module": LAND_MODULE},
	)


def create_land_parcel():
	return _make_doctype(
		"Land Parcel",
		autoname="format:LP-{YYYY}-{#####}",
		title_field="parcel_name",
		fields=[
			{
				"fieldname": "parcel_name",
				"label": "Parcel Name",
				"fieldtype": "Data",
				"reqd": 1,
				"in_list_view": 1,
				"description": 'e.g. "Lotus Grove Extension — Kandy"',
			},
			{"fieldname": "company", "label": "Company", "fieldtype": "Link", "options": "Company", "reqd": 1, "in_list_view": 1},
			{
				"fieldname": "status",
				"label": "Status",
				"fieldtype": "Select",
				"options": "Prospecting\nDue Diligence\nNegotiation\nAgreement Signed\nAcquired\nRejected",
				"default": "Prospecting",
				"in_list_view": 1,
			},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{"fieldname": "location", "label": "Location", "fieldtype": "Data"},
			{"fieldname": "extent_perches", "label": "Extent (Perches)", "fieldtype": "Float"},
			{"fieldname": "asking_price", "label": "Asking Price", "fieldtype": "Currency"},
			{"fieldname": "section_break_owners", "fieldtype": "Section Break", "label": "Ownership"},
			{
				"fieldname": "owners",
				"label": "Landowner(s)",
				"fieldtype": "Table",
				"options": "Land Parcel Owner Row",
				"reqd": 1,
				"description": "Ownership shares must sum to 100%.",
			},
			{"fieldname": "section_break_dd", "fieldtype": "Section Break", "label": "Due Diligence"},
			{
				"fieldname": "due_diligence",
				"label": "Due Diligence Checklist",
				"fieldtype": "Table",
				"options": "Land Due Diligence Item",
			},
			{"fieldname": "section_break_acq", "fieldtype": "Section Break", "label": "Acquisition"},
			{
				"fieldname": "acquisition_price",
				"label": "Acquisition Price",
				"fieldtype": "Currency",
				"description": "Required once Status is set to Acquired.",
			},
			{"fieldname": "deed_reference", "label": "Deed Reference", "fieldtype": "Data"},
			{"fieldname": "acquisition_date", "label": "Acquisition Date", "fieldtype": "Date"},
			{"fieldname": "column_break_2", "fieldtype": "Column Break"},
			{
				"fieldname": "linked_project",
				"label": "Linked Project",
				"fieldtype": "Link",
				"options": "Project",
				"read_only": 1,
				"description": "Set automatically by the \"Create Project\" action once this parcel is Acquired.",
			},
			{"fieldname": "section_break_remarks", "fieldtype": "Section Break"},
			{"fieldname": "remarks", "label": "Remarks", "fieldtype": "Small Text"},
		],
		permissions=[
			SYSTEM_MANAGER_PERM,
			{"role": "Land Manager", "read": 1, "write": 1, "create": 1, "report": 1, "delete": 0},
			{"role": "Project Manager", "read": 1, "report": 1, "delete": 0},
			{"role": "Group Chief Executive Officer", "read": 1, "report": 1, "delete": 0},
			{"role": "Finance Manager", "read": 1, "report": 1, "delete": 0},
			{"role": "Group Chief Financial Officer", "read": 1, "report": 1, "delete": 0},
		],
		extra={"module": LAND_MODULE},
	)


def create_project_budget_line():
	return _make_doctype(
		"Project Budget Line",
		istable=1,
		fields=[
			{
				"fieldname": "category",
				"label": "Category",
				"fieldtype": "Select",
				"options": "Land\nConstruction\nMarketing\nProfessional Fees\nContingency\nOther",
				"reqd": 1,
				"in_list_view": 1,
				"columns": 2,
			},
			{
				"fieldname": "description",
				"label": "Description",
				"fieldtype": "Data",
				"in_list_view": 1,
				"columns": 3,
			},
			{
				"fieldname": "budgeted_amount",
				"label": "Budgeted Amount",
				"fieldtype": "Currency",
				"reqd": 1,
				"in_list_view": 1,
				"columns": 2,
			},
		],
		extra={"module": PRIME_OS_MODULE},
	)


def create_project_custom_fields():
	"""Extend ERPNext's core Project doctype rather than duplicating it (ARCHITECTURE.md §4:
	"extends ERPNext Project where sensible"). Custom Field is the standard, non-invasive Frappe
	mechanism for this — ERPNext's own project.json/.py is never edited."""
	fields = [
		{
			"dt": "Project",
			"fieldname": "land_parcel",
			"label": "Land Parcel",
			"fieldtype": "Link",
			"options": "Land Parcel",
			"insert_after": "project_name",
			"description": "Set if this project's land came through the Land Acquisition workflow.",
		},
		{
			"dt": "Project",
			"fieldname": "prime_budget_section",
			"label": "Budget & Approval",
			"fieldtype": "Section Break",
			"insert_after": "cost_center",
			"collapsible": 1,
		},
		{
			"dt": "Project",
			"fieldname": "budget_lines",
			"label": "Budget Lines",
			"fieldtype": "Table",
			"options": "Project Budget Line",
			"insert_after": "prime_budget_section",
		},
		{
			"dt": "Project",
			"fieldname": "total_budget",
			"label": "Total Budget",
			"fieldtype": "Currency",
			"read_only": 1,
			"insert_after": "budget_lines",
		},
		{
			"dt": "Project",
			"fieldname": "prime_budget_column_break",
			"fieldtype": "Column Break",
			"insert_after": "total_budget",
		},
		{
			"dt": "Project",
			"fieldname": "budget_status",
			"label": "Budget Status",
			"fieldtype": "Select",
			"options": "Draft\nSubmitted for Approval\nApproved\nRejected",
			"default": "Draft",
			"insert_after": "prime_budget_column_break",
			"in_list_view": 1,
		},
		{
			"dt": "Project",
			"fieldname": "budget_approved_by",
			"label": "Budget Approved By",
			"fieldtype": "Link",
			"options": "User",
			"read_only": 1,
			"insert_after": "budget_status",
		},
		{
			"dt": "Project",
			"fieldname": "budget_approved_on",
			"label": "Budget Approved On",
			"fieldtype": "Datetime",
			"read_only": 1,
			"insert_after": "budget_approved_by",
		},
		{
			"dt": "Project",
			"fieldname": "budget_remarks",
			"label": "Budget Remarks",
			"fieldtype": "Small Text",
			"insert_after": "budget_approved_on",
			"description": "Rejection reason, conditions, or other approval notes.",
		},
	]
	for f in fields:
		if frappe.db.exists("Custom Field", {"dt": "Project", "fieldname": f["fieldname"]}):
			print("already exists: Custom Field Project.", f["fieldname"])
			continue
		frappe.get_doc({"doctype": "Custom Field", **f}).insert(ignore_permissions=True)
		print("created Custom Field: Project.", f["fieldname"])
	frappe.db.commit()


def run():
	create_land_module_def()
	create_land_manager_role()
	create_landowner()
	create_land_parcel_owner_row()
	create_land_due_diligence_item()
	create_land_parcel()
	create_project_budget_line()
	create_project_custom_fields()
	print("DONE. Land module DocTypes:", frappe.get_all("DocType", filters={"module": LAND_MODULE}, pluck="name"))
	print("Project custom fields:", frappe.get_all("Custom Field", filters={"dt": "Project"}, pluck="fieldname"))
