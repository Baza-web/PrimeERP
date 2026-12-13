"""Phase 3 — Property & Sales (IMPLEMENTATION_ROADMAP.md, DATABASE_ARCHITECTURE.md §3, §8, §9; BRD.md items 4, 5, 13).

Run via `bench --site <site> execute primeos.create_doctypes_phase3.run`.

Two new modules, both checked against ERPNext's own modules.txt before use (per the
Phase 2 "Projects" collision incident — see ARCHITECTURE.md):
  - "Property"       (ERPNext has none of this name; owns Unit Type, Plan Document, Property Unit*)
  - "Sales Pipeline" (ERPNext has "Selling" and "CRM", not "Sales Pipeline" — distinct)

*Property Unit was created in Phase 1 inside the shared "Prime OS" module, as a deliberate
minimal stand-in (see create_doctypes.py's own docstring on it). This phase moves it into the
new "Property" module — a safe operation here (unlike the Phase 2 incident) because "Property"
is a brand-new primeos module name with no ERPNext doctype of that module to collide with.

Real-estate leads reuse ERPNext's own `Lead` doctype (CRM module) via Custom Fields rather than
a parallel `primeos` Lead doctype — consistent with DATABASE_ARCHITECTURE.md §2/§3's "single
master, no duplication" rule, same pattern already used for `Project`'s budget fields in Phase 2.
"""

import frappe

from primeos.create_doctypes import _make_doctype

PROPERTY_MODULE = "Property"
SALES_MODULE = "Sales Pipeline"


def create_property_module_def():
	if not frappe.db.exists("Module Def", {"module_name": PROPERTY_MODULE, "app_name": "primeos"}):
		frappe.get_doc({"doctype": "Module Def", "module_name": PROPERTY_MODULE, "app_name": "primeos"}).insert(
			ignore_permissions=True
		)
		frappe.db.commit()
		print("created Module Def:", PROPERTY_MODULE)
	else:
		print("Module Def already exists:", PROPERTY_MODULE)


def create_sales_module_def():
	if not frappe.db.exists("Module Def", {"module_name": SALES_MODULE, "app_name": "primeos"}):
		frappe.get_doc({"doctype": "Module Def", "module_name": SALES_MODULE, "app_name": "primeos"}).insert(
			ignore_permissions=True
		)
		frappe.db.commit()
		print("created Module Def:", SALES_MODULE)
	else:
		print("Module Def already exists:", SALES_MODULE)


# ---------------------------------------------------------------------------
# Property module
# ---------------------------------------------------------------------------


def create_plan_document():
	"""Child table: one row per uploaded plan document (master plan / floor plan / house plan),
	attachable to Project (via Custom Field) or Unit Type. DATABASE_ARCHITECTURE.md §9."""
	return _make_doctype_in(
		PROPERTY_MODULE,
		"Plan Document",
		istable=1,
		fields=[
			{
				"fieldname": "title",
				"label": "Title",
				"fieldtype": "Data",
				"reqd": 1,
				"in_list_view": 1,
				"description": 'e.g. "Master Site Plan", "Studio Floor Plan"',
			},
			{
				"fieldname": "attachment",
				"label": "File",
				"fieldtype": "Attach",
				"reqd": 1,
				"in_list_view": 1,
			},
			{
				"fieldname": "include_in_client_view",
				"label": "Include in Client View",
				"fieldtype": "Check",
				"default": "0",
				"in_list_view": 1,
				"description": "Internal-only drawings (e.g. structural/engineering plans) stay unchecked.",
			},
		],
	)


