# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from primeos.prime_os.access import set_derived_company


class SalesTarget(Document):
	def validate(self):
		set_derived_company(self, "sales_agent", "Sales Agent")
		if getdate(self.period_end) < getdate(self.period_start):
			frappe.throw(_("Period End cannot be before Period Start."))
		self.refresh_achieved()

	def refresh_achieved(self):
		agreements = frappe.get_all(
			"Sales Agreement",
			filters={
				"sales_agent": self.sales_agent,
				"docstatus": 1,
				"agreement_date": ["between", [self.period_start, self.period_end]],
			},
			fields=["sale_price", "discount_amount"],
		)
		self.achieved_units = len(agreements)
		self.achieved_value = sum(flt(a.sale_price) - flt(a.discount_amount) for a in agreements)

	@frappe.whitelist()
	def refresh(self):
		self.refresh_achieved()
		self.save()
