"""Site settings PRIME OS needs on ERPNext's own doctypes, applied after every migrate.

ERPNext's code is never edited (see ARCHITECTURE.md); what has to differ is set through Frappe's
own customisation records, and re-applied here so a fresh site and an upgraded one end up the same.
Everything in this file must be safe to run any number of times.
"""

import frappe

from primeos.prime_os import leave_desk, staff

# ERPNext allows a Project 4 attachments. The Studio keeps a project's photos, floor layouts and
# model on the Project, so it needs room for a floor plan per level and more.
PROJECT_MAX_ATTACHMENTS = 1000


# Roles PRIME OS gives people. Roles a PRIME OS doctype names in its permissions are made by Frappe
# when the doctype is installed; these are the ones no doctype names, so a new site needs them made.
PRIME_OS_ROLES = (
	"Super Admin",
	"Group Sales Director",
	"Company Sales Director",
	"Regional Sales Manager",
	"Project Sales Manager",
	"International Sales Manager",
	"Digital Sales Manager",
	"Sales Operations Manager",
	"Sales Administrator",
	"Sales Coordinator",
	"Broker Relationship Manager",
	"Channel Partner",
	"Call Centre Executive",
	"Finance Officer",
	"HR Officer",
	"Legal Officer",
	"Procurement Officer",
	"Inventory Controller",
	"Quantity Surveyor",
	"Site Engineer",
	"Facility Manager",
	"IT Administrator",
)


def after_install():
	ensure_roles()
	raise_project_attachment_limit()
	grant_erpnext_access()
	ensure_payment_modes()
	fill_company_accounts()
	leave_desk.begin()
	staff.close_reports()


def after_migrate():
	ensure_roles()
	raise_project_attachment_limit()
	grant_erpnext_access()
	ensure_payment_modes()
	fill_company_accounts()
	leave_desk.begin()
	staff.close_reports()


# What PRIME OS's own roles may do on ERPNext's records. ERPNext gives these doctypes to its own
# roles only (Projects User, Purchase User, Item Manager), so without this a Project Manager could
# not register a project, finance could not open the budget it approves, and the procurement and
# stores roles could do nothing. Every row is still limited to the user's companies.
# ("select",) alone lets a role pick the record in a form without opening or listing it.
ERPNEXT_ACCESS = (
	("Customer", "Customer Service Officer", ("select",)),
	# Receiving a customer's payment (prime_os/collections.py) is done for these roles by the
	# server. They read receipts and pick accounts; they do not get to make Payment Entries.
	("Payment Entry", "Finance Officer", ("read",)),
	("Payment Entry", "Finance Manager", ("read",)),
	("Payment Entry", "Group Chief Financial Officer", ("read",)),
	("Account", "Finance Officer", ("select",)),
	("Account", "Finance Manager", ("select",)),
	("Account", "Group Chief Financial Officer", ("select",)),
	("Customer", "Project Manager", ("select",)),
	("Customer", "Legal Officer", ("select",)),
	("Customer", "Sales Executive", ("read", "write", "create")),
	("Lead", "Sales Executive", ("read", "write", "create")),
	("Supplier", "Project Manager", ("select",)),
	("Supplier", "Site Engineer", ("select",)),
	("Supplier", "Legal Officer", ("select",)),
	# a contract's other party may be an employee
	("Employee", "Legal Officer", ("select",)),
	("Issue Priority", "Customer Service Officer", ("select",)),
	("Issue Type", "Customer Service Officer", ("select",)),
	("Project", "Sales Executive", ("select",)),
	("Project", "Sales Manager", ("select",)),
	("Project", "Site Engineer", ("read",)),
	("Project", "Project Manager", ("read", "write", "create")),
	("Project", "Finance Manager", ("read",)),
	("Project", "Group Chief Financial Officer", ("read",)),
	("Project", "Group Chief Executive Officer", ("read",)),
	("Project", "Land Manager", ("read",)),
	("Project", "Quantity Surveyor", ("read",)),
	("Project", "Procurement Officer", ("read",)),
	("Project", "Inventory Controller", ("read",)),
	("Purchase Order", "Procurement Officer", ("read", "write", "create", "submit")),
	("Purchase Order", "Project Manager", ("read",)),
	("Purchase Order", "Finance Manager", ("read",)),
	("Purchase Order", "Group Chief Financial Officer", ("read",)),
	# a delivery is recorded against its order, by whoever is at the store (prime_os/stores.py)
	("Purchase Order", "Inventory Controller", ("read",)),
	("Supplier", "Inventory Controller", ("select",)),
	("Purchase Receipt", "Procurement Officer", ("read", "write", "create", "submit")),
	("Purchase Receipt", "Inventory Controller", ("read", "write", "create", "submit")),
	("Purchase Receipt", "Project Manager", ("read",)),
	("Stock Entry", "Inventory Controller", ("read", "write", "create", "submit")),
	("Stock Entry", "Procurement Officer", ("read",)),
	("Stock Entry", "Project Manager", ("read",)),
	("Supplier", "Procurement Officer", ("read", "write", "create")),
	("Supplier Group", "Procurement Officer", ("read",)),
	("Item", "Procurement Officer", ("read",)),
	("Item", "Inventory Controller", ("read", "write", "create")),
	("Item Group", "Inventory Controller", ("read",)),
	("UOM", "Inventory Controller", ("read",)),
	("Warehouse", "Procurement Officer", ("read",)),
	("Warehouse", "Inventory Controller", ("read", "write", "create")),
)


