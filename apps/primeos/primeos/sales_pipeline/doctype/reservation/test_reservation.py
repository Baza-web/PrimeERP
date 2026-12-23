# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today


class TestReservation(FrappeTestCase):
	def setUp(self):
		self.project = frappe.get_all("Project", limit=1)[0].name
		self.company = frappe.get_all("Company", limit=1)[0].name
		self.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test RES Customer", "customer_type": "Individual",
			# Explicit, not left to the site's global "customer_group" default: that default can
			# point at the group-type tree root ("All Customer Groups") rather than a leaf, which
			# ERPNext's own Customer.validate_customer_group() rejects.
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert()
		self.unit_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": "Test RES Type", "project": self.project,
			"kind": "Apartment", "size_sqft": 600, "unit_count": 3,
		}).insert()
		self.unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TRES-{frappe.generate_hash(length=6)}", "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name, "list_price": 10_000_000,
		}).insert()

	def tearDown(self):
		# Match by name *pattern*, not just this instance's exact id — self-healing against any
		# "Test RES Customer - N" duplicate Frappe's own auto-rename-on-collision could otherwise
		# leave behind across separate test-runner invocations.
		for name in frappe.get_all("Reservation", filters={"customer": ["like", "Test RES Customer%"]}, pluck="name"):
			doc = frappe.get_doc("Reservation", name)
			if doc.status == "Active":
				frappe.get_doc("Property Unit", doc.property_unit).release(doc.name)
			frappe.delete_doc("Reservation", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Property Quotation", filters={"customer": ["like", "Test RES Customer%"]}, pluck="name"):
			frappe.delete_doc("Property Quotation", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Property Unit", filters={"unit_code": ["like", "TRES-%"]}, pluck="name"):
			frappe.delete_doc("Property Unit", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Unit Type", filters={"type_name": ["like", "Test RES Type%"]}, pluck="name"):
			frappe.delete_doc("Unit Type", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Customer", filters={"customer_name": "Test RES Customer"}, pluck="name"):
			frappe.delete_doc("Customer", name, force=True, ignore_permissions=True)
		frappe.db.commit()

	def make_reservation(self, **kwargs):
		data = {
			"doctype": "Reservation", "property_unit": self.unit.name, "customer": self.customer.name,
			"reserved_on": today(), "expiry_date": add_days(today(), 14),
		}
		data.update(kwargs)
		return frappe.get_doc(data).insert()

	def test_reservation_reserves_the_unit_atomically(self):
		res = self.make_reservation()
		unit = frappe.get_doc("Property Unit", self.unit.name)
		self.assertEqual(unit.status, "Reserved")
		self.assertEqual(unit.active_reservation, res.name)

	def test_second_reservation_on_same_unit_fails_and_leaves_no_orphan(self):
		self.make_reservation()
		with self.assertRaises(frappe.ValidationError):
			self.make_reservation()
		count = frappe.db.count("Reservation", {"property_unit": self.unit.name})
		self.assertEqual(count, 1)

	def test_expiry_before_reserved_on_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.make_reservation(reserved_on=today(), expiry_date=add_days(today(), -1))

	def test_cancel_releases_unit(self):
		res = self.make_reservation()
		res.cancel_reservation()
		unit = frappe.get_doc("Property Unit", self.unit.name)
		self.assertEqual(unit.status, "Available")
		self.assertFalse(unit.active_reservation)
		res.reload()
		self.assertEqual(res.status, "Cancelled")

	def test_reserving_against_a_pending_approval_quotation_is_blocked(self):
		quotation = frappe.get_doc({
			"doctype": "Property Quotation", "customer": self.customer.name, "property_unit": self.unit.name,
			"company": self.company, "quoted_price": 10_000_000, "discount_amount": 500_000,
		}).insert()
		self.assertEqual(quotation.discount_status, "Pending Approval")
		with self.assertRaises(frappe.ValidationError):
			self.make_reservation(quotation=quotation.name)

	def test_cannot_cancel_an_already_cancelled_reservation(self):
		res = self.make_reservation()
		res.cancel_reservation()
		with self.assertRaises(frappe.ValidationError):
			res.cancel_reservation()

	def test_a_reservation_past_its_date_lets_the_home_go_by_itself(self):
		from primeos.sales_pipeline.doctype.reservation.reservation import expire_lapsed

		res = self.make_reservation()
		self.assertNotIn(res.name, expire_lapsed())
		# its last day still counts
		frappe.db.set_value("Reservation", res.name, "expiry_date", today())
		self.assertNotIn(res.name, expire_lapsed())
		frappe.db.set_value("Reservation", res.name, "expiry_date", add_days(today(), -1))
		self.assertIn(res.name, expire_lapsed())
		self.assertEqual(frappe.db.get_value("Reservation", res.name, "status"), "Expired")
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Available")

	def test_status_cannot_be_set_by_saving(self):
		# status is read-only in the form; over the API a plain save must not be able to mark a
		# reservation Cancelled (leaving the unit Reserved) or Converted.
		res = self.make_reservation()
		res.status = "Cancelled"
		with self.assertRaises(frappe.ValidationError):
			res.save()
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Reserved")

	def test_new_reservation_always_starts_active(self):
		res = self.make_reservation(status="Converted")
		self.assertEqual(res.status, "Active")

	def test_unit_cannot_be_swapped_on_an_existing_reservation(self):
		other = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TRES-{frappe.generate_hash(length=6)}", "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name, "list_price": 10_000_000,
		}).insert()
		res = self.make_reservation()
		res.property_unit = other.name
		with self.assertRaises(frappe.ValidationError) as raised:
			res.save()
		self.assertIn("cannot be changed on an existing reservation", str(raised.exception))
		self.assertEqual(frappe.db.get_value("Reservation", res.name, "property_unit"), self.unit.name)

	def test_other_fields_stay_editable(self):
		res = self.make_reservation()
		res.expiry_date = add_days(today(), 30)
		res.save()
		self.assertEqual(str(res.expiry_date), add_days(today(), 30))

	def test_quotation_for_another_unit_is_rejected(self):
		other = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TRES-{frappe.generate_hash(length=6)}", "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name, "list_price": 10_000_000,
		}).insert()
		quotation = frappe.get_doc({
			"doctype": "Property Quotation", "customer": self.customer.name, "property_unit": other.name,
		}).insert()
		with self.assertRaises(frappe.ValidationError):
			self.make_reservation(quotation=quotation.name)

	def test_a_lapsed_quotation_cannot_be_revived_by_back_dating(self):
		quotation = frappe.get_doc({
			"doctype": "Property Quotation", "customer": self.customer.name, "property_unit": self.unit.name,
		}).insert()
		frappe.db.set_value("Property Quotation", quotation.name, "valid_till", add_days(today(), -3))
		with self.assertRaises(frappe.ValidationError) as ctx:
			self.make_reservation(quotation=quotation.name, reserved_on=add_days(today(), -10), expiry_date=add_days(today(), 4))
		self.assertIn("was valid until", str(ctx.exception))
		# nor by adding it to the reservation afterwards
		reservation = self.make_reservation()
		reservation.quotation = quotation.name
		with self.assertRaises(frappe.ValidationError):
			reservation.save()

	def test_cancelling_runs_on_the_stored_record(self):
		"""Posting a copy that claims another unit must not release that other unit."""
		from primeos.prime_os.testing import call_doc_method_as_api

		res = self.make_reservation()
		call_doc_method_as_api(res, "cancel_reservation", {"status": "Active", "property_unit": "NO-SUCH-UNIT"})
		self.assertEqual(frappe.db.get_value("Reservation", res.name, "status"), "Cancelled")
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Available")

	def test_cancelling_needs_write_on_the_reservation(self):
		res = self.make_reservation()
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				res.cancel_reservation()
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Reservation", res.name, "status"), "Active")

	def test_cannot_cancel_while_a_draft_agreement_is_drawn_up(self):
		res = self.make_reservation()
		self.unit.reload()
		agreement = frappe.get_doc({
			"doctype": "Sales Agreement", "reservation": res.name, "sale_price": self.unit.list_price,
		}).insert()
		try:
			with self.assertRaises(frappe.ValidationError):
				res.cancel_reservation()
			self.assertEqual(frappe.db.get_value("Reservation", res.name, "status"), "Active")
		finally:
			frappe.delete_doc("Sales Agreement", agreement.name, force=True, ignore_permissions=True)
		res.cancel_reservation()
		self.assertEqual(frappe.db.get_value("Reservation", res.name, "status"), "Cancelled")
