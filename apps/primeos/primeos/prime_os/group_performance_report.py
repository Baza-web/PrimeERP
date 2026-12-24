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

Permission model mirrors `dashboard.py`'s executive_summary(): one broad gate (Project read)
rather than a separate check per doctype touched, since this report deliberately reads across
modules a single role would not otherwise have combined access to -- the same reasoning
`collections_report.py` already documents for its own raw-SQL joins. Note that ERPNext grants
Project read to the automatic `Desk User` role, so in practice every staff user passes this gate;
what limits them is the company scoping (`access.company_scope`), which confines every figure
to the companies they are assigned (DATABASE_ARCHITECTURE.md §7).
"""

import frappe
from frappe.utils import flt, getdate, nowdate

from primeos.demo import names as demo_names
from primeos.prime_os.access import company_filters, company_scope
from primeos.prime_os.collections_report import _all_installment_rows
from primeos.prime_os.payment_plan_utils import is_overdue
from primeos.property import hidden


def _require_read_permission():
	frappe.has_permission("Project", "read", throw=True)


def _percent(numerator, denominator):
	if not denominator:
		return None
	return round(100.0 * numerator / denominator, 1)


def _scoped_names(doctype, scope):
	"""None means "no company filter" (every record); a list (possibly empty) scopes to the
	companies in `scope`. Needed because Site Visit/Reservation/Construction Milestone have no
	company field of their own — only Project/Property Unit do."""
	if scope is None:
		return None
	return frappe.get_all(doctype, filters=company_filters(scope), pluck="name")


@frappe.whitelist()
def summary(company=None):
	_require_read_permission()
	scope = company_scope(company)

	project_names = _scoped_names("Project", scope)
	unit_names = _scoped_names("Property Unit", scope)

	site_visit_filters = {"project": ["in", project_names]} if project_names is not None else {}
	reservation_filters = {"property_unit": ["in", unit_names]} if unit_names is not None else {}
	quotation_filters = company_filters(scope)
	agreement_filters = {"docstatus": 1, **company_filters(scope)}

	# asked for by a buyer and not yet confirmed
	site_visit_filters["status"] = ["!=", "Requested"]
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
	overdue_rows = [r for r in _all_installment_rows(scope) if is_overdue(r)]
	collections = {
		"overdue_count": len(overdue_rows),
		"overdue_amount": sum(flt(r.amount) - flt(r.paid_amount) for r in overdue_rows),
	}

	milestone_filters = {"project": ["in", project_names]} if project_names is not None else {}
	sample, gone = demo_names("Construction Milestone"), set(hidden.names())
	milestones = [
		m for m in frappe.get_all(
			"Construction Milestone", filters=milestone_filters, fields=["name", "status", "target_date", "is_sample_data", "project"]
		)
		# placeholder stages are not progress; those of loaded sample data are part of its picture
		if (not m.is_sample_data or m.name in sample) and m.project not in gone
	]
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

	employee_filters = {"status": "Active", **company_filters(scope)}
	headcount = frappe.db.count("Employee", filters=employee_filters)

	return {
		"company": company,
		"sales_funnel": sales_funnel,
		"collections": collections,
		"construction": construction,
		"headcount": headcount,
	}