# where the pairs already granted are remembered (a site-wide default)
ERPNEXT_ACCESS_GRANTED = "primeos_erpnext_access_granted"


def grant_erpnext_access():
	"""Give each PRIME OS role its row on ERPNext's doctypes, once.

	Frappe's own helper is used so that ERPNext's standard permissions are first copied (the first
	custom rule on a doctype replaces all of its standard ones). Each pair is granted once and
	remembered: a row an administrator later changes, narrows or deletes is never put back."""
	import json

	from frappe.permissions import add_permission, update_permission_property

	granted = set(json.loads(frappe.db.get_global(ERPNEXT_ACCESS_GRANTED) or "[]"))
	changed = set()
	for doctype, role, ptypes in ERPNEXT_ACCESS:
		pair = f"{doctype}|{role}"
		if pair in granted:
			continue
		granted.add(pair)
		# a row somebody already made for this role, of any kind, is theirs to keep
		if frappe.db.exists("Custom DocPerm", {"parent": doctype, "role": role, "permlevel": 0}):
			continue
		if ptypes == ("select",):
			add_permission(doctype, role, 0, "select")
			wanted = {"select"}
		else:
			add_permission(doctype, role, 0, "read")
			wanted = {*ptypes, "select", "report", "print"}
		# a new rule carries Frappe's defaults (read, export and more): keep only what was meant
		for ptype in ("read", "write", "create", "submit", "select", "report", "print", "email", "export", "share"):
			update_permission_property(doctype, role, 0, ptype, 1 if ptype in wanted else 0, validate=False)
		changed.add(doctype)
	frappe.db.set_global(ERPNEXT_ACCESS_GRANTED, json.dumps(sorted(granted)))
	for doctype in changed:
		frappe.clear_cache(doctype=doctype)


def ensure_payment_modes():
	"""A site set up without ERPNext's wizard has no ways of paying at all, and a receipt needs
	one. The usual three are made only when there is none; an administrator's own list is kept."""
	if frappe.db.count("Mode of Payment"):
		return
	for name, kind in (("Cash", "Cash"), ("Bank Transfer", "Bank"), ("Cheque", "Bank")):
		frappe.get_doc({"doctype": "Mode of Payment", "mode_of_payment": name, "type": kind, "enabled": 1}).insert(
			ignore_permissions=True
		)


# Company setting -> the kind of account it names. ERPNext fills these in when it makes a company
# through its own wizard; companies made by script were left without some of them.
COMPANY_ACCOUNTS = (
	("default_cash_account", "Cash"),
	("default_bank_account", "Bank"),
	("default_inventory_account", "Stock"),
	("stock_received_but_not_billed", "Stock Received But Not Billed"),
	("stock_adjustment_account", "Stock Adjustment"),
)


def fill_company_accounts():
	"""A company with no default cash account cannot take a customer's payment, and one with no
	stock accounts cannot receive goods. Where a company has exactly one account of the kind, there
	is nothing to choose, so it is set; an existing choice, or a choice between two, is left to the
	accounts team."""
	for company in frappe.get_all("Company", fields=["name", *(field for field, _kind in COMPANY_ACCOUNTS)]):
		for field, kind in COMPANY_ACCOUNTS:
			if company.get(field):
				continue
			accounts = frappe.get_all(
				"Account",
				filters={"company": company.name, "account_type": kind, "is_group": 0, "disabled": 0},
				pluck="name", limit=2,
			)
			if len(accounts) == 1:
				frappe.db.set_value("Company", company.name, field, accounts[0])


def ensure_roles():
	for role in PRIME_OS_ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)


def raise_project_attachment_limit():
	current = frappe.db.get_value(
		"Property Setter", {"doc_type": "Project", "property": "max_attachments", "doctype_or_field": "DocType"}, "value"
	)
	if frappe.utils.cint(current) >= PROJECT_MAX_ATTACHMENTS:
		return
	frappe.make_property_setter(
		{
			"doctype": "Project", "doctype_or_field": "DocType", "property": "max_attachments",
			"value": PROJECT_MAX_ATTACHMENTS, "property_type": "Int",
		},
		is_system_generated=False,
	)
	frappe.clear_cache(doctype="Project")
