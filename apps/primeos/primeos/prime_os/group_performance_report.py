# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Group Performance Report (Phase 7 — Intelligence & Automation, scoped to "advanced reports"
per the user's own choice: no BRD item or mockup exists for Phase 7, so rather than invent an
"Executive BI"/AI/forecasting feature with nothing real behind it, this draws a single
cross-module report from data that already exists and is already real: the Sales Pipeline
conversion funnel, Collections overdue rollup, Construction milestone completion, and HR
headcount. Every figure here is a real aggregate over real records, same discipline as
`dashboard.py`'s executive_summary() and every other report in this project — never an invented
insight, score or prediction.

Permission model mirrors `dashboard.py`'s executive_summary(): one broad gate (Project read,
which only management-tier roles hold) rather than a separate check per doctype touched, since
this report deliberately reads across modules a single role would not otherwise have combined
access to -- the same reasoning `collections_report.py` already documents for its own raw-SQL
joins.
"""

import frappe
from frappe.utils import flt, getdate, nowdate

from primeos.prime_os.collections_report import _all_installment_rows
from primeos.prime_os.payment_plan_utils import installment_status


def _require_read_permission():
	frappe.has_permission("Project", "read", throw=True)


def _percent(numerator, denominator):
	if not denominator:
		return None
	return round(100.0 * numerator / denominator, 1)


def _scoped_names(doctype, company):
	"""None means "no company filter" (every record); a list (possibly empty) scopes to one
	company. Needed because Site Visit/Reservation/Construction Milestone have no company field
	of their own — only Project/Property Unit do."""
	if not company:
		return None
	return frappe.get_all(doctype, filters={"company": company}, pluck="name")


@frappe.whitelist()
def summary(company=None):
	_require_read_permission()

	project_names = _scoped_names("Project", company)
	unit_names = _scoped_names("Property Unit", company)

	site_visit_filters = {"project": ["in", project_names]} if project_names is not None else {}
	reservation_filters = {"property_unit": ["in", unit_names]} if unit_names is not None else {}
	quotation_filters = {"company": company} if company else {}
	agreement_filters = {"docstatus": 1, **({"company": company} if company else {})}

	site_visits = frappe.db.count("Site Visit", filters=site_visit_filters)
	quotations = frappe.db.count("Property Quotation", filters=quotation_filters)
	reservations = frappe.db.count("Reservation", filters=reservation_filters)
	agreements = frappe.db.count("Sales Agreement", filters=agreement_filters)

	sales_funnel = {
		"site_visits": site_visits,
		"quotations": quotations,
		"reservations": reservations,
		"signed_agreements": agreements,
		"visit_to_quotation_percent": _percent(quotations, site_visits),
		"quotation_to_reservation_percent": _percent(reservations, quotations),
		"reservation_to_agreement_percent": _percent(agreements, reservations),
	}

	# Reuses collections_report's own row-fetch and status logic directly (not its whitelisted
	# pending() wrapper, which carries its own Sale Payment Plan permission gate) so this report
	# stays behind the single top-level gate above, same reasoning as the module docstring.
	overdue_rows = [r for r in _all_installment_rows() if installment_status(r) == "Overdue"]
	if company:
		overdue_rows = [r for r in overdue_rows if r.company == company]
	collections = {
		"overdue_count": len(overdue_rows),
		"overdue_amount": sum(flt(r.amount) - flt(r.paid_amount) for r in overdue_rows),
	}

	milestone_filters = {"project": ["in", project_names]} if project_names is not None else {}
	milestones = frappe.get_all(
		"Construction Milestone", filters=milestone_filters, fields=["status", "target_date"]
	)
	today = getdate(nowdate())
	completed = [m for m in milestones if m.status == "Completed"]
	overdue_milestones = [
		m for m in milestones if m.status != "Completed" and m.target_date and getdate(m.target_date) < today
	]
	construction = {
		"total_milestones": len(milestones),
		"completed_milestones": len(completed),
		"completion_percent": _percent(len(completed), len(milestones)),
		"overdue_milestones": len(overdue_milestones),
	}

	employee_filters = {"status": "Active", **({"company": company} if company else {})}
	headcount = frappe.db.count("Employee", filters=employee_filters)

	return {
		"company": company,
		"sales_funnel": sales_funnel,
		"collections": collections,
		"construction": construction,
		"headcount": headcount,
	}
