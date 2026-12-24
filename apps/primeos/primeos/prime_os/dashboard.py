# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Executive Dashboard summary (System Overview report, Section 5): group-wide or single-company
KPIs, every figure a real aggregate over real records — never a placeholder like "Pending
Approvals" or "Budget Variance %" that nothing in the system actually computes yet.
"""

import frappe
from frappe.utils import flt

from primeos.prime_os.access import company_filters, company_scope, company_sql


@frappe.whitelist()
def executive_summary(company=None):
	frappe.has_permission("Project", "read", throw=True)
	scope = company_scope(company)
	filters = company_filters(scope)
	scope_clause, scope_params = company_sql(scope)

	total_projects = frappe.db.count("Project", filters=filters)
	active_projects = frappe.db.count("Project", filters={**filters, "status": "Open"})

	unit_counts = {"Available": 0, "Reserved": 0, "Sold": 0, "Handed Over": 0}
	for row in frappe.get_all(
		"Property Unit", filters=filters, fields=["status", "count(name) as n"], group_by="status"
	):
		if row.status in unit_counts:
			unit_counts[row.status] = row.n

	unsold_inventory_value = flt(
		frappe.db.sql(
			"""
			select coalesce(sum(list_price), 0) from `tabProperty Unit`
			where (status in ('Available', 'Reserved') or status_is_demo = 1) %s
			""" % scope_clause,
			scope_params,
		)[0][0]
	)

	# demo prices are counted with the rest, and the screen says so
	demo_prices = bool(frappe.db.exists("Property Unit", {**filters, "price_is_demo": 1, "status": ["in", ["Available", "Reserved"]]}))

	demo_sales = bool(frappe.db.exists("Property Unit", {**filters, "status_is_demo": 1}))

	sales_pipeline_value = flt(
		frappe.db.sql(
			"""
			select coalesce(sum(final_price), 0) from `tabProperty Quotation`
			where status not in ('Rejected', 'Expired') %s
			""" % scope_clause,
			scope_params,
		)[0][0]
	)

	signed_sales_value = flt(
		frappe.db.sql(
			"""
			select coalesce(sum(sale_price - discount_amount), 0) from `tabSales Agreement`
			where docstatus = 1 %s
			""" % scope_clause,
			scope_params,
		)[0][0]
	)

	return {
		"company": company,
		"total_projects": total_projects,
		"active_projects": active_projects,
		"units_available": unit_counts["Available"],
		"units_reserved": unit_counts["Reserved"],
		"units_sold": unit_counts["Sold"] + unit_counts["Handed Over"],  # sold, and since handed over
		"unsold_inventory_value": unsold_inventory_value,
		"demo_prices": demo_prices,
		"demo_sales": demo_sales,
		"sales_pipeline_value": sales_pipeline_value,
		"signed_sales_value": signed_sales_value,
	}