def create_unit_type():
	return _make_doctype_in(
		PROPERTY_MODULE,
		"Unit Type",
		autoname="format:UT-{#####}",
		title_field="type_name",
		fields=[
			{"fieldname": "type_name", "label": "Type Name", "fieldtype": "Data", "reqd": 1, "in_list_view": 1,
			 "description": 'e.g. "Studio", "2BR", "Marina Villa 3BR"'},
			{"fieldname": "project", "label": "Project", "fieldtype": "Link", "options": "Project", "reqd": 1,
			 "in_list_view": 1},
			{"fieldname": "kind", "label": "Kind", "fieldtype": "Select", "options": "Apartment\nHouse",
			 "reqd": 1, "in_list_view": 1,
			 "description": "Mixed-use projects keep apartment and house plans in separate galleries (DATABASE_ARCHITECTURE.md §9)."},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{"fieldname": "size_sqft", "label": "Size (sqft)", "fieldtype": "Float", "reqd": 1, "in_list_view": 1},
			{"fieldname": "bedrooms", "label": "Bedrooms", "fieldtype": "Int"},
			{"fieldname": "unit_count", "label": "Unit Count", "fieldtype": "Int", "reqd": 1,
			 "description": "How many physical units of this type exist in the project."},
			{"fieldname": "section_break_1", "fieldtype": "Section Break", "label": "Plan Documents"},
			{"fieldname": "plan_documents", "label": "Plan Documents", "fieldtype": "Table",
			 "options": "Plan Document"},
		],
		permissions=[
			_sm_full(),
			{"role": "Sales Manager", "read": 1, "write": 1, "create": 1, "report": 1, "delete": 0},
			{"role": "Project Manager", "read": 1, "write": 1, "create": 1, "report": 1, "delete": 0},
		],
	)


def create_discount_approval_threshold():
	"""BRD.md item 4: 'default policy = zero discount authority until thresholds are set.'
	No row for a role = that role cannot approve any discount > 0%. Adding a row is the
	business's own confirmation step, not something this code should assume."""
	return _make_doctype_in(
		PROPERTY_MODULE,
		"Discount Approval Threshold",
		autoname="field:role",
		title_field="role",
		fields=[
			{"fieldname": "role", "label": "Role", "fieldtype": "Link", "options": "Role", "reqd": 1,
			 "unique": 1, "in_list_view": 1},
			{"fieldname": "max_discount_percent", "label": "Max Discount %", "fieldtype": "Percent",
			 "reqd": 1, "in_list_view": 1},
		],
		permissions=[
			_sm_full(),
			{"role": "Group Chief Executive Officer", "read": 1, "write": 1, "create": 1, "report": 1, "delete": 0},
			{"role": "Group Chief Financial Officer", "read": 1, "write": 1, "create": 1, "report": 1, "delete": 0},
		],
	)


def migrate_property_unit_module():
	"""Move Phase 1's 'Property Unit' from the shared 'Prime OS' module into the new
	'Property' module. Safe: 'Property' is a brand-new primeos module name, not an existing
	ERPNext one — unlike the Phase 2 'Projects' collision, there is nothing to misattribute."""
	doc = frappe.get_doc("DocType", "Property Unit")
	if doc.module == PROPERTY_MODULE:
		print("Property Unit already in Property module")
		return
	doc.module = PROPERTY_MODULE
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	print("moved Property Unit -> Property module")


def convert_unit_type_field_to_link():
	"""Phase 1's Property Unit.unit_type was plain Data text (its own docstring flagged this as
	temporary). Now that Unit Type exists as a real doctype, convert the field to a Link."""
	doc = frappe.get_doc("DocType", "Property Unit")
	field = next(f for f in doc.fields if f.fieldname == "unit_type")
	if field.fieldtype == "Link" and field.options == "Unit Type":
		print("Property Unit.unit_type already a Link to Unit Type")
		return
	field.fieldtype = "Link"
	field.options = "Unit Type"
	field.description = None
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	print("converted Property Unit.unit_type to Link(Unit Type)")


