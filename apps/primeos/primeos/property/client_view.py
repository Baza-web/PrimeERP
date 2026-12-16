"""Project-level 'Share with Client' read-only view (DATABASE_ARCHITECTURE.md §9).

A standalone whitelisted function, not a Project Document method, because Project is ERPNext's
own core doctype — primeos extends its data via Custom Fields only, never its .py (see
ARCHITECTURE.md's note on the Phase 2 module-collision incident and prime_os/project_budget.py
for the established pattern).
"""

import frappe
from frappe import _


@frappe.whitelist(allow_guest=False)
def get_project_client_view(project):
	proj = frappe.get_doc("Project", project)
	# Record-level read check (respects Company User Permissions); without it any logged-in
	# user, website users included, could pull any project's client-view plans by name.
	proj.check_permission("read")

	master_plans = [
		{"title": row.title, "attachment": row.attachment}
		for row in (proj.get("plan_documents") or [])
		if row.include_in_client_view
	]

	unit_types = frappe.get_all(
		"Unit Type",
		filters={"project": project},
		fields=["name", "type_name", "kind", "size_sqft", "bedrooms", "unit_count"],
		order_by="kind, size_sqft",
	)
	apartments, houses = [], []
	for ut in unit_types:
		doc = frappe.get_doc("Unit Type", ut.name)
		entry = {
			"type_name": ut.type_name,
			"size_sqft": ut.size_sqft,
			"bedrooms": ut.bedrooms,
			"unit_count": ut.unit_count,
			"plan_documents": [
				{"title": row.title, "attachment": row.attachment}
				for row in doc.plan_documents
				if row.include_in_client_view
			],
		}
		(apartments if ut.kind == "Apartment" else houses).append(entry)

	return {
		"project_name": proj.project_name,
		"company": proj.company,
		"master_plans": master_plans,
		"apartments": apartments,
		"houses": houses,
	}
