# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Hidden projects (DECISIONS D49): a project put out of sight, with its homes, home types, building
stages, site reports and bills of quantities. Nothing is deleted and it can be shown again.

ERPNext's own field holds it: Project.is_active = "No". Lists, pickers, counts and the search leave
hidden projects out through `conditions` below; what counts with frappe.get_all or SQL asks `names`.
It is tidiness, not secrecy: a record that is opened by name, or a buyer's private page, still opens."""

import frappe
from frappe import _
from frappe.utils import cint

from primeos.prime_os.access import company_filters, company_scope

# what stands in a project and has no meaning without it; buyers and papers stay where they are
IN_PROJECT = ("Property Unit", "Unit Type", "Construction Milestone", "Site Progress Report", "BOQ")


def names():
	return frappe.get_all("Project", filters={"is_active": "No"}, pluck="name")


def conditions(user=None, doctype=None):
	"""permission_query_conditions: every frappe.get_list, link picker and count goes through here."""
	if doctype == "Project":
		return "ifnull(`tabProject`.`is_active`, '') != 'No'"
	if doctype in IN_PROJECT:
		return f"ifnull(`tab{doctype}`.`project`, '') not in (select `name` from `tabProject` where `is_active` = 'No')"
	return ""


def not_hidden(doctype, filters=None):
	"""Filters for frappe.get_all and frappe.db.count that leave hidden projects out."""
	gone = names()
	if not gone:
		return dict(filters or {})
	return {**(filters or {}), ("name" if doctype == "Project" else "project"): ["not in", gone]}


@frappe.whitelist()
def listed(company=None):
	"""The hidden projects, for those who may bring them back."""
	scope = company_scope(company)
	if not frappe.has_permission("Project", "write"):
		return []
	return frappe.get_all("Project", filters={"is_active": "No", **company_filters(scope)}, fields=["name", "project_name", "company"], order_by="project_name asc")


@frappe.whitelist()
def project_names():
	"""What every project is called, hidden ones too: a paper from before still says its project."""
	if not (frappe.has_permission("Project", "read") or frappe.has_permission("Project", "select")):
		return []
	return frappe.get_all("Project", filters=company_filters(company_scope()), fields=["name", "project_name"])


@frappe.whitelist()
def stages():
	"""Building stages for the payment plans, hidden projects too: a buyer's plan still says what is due when."""
	if not frappe.has_permission("Construction Milestone", "read"):
		return []
	return frappe.get_all(
		"Construction Milestone", filters=company_filters(company_scope()), fields=["name", "milestone_name", "project"], order_by="sequence asc", limit_page_length=0,
	)


@frappe.whitelist(methods=["POST"])
def set_hidden(project, hidden):
	doc = frappe.get_doc("Project", project)
	doc.check_permission("write")
	company_scope(doc.company)
	want = "No" if cint(hidden) else "Yes"
	if doc.is_active != want:
		doc.db_set("is_active", want)
		doc.add_comment("Info", _("Hidden") if want == "No" else _("Shown again"))
	return {"hidden": want == "No"}
