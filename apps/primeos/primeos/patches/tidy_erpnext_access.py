"""Role access granted before grants were remembered (install.grant_erpnext_access).

Site Engineers were given read on Project by an earlier update, with Frappe's default of export
on. No PRIME OS grant gives export (DECISIONS O2), so that one is brought in line, once, and only
if nobody has changed the row since it was made."""

import frappe


def execute():
	for row in frappe.get_all(
		"Custom DocPerm",
		filters={"parent": "Project", "role": "Site Engineer", "permlevel": 0, "export": 1},
		fields=["name", "creation", "modified"],
	):
		if row.creation == row.modified:
			frappe.db.set_value("Custom DocPerm", row.name, "export", 0)
	frappe.clear_cache(doctype="Project")
