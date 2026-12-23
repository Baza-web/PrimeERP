# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from primeos.prime_os.access import stored
from primeos.sales_pipeline.discount_approval import check_discount_authority

# What an approval was given for. A change to any of these voids it: also a demo price that turned out to
# be the real one, for the approval was given on a figure nobody meant.
APPROVED_FOR = ["customer", "property_unit", "quoted_price", "discount_amount", "price_is_demo"]


class PropertyQuotation(Document):
	def validate(self):
		# every save takes the home's price of the day (quoted_price is fetched from it), and with it
		# whether that price is a demo
		self.price_is_demo = cint(frappe.db.get_value("Property Unit", self.property_unit, "price_is_demo")) if self.property_unit else 0
		if flt(self.discount_amount) < 0:
			frappe.throw(_("Discount Amount cannot be negative."))
		self.final_price = flt(self.quoted_price) - flt(self.discount_amount)
		if self.final_price < 0:
			frappe.throw(_("Discount Amount cannot exceed Quoted Price."))

		if flt(self.discount_amount) <= 0:
			self.discount_status = "No Discount"
			self.discount_approved_by = None
			return

		# Approval is only ever granted by approve_discount() (which writes straight to the database),
		# so the status arriving on a save is never trusted: discount_status is read-only in the form,
		# but the API would otherwise accept "Approved" from anyone who can save a quotation. An
		# approval survives a save only if it is already on record for this exact customer, unit,
		# price and discount; changing any of them means it has to be approved again.
		previous = None if self.is_new() else frappe.db.get_value(
			"Property Quotation", self.name, APPROVED_FOR + ["discount_status", "discount_approved_by"], as_dict=True,
		)
		if previous and previous.discount_status in ("Approved", "Rejected") and all(
			(flt(previous[f]) == flt(self.get(f))) if f in ("quoted_price", "discount_amount", "price_is_demo") else (previous[f] == self.get(f))
			for f in APPROVED_FOR
		):
			# a decision stands, either way, until the deal it was made on changes
			self.discount_status = previous.discount_status
			self.discount_approved_by = previous.discount_approved_by
			return

		self.discount_status = "Pending Approval"
		self.discount_approved_by = None

	@frappe.whitelist(methods=["POST"])
	def approve_discount(self, expected_price=None, expected_discount=None):
		self._decide_discount("Approved", expected_price, expected_discount)

	@frappe.whitelist(methods=["POST"])
	def reject_discount(self, expected_price=None, expected_discount=None):
		self._decide_discount("Rejected", expected_price, expected_discount)

	def _decide_discount(self, decision, expected_price=None, expected_discount=None):
		# Decided on the stored record, never on the copy the caller sent (see access.stored): the
		# authority check has to see the real price and discount. Rejecting is the same decision
		# as approving, so it needs the same authority.
		doc = stored(self, lock=True)
		if doc.discount_status != "Pending Approval":
			frappe.throw(_("This quotation's discount is {0}, not Pending Approval.").format(doc.discount_status))
		# The screen sends the figures the approver was shown. If the quotation was edited since,
		# they would be deciding on numbers they never saw.
		for shown, actual in ((expected_price, doc.quoted_price), (expected_discount, doc.discount_amount)):
			if shown not in (None, "") and flt(shown) != flt(actual):
				frappe.throw(_("This quotation was changed after you opened it. Reload and review it again."))
		check_discount_authority(frappe.session.user, doc.quoted_price, doc.discount_amount)
		doc.db_set("discount_status", decision)
		doc.db_set("discount_approved_by", frappe.session.user if decision == "Approved" else None)
		self.discount_status, self.discount_approved_by = doc.discount_status, doc.discount_approved_by
