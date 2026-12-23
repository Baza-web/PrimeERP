# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Sales Agents & Commission Management (System Overview report, Section 7): real per-agent
performance read off Sales Agreement and Commission Entry — never a guessed "conversion rate"
or "performance badge" the system has no data to back.
"""

import frappe
from frappe.utils import flt

from primeos.prime_os.access import company_filters, company_scope, company_sql
from primeos.sales_pipeline.doctype.commission_entry.commission_entry import may_pay


def _agent_aggregates(agent_names, scope=None):
	"""Per-agent sales and commission totals, counting only records within `scope` (a company list
	from access.company_scope(); None = every company)."""
	if not agent_names:
		return {}

	scope_clause, scope_params = company_sql(scope)
	params = {"agents": tuple(agent_names), **scope_params}

	sales = frappe.db.sql(
		f"""
		select sales_agent, count(name) as units_sold, coalesce(sum(sale_price - discount_amount), 0) as sales_value
		from `tabSales Agreement`
		where docstatus = 1 and sales_agent in %(agents)s {scope_clause}
		group by sales_agent
		""",
		params,
		as_dict=True,
	)
	commission = frappe.db.sql(
		f"""
		select sales_agent,
			coalesce(sum(case when docstatus = 1 then commission_amount else 0 end), 0) as commission_earned,
			coalesce(sum(case when docstatus = 1 and paid_status = 'Pending' then commission_amount else 0 end), 0) as commission_pending
		from `tabCommission Entry`
		where sales_agent in %(agents)s {scope_clause}
		group by sales_agent
		""",
		params,
		as_dict=True,
	)

	out = {
		name: {"units_sold": 0, "sales_value": 0.0, "commission_earned": 0.0, "commission_pending": 0.0}
		for name in agent_names
	}
	for row in sales:
		out[row.sales_agent]["units_sold"] = row.units_sold
		out[row.sales_agent]["sales_value"] = flt(row.sales_value)
	for row in commission:
		out[row.sales_agent]["commission_earned"] = flt(row.commission_earned)
		out[row.sales_agent]["commission_pending"] = flt(row.commission_pending)
	return out


@frappe.whitelist()
def list_agents(company=None):
	frappe.has_permission("Sales Agent", "read", throw=True)
	scope = company_scope(company)
	filters = company_filters(scope)
	agents = frappe.get_all(
		"Sales Agent",
		filters=filters,
		fields=["name", "agent_name", "agent_type", "company", "project", "is_active", "join_date"],
		order_by="agent_name asc",
	)
	aggregates = _agent_aggregates([a.name for a in agents], scope)
	for a in agents:
		a.update(aggregates.get(a.name, {}))
	return agents


@frappe.whitelist()
def agent_detail(agent):
	doc = frappe.get_doc("Sales Agent", agent)
	# Record-level check (respects Company User Permissions), not just doctype-level.
	doc.check_permission("read")
	scope = company_scope()
	if scope is not None and doc.company not in scope:
		frappe.throw(frappe._("You do not have access to company {0}.").format(doc.company), frappe.PermissionError)
	aggregates = _agent_aggregates([agent], scope).get(agent, {})
	return {
		"name": doc.name,
		"agent_name": doc.agent_name,
		"agent_type": doc.agent_type,
		"company": doc.company,
		"project": doc.project,
		"reports_to": doc.reports_to,
		"join_date": doc.join_date,
		"contact_phone": doc.contact_phone,
		"contact_email": doc.contact_email,
		"commission_structure": [
			{"tier": r.tier, "condition": r.condition, "rate_percent": r.rate_percent}
			for r in doc.commission_structure
		],
		# what is still to be paid first, then the latest
		"commissions": frappe.get_all(
			"Commission Entry",
			filters={"sales_agent": agent, "docstatus": 1, **company_filters(scope)},
			fields=["name", "sales_agreement", "commission_amount", "commission_rate_percent", "paid_status", "paid_on"],
			order_by="paid_status desc, creation desc", limit_page_length=0,
		),
		"may_pay_commission": may_pay() and bool(frappe.has_permission("Commission Entry", "write")),
		**aggregates,
	}
