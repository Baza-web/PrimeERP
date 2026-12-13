# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from primeos.prime_os.payment_plan_utils import resolve_installment_due_date, validate_installments_sum_to_100


class SalePaymentPlan(Document):
	def validate(self):
		validate_installments_sum_to_100(self)

	@frappe.whitelist()
	def resolve_due_dates(self):
		"""DATABASE_ARCHITECTURE.md §4: compute each row's amount from percent_of_price, and its
		due_date from anchor_date for calendar-month rows, or from the row's own milestone for
		Construction Milestone rows (see resolve_installment_due_date)."""
		if not self.anchor_date:
			frappe.throw(_("Set Anchor Date before resolving due dates."))

		for row in self.installments:
			row.amount = flt(row.percent_of_price) / 100 * flt(self.total_price)
			if row.due_date_basis == "Construction Milestone" and not row.milestone:
				frappe.throw(
					_("Row {0}: set Construction Milestone before resolving due dates.").format(row.idx)
				)
			row.due_date = resolve_installment_due_date(
				self.anchor_date, row.installment_no, row.due_date_basis, row.milestone
			)

		self.save()
		return self.installments

	@frappe.whitelist()
	def record_payment(self, installment_row_name, payment_entry):
		"""Manual reconciliation (DATABASE_ARCHITECTURE.md §4): staff pick the ERPNext Payment
		Entry that pays a given installment row; automated bank-statement matching is out of
		scope. The row's paid_amount is taken from the Payment Entry itself, never from the caller,
		so this can't be used to mark a row paid without a real submitted payment."""
		pe = frappe.get_doc("Payment Entry", payment_entry)
		if pe.docstatus != 1:
			frappe.throw(_("{0} is not submitted.").format(payment_entry))

		row = next((r for r in self.installments if r.name == installment_row_name), None)
		if not row:
			frappe.throw(_("Installment row {0} not found on this plan.").format(installment_row_name))

		row.linked_payment_entry = payment_entry
		row.paid_amount = pe.paid_amount
		self.save()
		return row

	@frappe.whitelist()
	def copy_from_template(self):
		"""DATABASE_ARCHITECTURE.md §4: a Sale Payment Plan is created per sale by copying a
		template's rows onto the record, then freely edited for that one customer — the
		template itself is never changed by this."""
		if not self.template:
			frappe.throw(_("Select a template first."))

		template = frappe.get_doc("Payment Plan Template", self.template)
		self.installments = []
		for row in template.installments:
			self.append(
				"installments",
				{
					"installment_no": row.installment_no,
					"period_label": row.period_label,
					"percent_of_price": row.percent_of_price,
					"due_date_basis": row.due_date_basis,
				},
			)
		return self.installments