def add_property_unit_fields():
	"""Phase 3 additions to Property Unit: it needs a real status machine with an atomic
	reservation guarantee (DATABASE_ARCHITECTURE.md §3) — status options gain 'On Hold' as a
	short pre-reservation step is not required by the spec, so we keep the original three states
	(Available/Reserved/Sold) and add booking/version-tracking fields used by reserve()/release()."""
	doc = frappe.get_doc("DocType", "Property Unit")
	existing = {f.fieldname for f in doc.fields}
	new_fields = [
		{"fieldname": "active_reservation", "label": "Active Reservation", "fieldtype": "Link",
		 "options": "Reservation", "read_only": 1,
		 "description": "Set only by Reservation's own insert/cancel flow — never edited directly."},
	]
	added = False
	for f in new_fields:
		if f["fieldname"] not in existing:
			doc.append("fields", f)
			added = True
	if added:
		doc.save(ignore_permissions=True)
		frappe.db.commit()
		print("added Phase 3 fields to Property Unit")
	else:
		print("Property Unit already has Phase 3 fields")


# ---------------------------------------------------------------------------
# Sales Pipeline module
# ---------------------------------------------------------------------------


def create_commission_tier_row():
	return _make_doctype_in(
		SALES_MODULE,
		"Commission Tier Row",
		istable=1,
		fields=[
			{"fieldname": "tier", "label": "Tier", "fieldtype": "Data", "reqd": 1, "in_list_view": 1,
			 "description": 'e.g. "Standard", "Top Performer"'},
			{"fieldname": "condition", "label": "Condition", "fieldtype": "Data", "in_list_view": 1,
			 "description": 'Free text for now, e.g. "First 5 units/month" — BRD.md item 4: exact rule engine still open.'},
			{"fieldname": "rate_percent", "label": "Rate %", "fieldtype": "Percent", "reqd": 1,
			 "in_list_view": 1},
		],
	)


def create_sales_agent():
	return _make_doctype_in(
		SALES_MODULE,
		"Sales Agent",
		autoname="format:SA-{#####}",
		title_field="agent_name",
		fields=[
			{"fieldname": "agent_name", "label": "Agent Name", "fieldtype": "Data", "reqd": 1,
			 "in_list_view": 1},
			{"fieldname": "agent_type", "label": "Agent Type", "fieldtype": "Select",
			 "options": "Internal Executive\nBroker\nChannel Partner", "reqd": 1, "in_list_view": 1},
			{"fieldname": "user", "label": "Linked User", "fieldtype": "Link", "options": "User",
			 "description": "Optional — external brokers/channel partners may have no login."},
			{"fieldname": "company", "label": "Company", "fieldtype": "Link", "options": "Company",
			 "reqd": 1, "in_list_view": 1},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{"fieldname": "project", "label": "Project", "fieldtype": "Link", "options": "Project"},
			{"fieldname": "reports_to", "label": "Reports To", "fieldtype": "Link",
			 "options": "Sales Agent"},
			{"fieldname": "join_date", "label": "Join Date", "fieldtype": "Date"},
			{"fieldname": "is_active", "label": "Is Active", "fieldtype": "Check", "default": "1",
			 "in_list_view": 1},
			{"fieldname": "section_break_1", "fieldtype": "Section Break", "label": "Commission Structure"},
			{"fieldname": "commission_structure", "label": "Commission Structure", "fieldtype": "Table",
			 "options": "Commission Tier Row",
			 "description": "Per-agent, not company-wide (BRD.md item 4) — e.g. 2%, 3%, 5% vary agent to agent."},
			{"fieldname": "contact_phone", "label": "Phone", "fieldtype": "Data"},
			{"fieldname": "contact_email", "label": "Email", "fieldtype": "Data"},
		],
		permissions=[
			_sm_full(),
			{"role": "Sales Manager", "read": 1, "write": 1, "create": 1, "report": 1, "delete": 0},
			{"role": "Sales Executive", "read": 1, "report": 1, "delete": 0},
		],
	)


