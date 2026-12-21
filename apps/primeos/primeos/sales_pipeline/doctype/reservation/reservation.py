# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate

from primeos.prime_os.access import set_derived_company

OPEN_STATUSES = {"Active"}


class Reservation(Document):
	def validate(self):
		set_derived_company(self, "property_unit", "Property Unit")
		if getdate(self.expiry_date) < getdate(self.reserved_on):
			frappe.throw(_("Expiry Date cannot be before Reserved On."))
		if self.quotation:
			discount_status = frappe.db.get_value("Property Quotation", self.quotation, "discount_status")
			if discount_status == "Pending Approval":
				frappe.throw(_("Quotation {0}'s discount is still Pending Approval.").format(self.quotation))
			if discount_status == "Rejected":
				frappe.throw(_("Quotation {0}'s discount was Rejected — revise it before reserving.").format(
					self.quotation
				))

	def after_insert(self):
		# The atomic Available -> Reserved guarantee lives on Property Unit itself
		# (DATABASE_ARCHITECTURE.md §3) — this just invokes it and surfaces the failure as this
		# Reservation's own insert failing, so a lost race never leaves an orphaned Reservation.
		unit = frappe.get_doc("Property Unit", self.property_unit)
		try:
			unit.reserve(self.name)
		except Exception:
			frappe.delete_doc("Reservation", self.name, ignore_permissions=True, force=True)
			frappe.db.commit()
			raise

	@frappe.whitelist()
	def cancel_reservation(self):
		# run_doc_method only checks read, and _release() uses db_set (no write check of its own).
		self.check_permission("write")
		self._release("Cancelled")

	@frappe.whitelist()
	def mark_expired(self):
		self.check_permission("write")
		self._release("Expired")

	def _release(self, new_status):
		if self.status not in OPEN_STATUSES:
			frappe.throw(_("Reservation {0} is already {1}.").format(self.name, self.status))
		unit = frappe.get_doc("Property Unit", self.property_unit)
		unit.release(self.name)
		self.db_set("status", new_status)

	def mark_converted(self):
		"""Called by Sales Agreement on submit — not meant to be invoked directly by a user, so it is
		deliberately not @frappe.whitelist (that would let any reader mark a reservation Converted)."""
		if self.status not in OPEN_STATUSES:
			frappe.throw(_("Reservation {0} is already {1}.").format(self.name, self.status))
		self.db_set("status", "Converted")
