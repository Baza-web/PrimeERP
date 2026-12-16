# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

TERMINAL_STATUSES = {"Sold", "Handed Over"}


class PropertyUnit(Document):
	def validate(self):
		self.validate_status_is_not_reversed()
		if self.unit_type:
			unit_type_project = frappe.db.get_value("Unit Type", self.unit_type, "project")
			if unit_type_project and self.project and unit_type_project != self.project:
				frappe.throw(_("Unit Type {0} belongs to a different project ({1}).").format(
					self.unit_type, unit_type_project
				))

	def validate_status_is_not_reversed(self):
		if self.is_new():
			return
		old_status = frappe.db.get_value("Property Unit", self.name, "status")
		if old_status in TERMINAL_STATUSES and self.status != old_status:
			frappe.throw(_(
				"This unit is already {0}, a terminal state — it cannot be changed back directly. "
				"Record a correction as a remark instead, per PRIME OS's never-delete/reverse rule."
			).format(old_status))

	# Not @frappe.whitelist: an internal state transition driven by the Reservation / Sales Agreement
	# controllers. Frappe's run_doc_method only checks *read* on the doc, and db_set skips write checks,
	# so whitelisting it would let any reader flip a unit's status over the API.
	def reserve(self, reservation_name):
		"""Atomic Available -> Reserved transition (DATABASE_ARCHITECTURE.md §3).

		Locks this unit's row with SELECT ... FOR UPDATE inside the current DB transaction so two
		concurrent Reservation inserts cannot both succeed for the same unit — the second caller
		blocks until the first commits, then sees the now-Reserved status and is rejected. This is
		the hard database-level guarantee the master spec requires, in Frappe's own idiom rather
		than a raw SQL unique constraint.
		"""
		locked_status = frappe.db.sql(
			"SELECT status FROM `tabProperty Unit` WHERE name=%s FOR UPDATE",
			self.name,
		)[0][0]
		if locked_status != "Available":
			frappe.throw(_(
				"{0} is no longer Available (current status: {1}) — it cannot be reserved. "
				"Someone else may have just reserved or sold it."
			).format(self.name, locked_status))

		self.db_set("status", "Reserved")
		self.db_set("active_reservation", reservation_name)

	def release(self, expected_reservation_name):  # internal only, see reserve()
		"""Reserved -> Available, only by the Reservation that holds the lock (cancel/expiry)."""
		if self.active_reservation != expected_reservation_name:
			frappe.throw(_(
				"{0} is not held by reservation {1} (currently held by {2})."
			).format(self.name, expected_reservation_name, self.active_reservation or "none"))
		if self.status != "Reserved":
			frappe.throw(_("{0} is not currently Reserved (status: {1}).").format(self.name, self.status))
		self.db_set("status", "Available")
		self.db_set("active_reservation", None)

	def mark_sold(self, expected_reservation_name):  # internal only, see reserve()
		"""Reserved -> Sold, only by the Reservation that holds the lock (agreement signed)."""
		if self.active_reservation != expected_reservation_name:
			frappe.throw(_(
				"{0} is not held by reservation {1} (currently held by {2})."
			).format(self.name, expected_reservation_name, self.active_reservation or "none"))
		if self.status != "Reserved":
			frappe.throw(_("{0} is not currently Reserved (status: {1}).").format(self.name, self.status))
		self.db_set("status", "Sold")
