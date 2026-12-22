"""Site settings PRIME OS needs on ERPNext's own doctypes, applied after every migrate.

ERPNext's code is never edited (see ARCHITECTURE.md); what has to differ is set through Frappe's
own customisation records, and re-applied here so a fresh site and an upgraded one end up the same.
Everything in this file must be safe to run any number of times.
"""

import frappe

# ERPNext allows a Project 4 attachments. The Studio keeps a project's photos, floor layouts and
# model on the Project, so it needs room for a floor plan per level and more.
PROJECT_MAX_ATTACHMENTS = 200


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
	let_site_engineers_see_projects()


def after_migrate():
	ensure_roles()
	raise_project_attachment_limit()
	let_site_engineers_see_projects()


def let_site_engineers_see_projects():
	"""A Site Engineer updates a project's stages and files its site reports, so must be able to
	see and pick the Project itself, which ERPNext gives only to its own project roles. Read only,
	and still limited to the user's companies.

	Frappe's own helper is used so that ERPNext's standard Project permissions are first copied
	(the first custom rule on a doctype replaces all of its standard ones)."""
	from frappe.permissions import add_permission, update_permission_property

	role = "Site Engineer"
	if frappe.db.exists("Custom DocPerm", {"parent": "Project", "role": role, "permlevel": 0, "if_owner": 0}):
		return
	add_permission("Project", role, 0, "read")
	for ptype in ("select", "report", "print"):
		update_permission_property("Project", role, 0, ptype, 1, validate=False)
	frappe.clear_cache(doctype="Project")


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
