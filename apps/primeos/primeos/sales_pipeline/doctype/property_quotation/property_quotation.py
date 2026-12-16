# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from primeos.sales_pipeline.discount_approval import check_discount_authority


class PropertyQuotation(Document):
	def validate(self):
		self.final_price = flt(self.quoted_price) - flt(self.discount_amount)
		if self.final_price < 0:
			frappe.throw(_("Discount Amount cannot exceed Quoted Price."))

		if flt(self.discount_amount) <= 0:
			self.discount_status = "No Discount"
			self.discount_approved_by = None
			return

		old_discount = None if self.is_new() else frappe.db.get_value(
			"Property Quotation", self.name, "discount_amount"
		)
		if self.discount_status == "Approved" and old_discount is not None and flt(old_discount) != flt(self.discount_amount):
			# The discount amount changed after approval — re-require approval rather than
			# silently keeping a stale approver's sign-off on a different number.
			self.discount_status = "Pending Approval"
			self.discount_approved_by = None

		if self.discount_status == "Approved":
			return

		if self.discount_status != "Pending Approval":
			self.discount_status = "Pending Approval"

	@frappe.whitelist()
	def approve_discount(self):
		check_discount_authority(frappe.session.user, self.quoted_price, self.discount_amount)
		self.db_set("discount_status", "Approved")
		self.db_set("discount_approved_by", frappe.session.user)

	@frappe.whitelist()
	def reject_discount(self):
		# Rejecting is the same decision as approving, so it needs the same authority; without
		# this, any user who could read the quotation could reject its discount over the API.
		check_discount_authority(frappe.session.user, self.quoted_price, self.discount_amount)
		self.db_set("discount_status", "Rejected")
		self.db_set("discount_approved_by", None)
