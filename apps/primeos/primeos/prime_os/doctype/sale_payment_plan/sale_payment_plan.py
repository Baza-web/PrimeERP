# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from primeos.prime_os.payment_plan_utils import validate_installments_sum_to_100


class SalePaymentPlan(Document):
	def validate(self):
		validate_installments_sum_to_100(self)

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