def create_site_visit():
	return _make_doctype_in(
		SALES_MODULE,
		"Site Visit",
		autoname="format:SV-{YYYY}-{#####}",
		title_field="lead",
		fields=[
			{"fieldname": "lead", "label": "Lead", "fieldtype": "Link", "options": "Lead", "reqd": 1,
			 "in_list_view": 1},
			{"fieldname": "property_unit", "label": "Property Unit", "fieldtype": "Link",
			 "options": "Property Unit", "in_list_view": 1,
			 "description": "Optional — a visit can cover a project generally, not one specific unit."},
			{"fieldname": "project", "label": "Project", "fieldtype": "Link", "options": "Project",
			 "reqd": 1, "in_list_view": 1},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{"fieldname": "scheduled_on", "label": "Scheduled On", "fieldtype": "Datetime", "reqd": 1,
			 "in_list_view": 1},
			{"fieldname": "conducted_by", "label": "Conducted By", "fieldtype": "Link",
			 "options": "Sales Agent"},
			{"fieldname": "status", "label": "Status", "fieldtype": "Select",
			 "options": "Scheduled\nCompleted\nNo Show\nCancelled", "default": "Scheduled",
			 "in_list_view": 1},
			{"fieldname": "section_break_1", "fieldtype": "Section Break", "label": "Feedback"},
			{"fieldname": "feedback", "label": "Feedback", "fieldtype": "Small Text"},
		],
		permissions=[
			_sm_full(),
			{"role": "Sales Manager", "read": 1, "write": 1, "create": 1, "report": 1, "delete": 0},
			{"role": "Sales Executive", "read": 1, "write": 1, "create": 1, "delete": 0},
			{"role": "Team Leader", "read": 1, "write": 1, "create": 1, "report": 1, "delete": 0},
		],
	)


def create_property_quotation():
	return _make_doctype_in(
		SALES_MODULE,
		"Property Quotation",
		autoname="format:PQ-{YYYY}-{#####}",
		title_field="customer",
		fields=[
			{"fieldname": "customer", "label": "Customer", "fieldtype": "Link", "options": "Customer",
			 "reqd": 1, "in_list_view": 1},
			{"fieldname": "lead", "label": "Lead", "fieldtype": "Link", "options": "Lead"},
			{"fieldname": "property_unit", "label": "Property Unit", "fieldtype": "Link",
			 "options": "Property Unit", "reqd": 1, "in_list_view": 1},
			{"fieldname": "company", "label": "Company", "fieldtype": "Link", "options": "Company",
			 "reqd": 1, "fetch_from": "property_unit.company", "in_list_view": 1},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{"fieldname": "quoted_price", "label": "Quoted Price", "fieldtype": "Currency", "reqd": 1,
			 "fetch_from": "property_unit.list_price"},
			{"fieldname": "discount_amount", "label": "Discount Amount", "fieldtype": "Currency",
			 "default": "0", "in_list_view": 1,
			 "description": 'Given "as needed," not a fixed schedule (BRD.md item 4) — requires approval below threshold 100%.'},
			{"fieldname": "final_price", "label": "Final Price", "fieldtype": "Currency",
			 "read_only": 1, "in_list_view": 1},
			{"fieldname": "valid_till", "label": "Valid Till", "fieldtype": "Date"},
			{"fieldname": "section_break_1", "fieldtype": "Section Break", "label": "Approval"},
			{"fieldname": "discount_status", "label": "Discount Status", "fieldtype": "Select",
			 "options": "No Discount\nPending Approval\nApproved\nRejected", "default": "No Discount",
			 "read_only": 1, "in_list_view": 1},
			{"fieldname": "discount_approved_by", "label": "Discount Approved By", "fieldtype": "Link",
			 "options": "User", "read_only": 1},
			{"fieldname": "column_break_2", "fieldtype": "Column Break"},
			{"fieldname": "status", "label": "Status", "fieldtype": "Select",
			 "options": "Draft\nSent\nAccepted\nRejected\nExpired", "default": "Draft",
			 "in_list_view": 1},
		],
		permissions=[
			_sm_full(),
			{"role": "Sales Manager", "read": 1, "write": 1, "create": 1, "report": 1, "delete": 0},
			{"role": "Sales Executive", "read": 1, "write": 1, "create": 1, "delete": 0},
		],
	)


