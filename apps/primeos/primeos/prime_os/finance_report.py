# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Group-consolidated Finance reporting (DATABASE_ARCHITECTURE.md §10): every figure a real
aggregate over ERPNext's own GL Entry / Sales Invoice / Purchase Invoice — finance is not a new
primeos module, per ARCHITECTURE.md §4's module map (`finance` -> ERPNext's own Chart of
Accounts/GL Entry/Payment Entry/Bank Account/Fixed Asset/Budget). The mockup's "Expense Breakdown"
by category is deliberately not built here: it's explicitly flagged illustrative-only until
BRD.md item 3 (chart of accounts / statutory tax structure) is resolved with the client, so
nothing here invents a category split the system has no real basis for yet.
"""

import frappe
from frappe.utils import flt, getdate, nowdate

from erpnext.accounts.utils import get_fiscal_year

# ERPNext's own core test suite seeds and reuses these "_Test Company..." fixtures across
# `bench run-tests` runs — not real Prime Group entities, so group-consolidated figures exclude them.
_TEST_COMPANY_FILTER = ["name", "not like", "_Test%"]


def _require_read_permission():
	frappe.has_permission("GL Entry", "read", throw=True)


def _fiscal_year_bounds(fiscal_year=None):
	if fiscal_year:
		start, end = frappe.db.get_value("Fiscal Year", fiscal_year, ["year_start_date", "year_end_date"])
	else:
		fiscal_year, start, end = get_fiscal_year(nowdate(), as_dict=False)
	return fiscal_year, getdate(start), getdate(end)


def _company_clause(company, alias="gl"):
	if not company:
		return "", {}
	return f" and {alias}.company = %(company)s", {"company": company}


def _root_type_sum(root_type, start, end, company, credit_minus_debit=True):
	expr = "credit - debit" if credit_minus_debit else "debit - credit"
	clause, params = _company_clause(company)
	return flt(
		frappe.db.sql(
			f"""
			select coalesce(sum({expr}), 0)
			from `tabGL Entry` gl
			where gl.is_cancelled = 0
				and gl.posting_date between %(start)s and %(end)s
				and gl.account in (
					select name from `tabAccount` where root_type = %(root_type)s
				)
				{clause}
			""",
			{"start": start, "end": end, "root_type": root_type, **params},
		)[0][0]
	)


def _cash_position(company):
	clause, params = _company_clause(company)
	return flt(
		frappe.db.sql(
			f"""
			select coalesce(sum(debit - credit), 0)
			from `tabGL Entry` gl
			where gl.is_cancelled = 0
				and gl.account in (
					select name from `tabAccount` where account_type in ('Cash', 'Bank')
				)
				{clause}
			""",
			params,
		)[0][0]
	)


def _accounts_receivable(company):
	clause = " and company = %(company)s" if company else ""
	return flt(
		frappe.db.sql(
			f"""
			select coalesce(sum(outstanding_amount), 0)
			from `tabSales Invoice`
			where docstatus = 1 {clause}
			""",
			{"company": company},
		)[0][0]
	)


def _overdue_payables(company):
	clause = " and company = %(company)s" if company else ""
	return flt(
		frappe.db.sql(
			f"""
			select coalesce(sum(outstanding_amount), 0)
			from `tabPurchase Invoice`
			where docstatus = 1 and outstanding_amount > 0 and due_date < %(today)s {clause}
			""",
			{"today": nowdate(), "company": company},
		)[0][0]
	)


def _ar_aging(company):
	"""Current / 1-30 / 31-60 / 61-90 / 90+ days past due_date, reconciling to the same
	accounts_receivable figure (DATABASE_ARCHITECTURE.md §10)."""
	clause = " and company = %(company)s" if company else ""
	rows = frappe.db.sql(
		f"""
		select due_date, outstanding_amount
		from `tabSales Invoice`
		where docstatus = 1 and outstanding_amount > 0 {clause}
		""",
		{"company": company},
		as_dict=True,
	)
	buckets = {"Current": 0.0, "1-30": 0.0, "31-60": 0.0, "61-90": 0.0, "90+": 0.0}
	today = getdate(nowdate())
	for row in rows:
		days_overdue = (today - getdate(row.due_date)).days if row.due_date else 0
		if days_overdue <= 0:
			buckets["Current"] += flt(row.outstanding_amount)
		elif days_overdue <= 30:
			buckets["1-30"] += flt(row.outstanding_amount)
		elif days_overdue <= 60:
			buckets["31-60"] += flt(row.outstanding_amount)
		elif days_overdue <= 90:
			buckets["61-90"] += flt(row.outstanding_amount)
		else:
			buckets["90+"] += flt(row.outstanding_amount)
	return buckets


def _revenue_by_company(start, end):
	"""Honest per DATABASE_ARCHITECTURE.md §10: a company with real activity shows a real figure
	(even zero, e.g. only expense postings so far); a company with no GL activity at all in the
	period shows "no activity yet" rather than an invented number."""
	companies = frappe.get_all("Company", filters=[_TEST_COMPANY_FILTER], pluck="name", order_by="name asc")
	out = []
	for company in companies:
		gl_count = frappe.db.count(
			"GL Entry",
			filters={"company": company, "is_cancelled": 0, "posting_date": ["between", [start, end]]},
		)
		if not gl_count:
			out.append({"company": company, "revenue": None, "has_activity": False})
		else:
			out.append({
				"company": company,
				"revenue": _root_type_sum("Income", start, end, company),
				"has_activity": True,
			})
	return out


def _recent_transactions(company, limit=10):
	clause = " and company = %(company)s" if company else ""
	params = {"company": company, "limit": limit}

	payments = frappe.db.sql(
		f"""
		select posting_date, payment_type, company,
			coalesce(reference_no, name) as reference, paid_amount, received_amount
		from `tabPayment Entry`
		where docstatus = 1 {clause}
		order by posting_date desc, creation desc limit %(limit)s
		""",
		params,
		as_dict=True,
	)
	purchase_invoices = frappe.db.sql(
		f"""
		select posting_date, company, name as reference, grand_total
		from `tabPurchase Invoice`
		where docstatus = 1 {clause}
		order by posting_date desc, creation desc limit %(limit)s
		""",
		params,
		as_dict=True,
	)
	sales_invoices = frappe.db.sql(
		f"""
		select posting_date, company, name as reference, grand_total
		from `tabSales Invoice`
		where docstatus = 1 {clause}
		order by posting_date desc, creation desc limit %(limit)s
		""",
		params,
		as_dict=True,
	)

	rows = []
	for p in payments:
		rows.append({
			"date": p.posting_date,
			"type": "Payment Received" if p.payment_type == "Receive" else "Payment Made",
			"company": p.company,
			"reference": p.reference,
			"amount": flt(p.received_amount if p.payment_type == "Receive" else p.paid_amount),
		})
	for p in purchase_invoices:
		rows.append({
			"date": p.posting_date, "type": "Expense", "company": p.company,
			"reference": p.reference, "amount": flt(p.grand_total),
		})
	for s in sales_invoices:
		rows.append({
			"date": s.posting_date, "type": "Invoice", "company": s.company,
			"reference": s.reference, "amount": flt(s.grand_total),
		})

	rows.sort(key=lambda r: r["date"] or getdate(nowdate()), reverse=True)
	return rows[:limit]


@frappe.whitelist()
def group_summary(company=None, fiscal_year=None):
	_require_read_permission()
	fiscal_year, start, end = _fiscal_year_bounds(fiscal_year)
	today = getdate(nowdate())
	period_end = min(end, today)

	revenue_ytd = _root_type_sum("Income", start, period_end, company)
	expenses_ytd = _root_type_sum("Expense", start, period_end, company)
	accounts_receivable = _accounts_receivable(company)

	return {
		"company": company,
		"fiscal_year": fiscal_year,
		"period_start": start,
		"period_end": period_end,
		"revenue_ytd": revenue_ytd,
		"expenses_ytd": expenses_ytd,
		"net_profit_ytd": revenue_ytd - expenses_ytd,
		"accounts_receivable": accounts_receivable,
		"cash_position": _cash_position(company),
		"overdue_payables": _overdue_payables(company),
		"ar_aging": _ar_aging(company),
		"revenue_by_company": _revenue_by_company(start, period_end) if not company else None,
		"recent_transactions": _recent_transactions(company),
	}
