"""Site settings PRIME OS needs on ERPNext's own doctypes, applied after every migrate.

ERPNext's code is never edited (see ARCHITECTURE.md); what has to differ is set through Frappe's
own customisation records, and re-applied here so a fresh site and an upgraded one end up the same.
Everything in this file must be safe to run any number of times.
"""

import frappe

# ERPNext allows a Project 4 attachments. The Studio keeps a project's photos, floor layouts and
# model on the Project, so it needs room for a floor plan per level and more.
PROJECT_MAX_ATTACHMENTS = 200


def after_migrate():
	raise_project_attachment_limit()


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
