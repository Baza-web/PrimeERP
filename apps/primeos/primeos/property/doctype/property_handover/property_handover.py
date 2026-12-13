# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

HANDED_OVER_STATUS = "Handed Over"


class PropertyHandover(Document):
	def validate(self):
		self._fetch_from_sales_agreement()
		self._check_no_duplicate_handover()
		if self.status == HANDED_OVER_STATUS:
			self._validate_ready_for_handover()

	def _fetch_from_sales_agreement(self):
		agreement = frappe.db.get_value(
			"Sales Agreement",
			self.sales_agreement,
			["docstatus", "property_unit", "customer", "company"],
			as_dict=True,
		)
		if not agreement:
			frappe.throw(_("Sales Agreement {0} does not exist.").format(self.sales_agreement))
		if agreement.docstatus != 1:
			frappe.throw(_(
				"Sales Agreement {0} is not signed (submitted) — a unit cannot be scheduled for "
				"handover until its sale is confirmed."
			).format(self.sales_agreement))
		# The agreement is the single source of truth for these three, same as it is for every
		# other document (Sale Payment Plan, Commission Entry) built on top of it — never let a
		# handover drift from the sale it is for.
		self.property_unit = agreement.property_unit
		self.customer = agreement.customer
		self.company = agreement.company

	def _check_no_duplicate_handover(self):
		existing = frappe.db.get_value(
			"Property Handover", {"sales_agreement": self.sales_agreement, "name": ("!=", self.name or "")}, "name"
		)
		if existing:
			frappe.throw(_(
				"Sales Agreement {0} already has a Property Handover record: {1}."
			).format(self.sales_agreement, existing))

	def _validate_ready_for_handover(self):
		open_defects = [d for d in self.defects if d.status != "Rectified"]
		if open_defects:
			frappe.throw(_(
				"{0} defect(s) are still open — rectify every item on the snag list before marking "
				"this unit Handed Over."
			).format(len(open_defects)))
		if not self.keys_issued:
			frappe.throw(_("Keys must be marked as issued before this unit can be marked Handed Over."))
		if not self.handover_date:
			self.handover_date = frappe.utils.nowdate()

	def on_update(self):
		if self.status == HANDED_OVER_STATUS:
			unit_status = frappe.db.get_value("Property Unit", self.property_unit, "status")
			if unit_status != HANDED_OVER_STATUS:
				frappe.db.set_value("Property Unit", self.property_unit, "status", HANDED_OVER_STATUS)
