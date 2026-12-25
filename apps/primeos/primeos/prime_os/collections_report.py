# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Customer Collections reporting (DATABASE_ARCHITECTURE.md §4): Monthly Commitments and
Pending/Overdue rollups, read across all Sale Payment Plan installment rows.
"""

import frappe
from frappe import _
from frappe.permissions import has_permission
from frappe.utils import flt, get_first_day, get_last_day, getdate, nowdate

from primeos.prime_os.access import company_scope, company_sql
from primeos.prime_os.payment_plan_utils import installment_status, is_overdue


def _all_installment_rows(scope=None):
	"""Each row joined with its parent plan's customer/property_unit/company, since those live
	on Sale Payment Plan, not on the child row itself. `scope` is a company list from
	access.company_scope(); None means every company (only for system jobs and unrestricted
	users -- a whitelisted caller must always pass the session user's scope).

	The plan of a cancelled sale is left out: nothing more is due on it."""
	scope_clause, scope_params = company_sql(scope, "plan.company")
	return frappe.db.sql(
		"""
		select
			row.name as row_name, row.parent as plan, row.installment_no, row.period_label,
			row.percent_of_price, row.due_date_basis, row.amount, row.due_date,
			row.paid_amount, row.linked_payment_entry,
			plan.customer, plan.property_unit, plan.company
		from `tabPayment Plan Installment Row` row
		inner join `tabSale Payment Plan` plan on plan.name = row.parent
		where row.parenttype = 'Sale Payment Plan'
			and plan.name not in (
				select sale_payment_plan from `tabSales Agreement`
				where docstatus = 2 and sale_payment_plan is not null
			) %s
		""" % scope_clause,
		scope_params,
		as_dict=True,
	)


def _require_read_permission():
	# These functions read across Sale Payment Plan / Payment Plan Installment Row via raw SQL
	# joins (for the cross-doc customer/property_unit lookup), which bypasses Frappe's normal
	# doctype-level permission check on frappe.get_list — so it's done explicitly here instead.
	# One plan that was shared with somebody does not open the list of all of them.
	if not has_permission("Sale Payment Plan", "read", raise_exception=False, ignore_share_permissions=True):
		frappe.throw(_("You may not see the payment plans."), frappe.PermissionError)


@frappe.whitelist()
def monthly_commitments(period=None):
	"""Total amount due across all plans' installments whose due_date falls in `period`
	(YYYY-MM, default: current month) — DATABASE_ARCHITECTURE.md §4 (a)."""
	_require_read_permission()
	anchor = getdate(f"{period}-01") if period else getdate(nowdate())
	period_start = get_first_day(anchor)
	period_end = get_last_day(anchor)

	rows = [
		r for r in _all_installment_rows(company_scope())
		if r.due_date and period_start <= getdate(r.due_date) <= period_end
	]
	total_due = sum(flt(r.amount) for r in rows)
	total_collected = sum(flt(r.paid_amount) for r in rows)
	return {
		"period_start": period_start,
		"period_end": period_end,
		"total_due": total_due,
		"total_collected": total_collected,
		"total_outstanding": total_due - total_collected,
		"installment_count": len(rows),
		"rows": rows,
	}


@frappe.whitelist()
def pending(customer=None):
	"""Unpaid/overdue installments, optionally filtered to one customer — DATABASE_ARCHITECTURE.md
	§4 (b). Construction Milestone rows with no due_date yet are included as Pending (never
	Overdue, since there's no date to be overdue against)."""
	_require_read_permission()
	rows = _all_installment_rows(company_scope())
	if customer:
		rows = [r for r in rows if r.customer == customer]

	out = []
	for r in rows:
		status = installment_status(r)
		if status in ("Pending", "Overdue", "Partially Paid"):
			r["status"] = status
			r["late"] = is_overdue(r)
			r["outstanding"] = flt(r.amount) - flt(r.paid_amount)
			out.append(r)

	# by due date, the undated last; a plan's own instalments stay in their order
	out.sort(key=lambda r: (r["due_date"] is None, str(r["due_date"] or ""), r["plan"], r["installment_no"] or 0))
	return out
