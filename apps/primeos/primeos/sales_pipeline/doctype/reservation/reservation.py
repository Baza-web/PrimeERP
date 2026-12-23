# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, nowdate

from primeos.prime_os.access import set_derived_company, stored

OPEN_STATUSES = {"Active"}


class Reservation(Document):
	def validate(self):
		set_derived_company(self, "property_unit", "Property Unit")
		if self.is_new():
			self.status = "Active"
		else:
			# The unit's Reserved state was taken for this unit when the reservation was created, and
			# status only moves through cancel_reservation / mark_expired / a signed agreement (each
			# of which also moves the unit). Both fields are read-only in the form; this stops the
			# API from changing them and leaving the unit and the reservation out of step.
			# The customer is fixed too: agreements, and the two-homes rule for customisation, rely on
			# whose reservation it is.
			for field, label in (
				("property_unit", _("Property Unit")), ("status", _("Status")),
				("customer", _("Customer")), ("company", _("Company")),
			):
				if self.has_value_changed(field):
					frappe.throw(_("{0} cannot be changed on an existing reservation.").format(label))
		if getdate(self.expiry_date) < getdate(self.reserved_on):
			frappe.throw(_("Expiry Date cannot be before Reserved On."))
		if self.quotation:
			quote = frappe.db.get_value(
				"Property Quotation", self.quotation,
				["property_unit", "customer", "discount_status", "status", "valid_till"], as_dict=True,
			)
			if not quote:
				frappe.throw(_("Quotation {0} does not exist.").format(self.quotation))
			if quote.property_unit != self.property_unit or quote.customer != self.customer:
				# says nothing about what the quotation is for: it may be another company's
				frappe.throw(_("Quotation {0} is not for this unit and customer.").format(self.quotation))
			if self.is_new() and quote.status in ("Rejected", "Expired"):
				frappe.throw(_("Quotation {0} is {1}.").format(self.quotation, quote.status))
			# Checked when the quotation is first put on the reservation, against the real date as
			# well as Reserved On, so a back-dated reservation cannot revive a lapsed quotation.
			attaching = self.is_new() or self.has_value_changed("quotation")
			if attaching and quote.valid_till and getdate(quote.valid_till) < max(getdate(self.reserved_on), getdate()):
				frappe.throw(_("Quotation {0} was valid until {1}. Raise a new quotation.").format(
					self.quotation, frappe.format(quote.valid_till, {"fieldtype": "Date"})
				))
			discount_status = quote.discount_status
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
			# No commit here: it would keep whatever else this request had done before it failed.
			frappe.delete_doc("Reservation", self.name, ignore_permissions=True, force=True)
			raise

	@frappe.whitelist(methods=["POST"])
	def cancel_reservation(self):
		self.status = stored(self, lock=True)._release("Cancelled")

	@frappe.whitelist(methods=["POST"])
	def mark_expired(self):
		self.status = stored(self, lock=True)._release("Expired")

	def _release(self, new_status):
		# Callers pass the stored, write-checked, locked record (access.stored): run_doc_method only
		# checks read and runs on the caller's copy, and db_set below has no permission check of its
		# own. The lock makes a double cancel run one after the other.
		if self.status not in OPEN_STATUSES:
			frappe.throw(_("Reservation {0} is already {1}.").format(self.name, self.status))
		draft = frappe.db.get_value("Sales Agreement", {"reservation": self.name, "docstatus": 0}, for_update=True)
		if draft:
			frappe.throw(_(
				"Draft agreement {0} is drawn up on this reservation. Discard the draft first."
			).format(draft))
		unit = frappe.get_doc("Property Unit", self.property_unit)
		unit.release(self.name)
		self.db_set("status", new_status)
		return new_status

	def mark_converted(self):
		"""Called by Sales Agreement on submit — not meant to be invoked directly by a user, so it is
		deliberately not @frappe.whitelist (that would let any reader mark a reservation Converted)."""
		if self.status not in OPEN_STATUSES:
			frappe.throw(_("Reservation {0} is already {1}.").format(self.name, self.status))
		self.db_set("status", "Converted")


def _tell_released(doc):
	"""Whoever made the hold hears that the home is on sale again."""
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	if doc.owner in ("Administrator", "Guest"):
		return
	enqueue_create_notification([doc.owner], {
		"type": "Alert", "document_type": "Reservation", "document_name": doc.name,
		"subject": _("{0} ran out on {1}. {2} is on sale again.").format(
			doc.name, frappe.format(doc.expiry_date, "Date"), doc.property_unit),
	}, dedupe_on=["document_type", "document_name", "subject"])


def expire_lapsed():
	"""Daily: a reservation whose expiry date has passed no longer holds its home, which goes back
	on sale. One with a draft agreement drawn up on it is left alone: the sale is under way, and a
	person decides. To hold a home longer, move the reservation's expiry date."""
	lapsed = frappe.get_all(
		"Reservation", filters={"status": "Active", "expiry_date": ["<", nowdate()]}, pluck="name", order_by="name"
	)
	drafted = set(
		frappe.get_all("Sales Agreement", filters={"docstatus": 0, "reservation": ["in", lapsed]}, pluck="reservation")
	) if lapsed else set()
	expired = []
	for name in lapsed:
		if name in drafted:
			continue
		frappe.db.savepoint("expire_reservation")
		try:
			doc = frappe.get_doc("Reservation", name)
			doc.mark_expired()
			expired.append(name)
			_tell_released(doc)
		except Exception:
			# this one stays as it was; the rest must still be looked at
			frappe.db.rollback(save_point="expire_reservation")
			frappe.log_error(f"Reservation {name} could not be expired")
	return expired