def create_reservation():
	return _make_doctype_in(
		SALES_MODULE,
		"Reservation",
		autoname="format:RES-{YYYY}-{#####}",
		title_field="customer",
		fields=[
			{"fieldname": "property_unit", "label": "Property Unit", "fieldtype": "Link",
			 "options": "Property Unit", "reqd": 1, "in_list_view": 1},
			{"fieldname": "customer", "label": "Customer", "fieldtype": "Link", "options": "Customer",
			 "reqd": 1, "in_list_view": 1},
			{"fieldname": "quotation", "label": "Quotation", "fieldtype": "Link",
			 "options": "Property Quotation"},
			{"fieldname": "sales_agent", "label": "Sales Agent", "fieldtype": "Link",
			 "options": "Sales Agent", "in_list_view": 1},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{"fieldname": "reservation_fee", "label": "Reservation Fee", "fieldtype": "Currency"},
			{"fieldname": "reserved_on", "label": "Reserved On", "fieldtype": "Date", "reqd": 1,
			 "default": "Today"},
			{"fieldname": "expiry_date", "label": "Expiry Date", "fieldtype": "Date", "reqd": 1},
			{"fieldname": "status", "label": "Status", "fieldtype": "Select",
			 "options": "Active\nConverted\nExpired\nCancelled", "default": "Active",
			 "in_list_view": 1, "read_only": 1},
		],
		permissions=[
			_sm_full(),
			{"role": "Sales Manager", "read": 1, "write": 1, "create": 1, "report": 1, "delete": 0},
			{"role": "Sales Executive", "read": 1, "write": 1, "create": 1, "delete": 0},
		],
	)


def create_sales_agreement():
	return _make_doctype_in(
		SALES_MODULE,
		"Sales Agreement",
		autoname="format:AGR-{YYYY}-{#####}",
		title_field="customer",
		extra={"is_submittable": 1},
		fields=[
			{"fieldname": "reservation", "label": "Reservation", "fieldtype": "Link",
			 "options": "Reservation", "reqd": 1, "in_list_view": 1},
			{"fieldname": "customer", "label": "Customer", "fieldtype": "Link", "options": "Customer",
			 "reqd": 1, "fetch_from": "reservation.customer", "in_list_view": 1},
			{"fieldname": "property_unit", "label": "Property Unit", "fieldtype": "Link",
			 "options": "Property Unit", "reqd": 1, "fetch_from": "reservation.property_unit",
			 "in_list_view": 1},
			{"fieldname": "company", "label": "Company", "fieldtype": "Link", "options": "Company",
			 "reqd": 1, "fetch_from": "property_unit.company"},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{"fieldname": "sale_price", "label": "Sale Price", "fieldtype": "Currency", "reqd": 1},
			{"fieldname": "discount_amount", "label": "Discount Amount", "fieldtype": "Currency",
			 "default": "0"},
			{"fieldname": "agreement_date", "label": "Agreement Date", "fieldtype": "Date", "reqd": 1,
			 "default": "Today"},
			{"fieldname": "sales_agent", "label": "Sales Agent", "fieldtype": "Link",
			 "options": "Sales Agent", "fetch_from": "reservation.sales_agent"},
			{"fieldname": "section_break_1", "fieldtype": "Section Break", "label": "Payment Plan"},
			{"fieldname": "sale_payment_plan", "label": "Sale Payment Plan", "fieldtype": "Link",
			 "options": "Sale Payment Plan", "read_only": 1,
			 "description": "Set by the 'Create Payment Plan' action, not edited directly."},
		],
		permissions=[
			_sm_full(),
			{"role": "Sales Manager", "read": 1, "write": 1, "create": 1, "submit": 1, "cancel": 1,
			 "report": 1, "delete": 0},
			{"role": "Sales Executive", "read": 1, "write": 1, "create": 1, "delete": 0},
			{"role": "Group Chief Financial Officer", "read": 1, "report": 1, "delete": 0},
		],
	)


