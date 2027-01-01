# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

TERMINAL_STATUSES = {"Sold", "Handed Over"}


class PropertyUnit(Document):
	def on_trash(self):
		from primeos.property import family, offer

		# a private page of a home that is gone shows nothing: it goes with the home
		links = frappe.get_all("Buyer Link", filters={"property_unit": self.name}, pluck="name")
		frappe.db.delete("Buyer Link", {"name": ["in", links]})
		frappe.db.delete("Buyer Link Home", {"parent": ["in", links]})
		frappe.db.delete("Buyer Link Home", {"property_unit": self.name})
		offer.forget({"property_unit": self.name})
		for doctype in ("Hold Request", "Family Opinion", "Home Look"):
			frappe.db.delete(doctype, {"property_unit": self.name})
		family.forget(links)
		for field in ("first_choice", "second_choice"):
			frappe.db.set_value("Client Meeting", {field: self.name}, field, None, update_modified=False)

	def validate(self):
		self.validate_status_is_not_reversed()
		self.edited_home_is_not_sample_data()
		# Where the unit sits in the building (the Studio draws the building from these). Text, not
		# Int, because the ground floor is 0 and an empty floor means "not placed" (see studio.py).
		from primeos.property.studio import clean_floor

		self.floor_no = clean_floor(self.get("floor_no"))
		self.tower = (self.get("tower") or "").strip()
		if self.unit_type:
			unit_type_project = frappe.db.get_value("Unit Type", self.unit_type, "project")
			if unit_type_project and self.project and unit_type_project != self.project:
				frappe.throw(_("Unit Type {0} belongs to a different project ({1}).").format(
					self.unit_type, unit_type_project
				))

	def edited_home_is_not_sample_data(self):
		"""Once a person sets a sample home's price, size, type or view, it is their figure: the
		"Sample data" label goes, and nothing that tidies sample data will touch the home again."""
		if self.is_new() or not self.get("is_sample_data"):
			return
		fields = ("list_price", "size_sqft", "unit_type", "view")
		old = frappe.db.get_value("Property Unit", self.name, fields, as_dict=True)
		if old and any((self.get(f) or None) != (old.get(f) or None) for f in fields):
			self.is_sample_data = 0

	def validate_status_is_not_reversed(self):
		if self.is_new():
			self.peak_list_price = flt(self.list_price)
			self.price_is_demo = 1 if self.flags.demo_price and self.peak_list_price else 0
			self.status_is_demo = 0
			return
		old = frappe.db.get_value(
			"Property Unit", self.name, ["status", "active_reservation", "list_price", "peak_list_price", "price_is_demo", "status_is_demo"],
			as_dict=True,
		)
		if old.status in TERMINAL_STATUSES and self.status != old.status:
			frappe.throw(_(
				"This unit is already {0}, a terminal state — it cannot be changed back directly. "
				"Record a correction as a remark instead, per PRIME OS's never-delete/reverse rule."
			).format(old.status))
		# Status and the reservation holding the unit move only through a Reservation, a Sales
		# Agreement or a Handover (reserve / release / mark_sold below write them directly). A save
		# that changed either would leave the unit and those records out of step: a Reserved unit
		# set back to Available could be reserved twice.
		if self.status != old.status:
			frappe.throw(_(
				"A unit's status changes when it is reserved, sold or handed over, not by editing the unit."
			))
		if (self.active_reservation or None) != (old.active_reservation or None):
			frappe.throw(_("Active Reservation is set by the reservation itself and cannot be edited."))
		# A home only shown as sold or reserved for a demo (property/demo_sales.py) is really still to
		# sell: its price follows the rules of an available home. Never taken from the save itself.
		self.status_is_demo = old.status_is_demo
		if old.status_is_demo:
			old.status = "Available"
		# A demo price was never the developer's. The first real figure replaces it whatever it is,
		# with no discount to approve, also while the home is only held: no agreement can be drawn up
		# on a demo price, so nothing rests on it yet. Whether a price is a demo is never taken from
		# the save itself, or anybody could call a real price a demo and cut it unseen.
		repriced = flt(self.list_price) != flt(old.list_price)
		if old.price_is_demo and old.status in ("Available", "Reserved"):
			demo = self.flags.demo_price or not (repriced or self.flags.real_price)
			self.price_is_demo = 1 if demo and flt(self.list_price) else 0
			self.peak_list_price = flt(self.list_price)
			return
		self.price_is_demo = old.price_is_demo
		if self.flags.demo_price and repriced:
			if flt(old.list_price) or flt(old.peak_list_price) or old.status in TERMINAL_STATUSES:
				frappe.throw(_("{0} has a real price, which a demo price does not replace.").format(self.name))
			self.price_is_demo = 1
		# The list price is the floor a sale is checked against and the base its discount approval
		# was given on, so it is fixed from the moment the unit is reserved. A home that never had a
		# price may get its first one while it is held: no agreement can be drawn up without one.
		first = old.status == "Reserved" and not flt(old.list_price) and not flt(old.peak_list_price)
		if old.status != "Available" and not first and flt(self.list_price) != flt(old.list_price):
			frappe.throw(_(
				"The list price cannot be changed while the unit is {0}. Enter a reduction as a "
				"discount on the quotation or agreement instead."
			).format(old.status))
		# Lowering the list price is a discount on every future sale of the unit, so it needs the
		# same authority as a discount of that size, measured from the highest price the unit has
		# carried: otherwise a run of small cuts, each within authority, could take it anywhere.
		# Raising it, or setting a first price, needs nothing.
		peak = max(flt(old.peak_list_price), flt(old.list_price))
		if peak > 0 and flt(self.list_price) < flt(old.list_price):
			from primeos.sales_pipeline.discount_approval import check_discount_authority

			check_discount_authority(frappe.session.user, peak, peak - flt(self.list_price))
		self.peak_list_price = max(peak, flt(self.list_price))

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
		locked_status, demo = frappe.db.sql(
			"SELECT status, status_is_demo FROM `tabProperty Unit` WHERE name=%s FOR UPDATE",
			self.name,
		)[0]
		# a home only shown as sold or reserved for a demo is free: the real reservation takes over
		if locked_status != "Available" and not demo:
			frappe.throw(_(
				"{0} is no longer Available (current status: {1}) — it cannot be reserved. "
				"Someone else may have just reserved or sold it."
			).format(self.name, locked_status))

		self.db_set("status", "Reserved")
		self.db_set("status_is_demo", 0)
		self.db_set("active_reservation", reservation_name)

	def _lock_and_refresh(self):
		"""Take this unit's row lock and read its latest status and holder, as reserve() does, so
		a release or sale decides on the current state rather than the one loaded earlier."""
		row = frappe.db.get_value(
			"Property Unit", self.name, ["status", "active_reservation"], as_dict=True, for_update=True
		)
		self.status, self.active_reservation = row.status, row.active_reservation

	def release(self, expected_reservation_name):  # internal only, see reserve()
		"""Reserved -> Available, only by the Reservation that holds the lock (cancel/expiry)."""
		self._lock_and_refresh()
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
		self._lock_and_refresh()
		if self.active_reservation != expected_reservation_name:
			frappe.throw(_(
				"{0} is not held by reservation {1} (currently held by {2})."
			).format(self.name, expected_reservation_name, self.active_reservation or "none"))
		if self.status != "Reserved":
			frappe.throw(_("{0} is not currently Reserved (status: {1}).").format(self.name, self.status))
		self.db_set("status", "Sold")
