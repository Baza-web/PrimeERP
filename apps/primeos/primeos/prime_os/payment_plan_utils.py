# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_months, cint, flt, fmt_money, getdate, nowdate

TOLERANCE = 0.01  # absorbs rounding, per DATABASE_ARCHITECTURE.md §4


def validate_installments_sum_to_100(doc):
	if not doc.installments:
		frappe.throw(_("Add at least one installment row."))

	for row in doc.installments:
		if flt(row.percent_of_price) < 0:
			frappe.throw(
				_("Row {0} ({1}): % of Price cannot be negative.").format(row.idx, row.period_label)
			)

	total = sum(flt(row.percent_of_price) for row in doc.installments)
	if abs(total - 100) > TOLERANCE:
		frappe.throw(_("Installment percentages must sum to 100% (currently {0}%).").format(flt(total, 2)))


def resolve_installment_due_date(anchor_date, installment_no, due_date_basis, milestone=None):
	"""BRD.md item 13: calendar-month anchoring is implemented. For Construction Milestone basis
	(Phase 4), the due date is the milestone's actual_completion_date once it is complete, else its
	target_date, so an unfinished milestone's row still shows a planning date instead of staying
	blank. Which basis is the default remains a business decision to confirm (BRD.md item 13)."""
	if due_date_basis == "Construction Milestone":
		if not milestone:
			return None
		actual, target = frappe.db.get_value(
			"Construction Milestone", milestone, ["actual_completion_date", "target_date"]
		)
		return getdate(actual) if actual else (getdate(target) if target else None)
	return add_months(getdate(anchor_date), cint(installment_no) - 1)


def split_total(total, percents):
	"""Each instalment's share of `total`, to the cent, adding up to exactly `total`: the last one
	takes what rounding leaves (three times 33.33% is not the whole price)."""
	total = flt(total)
	shares = [flt(flt(p) / 100 * total, 2) for p in percents]
	if shares:
		shares[-1] = flt(total - sum(shares[:-1]), 2)
	return shares


def move_milestone_due_dates(milestone):
	"""A construction stage was moved or finished: the instalments due with it, on every sale's plan
	and not yet paid in full, get the stage's date. Without this a buyer would stay "not due" after
	the stage is done, or "overdue" on a stage that was put back. Written directly: whoever updates
	a stage has no right to the customers' plans, and nothing else on them changes."""
	due = resolve_installment_due_date(None, None, "Construction Milestone", milestone)
	rows = frappe.get_all(
		"Payment Plan Installment Row",
		filters={"parenttype": "Sale Payment Plan", "due_date_basis": "Construction Milestone", "milestone": milestone},
		fields=["name", "parent", "due_date", "amount", "paid_amount"],
	)
	moved = [
		r for r in rows
		if flt(r.paid_amount) < flt(r.amount) - TOLERANCE and (getdate(r.due_date) if r.due_date else None) != due
	]
	for row in moved:
		frappe.db.set_value("Payment Plan Installment Row", row.name, "due_date", due, update_modified=False)
	for plan in {r.parent for r in moved}:
		frappe.clear_document_cache("Sale Payment Plan", plan)
	return len(moved)


def is_overdue(row, today=None):
	"""Money is still owed on an instalment whose day has passed, whether nothing or only part of
	it was paid. What is chased and what is counted as overdue go by this, not by the status:
	"Partially Paid" says how much came in, not whether the rest is late."""
	late = row.due_date and getdate(row.due_date) < getdate(today or nowdate())
	return bool(late) and flt(row.paid_amount) < flt(row.amount) - TOLERANCE


def installment_status(row, today=None):
	"""DATABASE_ARCHITECTURE.md §4 Collections: Pending / Overdue / Partially Paid / Paid,
	computed from paid_amount vs amount and due_date vs today — never stored, so it can't go stale."""
	today = getdate(today or nowdate())
	paid = flt(row.paid_amount)
	amount = flt(row.amount)

	if paid <= TOLERANCE:
		if row.due_date and getdate(row.due_date) < today:
			return "Overdue"
		return "Pending"
	if paid >= amount - TOLERANCE:
		return "Paid"
	return "Partially Paid"


def money(amount, company):
	"""An amount as it is written in that company's own currency (not the site's default one)."""
	return fmt_money(flt(amount), currency=frappe.get_cached_value("Company", company, "default_currency"))