def create_commission_entry():
	return _make_doctype_in(
		SALES_MODULE,
		"Commission Entry",
		autoname="format:COM-{YYYY}-{#####}",
		title_field="sales_agent",
		extra={"is_submittable": 1},
		fields=[
			{"fieldname": "sales_agreement", "label": "Sales Agreement", "fieldtype": "Link",
			 "options": "Sales Agreement", "reqd": 1, "unique": 1, "in_list_view": 1},
			{"fieldname": "sales_agent", "label": "Sales Agent", "fieldtype": "Link",
			 "options": "Sales Agent", "reqd": 1, "in_list_view": 1},
			{"fieldname": "company", "label": "Company", "fieldtype": "Link", "options": "Company",
			 "reqd": 1, "fetch_from": "sales_agreement.company"},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{"fieldname": "sale_price", "label": "Sale Price", "fieldtype": "Currency", "read_only": 1},
			{"fieldname": "commission_tier", "label": "Tier Applied", "fieldtype": "Data",
			 "read_only": 1},
			{"fieldname": "commission_rate_percent", "label": "Rate %", "fieldtype": "Percent",
			 "read_only": 1},
			{"fieldname": "commission_amount", "label": "Commission Amount", "fieldtype": "Currency",
			 "read_only": 1, "in_list_view": 1},
			{"fieldname": "section_break_1", "fieldtype": "Section Break"},
			{"fieldname": "paid_status", "label": "Paid Status", "fieldtype": "Select",
			 "options": "Pending\nPaid", "default": "Pending", "in_list_view": 1},
			{"fieldname": "payment_entry", "label": "Reconciled Payment Entry", "fieldtype": "Link",
			 "options": "Payment Entry",
			 "description": "Set manually once the commission payout is reconciled against accounting (DATABASE_ARCHITECTURE.md §8)."},
		],
		permissions=[
			_sm_full(),
			{"role": "Sales Manager", "read": 1, "write": 1, "report": 1, "delete": 0, "submit": 1,
			 "cancel": 1},
			{"role": "Finance Manager", "read": 1, "write": 1, "report": 1, "delete": 0},
			{"role": "Group Chief Financial Officer", "read": 1, "report": 1, "delete": 0},
		],
	)


def create_sales_target():
	return _make_doctype_in(
		SALES_MODULE,
		"Sales Target",
		autoname="format:TGT-{#####}",
		title_field="sales_agent",
		fields=[
			{"fieldname": "sales_agent", "label": "Sales Agent", "fieldtype": "Link",
			 "options": "Sales Agent", "reqd": 1, "in_list_view": 1},
			{"fieldname": "period_start", "label": "Period Start", "fieldtype": "Date", "reqd": 1,
			 "in_list_view": 1},
			{"fieldname": "period_end", "label": "Period End", "fieldtype": "Date", "reqd": 1,
			 "in_list_view": 1},
			{"fieldname": "column_break_1", "fieldtype": "Column Break"},
			{"fieldname": "target_units", "label": "Target Units", "fieldtype": "Int", "reqd": 1},
			{"fieldname": "target_value", "label": "Target Value", "fieldtype": "Currency"},
			{"fieldname": "section_break_1", "fieldtype": "Section Break", "label": "Achieved (computed)"},
			{"fieldname": "achieved_units", "label": "Achieved Units", "fieldtype": "Int",
			 "read_only": 1},
			{"fieldname": "achieved_value", "label": "Achieved Value", "fieldtype": "Currency",
			 "read_only": 1},
		],
		permissions=[
			_sm_full(),
			{"role": "Sales Manager", "read": 1, "write": 1, "create": 1, "report": 1, "delete": 0},
			{"role": "Sales Executive", "read": 1, "report": 1, "delete": 0},
		],
	)


