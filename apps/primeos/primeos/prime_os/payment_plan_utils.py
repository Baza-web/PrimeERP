# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import add_months, cint, flt, getdate, nowdate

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