# ---------------------------------------------------------------------------
# Lead extension (ERPNext's own CRM doctype — Custom Fields, never a parallel Lead doctype)
# ---------------------------------------------------------------------------


def create_lead_custom_fields():
	fields = [
		{"dt": "Lead", "fieldname": "prime_project", "label": "Project of Interest",
		 "fieldtype": "Link", "options": "Project", "insert_after": "company_name"},
		{"dt": "Lead", "fieldname": "prime_unit_interest", "label": "Unit Type of Interest",
		 "fieldtype": "Link", "options": "Unit Type", "insert_after": "prime_project"},
	]
	for f in fields:
		if frappe.db.exists("Custom Field", {"dt": f["dt"], "fieldname": f["fieldname"]}):
			print("already exists: Custom Field", f["dt"], f["fieldname"])
			continue
		frappe.get_doc({"doctype": "Custom Field", **f}).insert(ignore_permissions=True)
		print("created Custom Field:", f["dt"], f["fieldname"])
	frappe.db.commit()


def add_project_plan_documents_field():
	if frappe.db.exists("Custom Field", {"dt": "Project", "fieldname": "plan_documents"}):
		print("already exists: Custom Field Project.plan_documents")
		return
	frappe.get_doc(
		{
			"doctype": "Custom Field",
			"dt": "Project",
			"fieldname": "prime_plans_section",
			"label": "Plan Documents",
			"fieldtype": "Section Break",
			"insert_after": "land_parcel",
			"collapsible": 1,
		}
	).insert(ignore_permissions=True)
	frappe.get_doc(
		{
			"doctype": "Custom Field",
			"dt": "Project",
			"fieldname": "plan_documents",
			"label": "Plan Documents",
			"fieldtype": "Table",
			"options": "Plan Document",
			"insert_after": "prime_plans_section",
			"description": "Master site plan and any other project-level documents (DATABASE_ARCHITECTURE.md §9).",
		}
	).insert(ignore_permissions=True)
	frappe.db.commit()
	print("created Custom Field: Project.plan_documents")


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _sm_full():
	return {"role": "System Manager", "read": 1, "write": 1, "create": 1, "delete": 1, "report": 1,
	 "export": 1, "submit": 1, "cancel": 1, "amend": 1}


def _make_doctype_in(module, name, fields, permissions=None, istable=0, autoname=None, title_field=None, extra=None):
	if frappe.db.exists("DocType", name):
		print("already exists:", name)
		return frappe.get_doc("DocType", name)

	doc_dict = {
		"doctype": "DocType",
		"name": name,
		"module": module,
		"custom": 0,
		"istable": istable,
		"fields": fields,
		"permissions": permissions or [_sm_full()],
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


def make_commission_entry_submittable():
	doc = frappe.get_doc("DocType", "Commission Entry")
	if doc.is_submittable:
		print("Commission Entry already submittable")
		return
	doc.is_submittable = 1
	for perm in doc.permissions:
		if perm.role in ("System Manager", "Sales Manager"):
			perm.submit = 1
			perm.cancel = 1
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	print("made Commission Entry submittable")


def run():
	create_property_module_def()
	create_sales_module_def()

	create_plan_document()
	create_unit_type()
	create_discount_approval_threshold()
	migrate_property_unit_module()
	convert_unit_type_field_to_link()

	create_commission_tier_row()
	create_sales_agent()
	create_site_visit()
	create_property_quotation()
	create_reservation()
	add_property_unit_fields()
	create_sales_agreement()
	create_commission_entry()
	make_commission_entry_submittable()
	create_sales_target()

	create_lead_custom_fields()
	add_project_plan_documents_field()

	print("DONE. Property module:", frappe.get_all("DocType", filters={"module": PROPERTY_MODULE}, pluck="name"))
	print("DONE. Sales Pipeline module:", frappe.get_all("DocType", filters={"module": SALES_MODULE}, pluck="name"))
