# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase


class TestPropertyUnit(FrappeTestCase):
	def setUp(self):
		self.project = frappe.get_all("Project", limit=1)[0].name
		self.company = frappe.get_all("Company", limit=1)[0].name
		self.suffix = frappe.generate_hash(length=6)
		self.unit_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": f"Test PU Studio {self.suffix}", "project": self.project,
			"kind": "Apartment", "size_sqft": 500, "unit_count": 5,
		}).insert()

	def tearDown(self):
		for name in frappe.get_all("Property Unit", filters={"unit_code": ["like", f"TPU-{self.suffix}-%"]}, pluck="name"):
			frappe.delete_doc("Property Unit", name, force=True, ignore_permissions=True)
		frappe.delete_doc("Unit Type", self.unit_type.name, force=True, ignore_permissions=True)

	def make_unit(self, code=None, **kwargs):
		code = code or f"TPU-{self.suffix}-01"
		data = {
			"doctype": "Property Unit", "unit_code": code, "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name, "list_price": 1_000_000,
		}
		data.update(kwargs)
		return frappe.get_doc(data).insert()

	def test_unit_type_must_belong_to_same_project(self):
		other_project = frappe.get_doc({
			"doctype": "Project", "project_name": "Test PU Other Project", "company": self.company,
		}).insert()
		try:
			mismatched_type = frappe.get_doc({
				"doctype": "Unit Type", "type_name": "Test PU Mismatched", "project": other_project.name,
				"kind": "Apartment", "size_sqft": 500, "unit_count": 1,
			}).insert()
			with self.assertRaises(frappe.ValidationError):
				self.make_unit(unit_type=mismatched_type.name)
			frappe.delete_doc("Unit Type", mismatched_type.name, force=True, ignore_permissions=True)
		finally:
			frappe.delete_doc("Project", other_project.name, force=True, ignore_permissions=True)

	def test_cannot_reverse_out_of_sold(self):
		unit = self.make_unit()
		unit.db_set("status", "Sold")
		unit.reload()
		unit.status = "Available"
		with self.assertRaises(frappe.ValidationError):
			unit.save()

	def test_reserve_then_release_cycle(self):
		unit = self.make_unit()
		unit.reserve("FAKE-RES-001")
		unit.reload()
		self.assertEqual(unit.status, "Reserved")
		self.assertEqual(unit.active_reservation, "FAKE-RES-001")

		unit.release("FAKE-RES-001")
		unit.reload()
		self.assertEqual(unit.status, "Available")
		self.assertFalse(unit.active_reservation)

	def test_reserve_fails_when_not_available(self):
		unit = self.make_unit()
		unit.reserve("FAKE-RES-001")
		unit.reload()
		with self.assertRaises(frappe.ValidationError):
			unit.reserve("FAKE-RES-002")

	def test_release_fails_for_wrong_reservation(self):
		unit = self.make_unit()
		unit.reserve("FAKE-RES-001")
		unit.reload()
		with self.assertRaises(frappe.ValidationError):
			unit.release("FAKE-RES-999")

	def test_mark_sold_requires_reserved_status(self):
		unit = self.make_unit()
		with self.assertRaises(frappe.ValidationError):
			unit.mark_sold("FAKE-RES-001")

	def _reserved_unit(self, unit=None):
		"""A unit held by a real reservation (a made-up reservation name fails link validation
		before the unit's own checks are reached)."""
		from frappe.utils import add_days, today

		unit = unit or self.make_unit()
		customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": f"Test PU Customer {self.suffix}", "customer_type": "Individual",
			"customer_group": frappe.get_all("Customer Group", filters={"is_group": 0}, pluck="name", limit=1)[0],
		}).insert()
		reservation = frappe.get_doc({
			"doctype": "Reservation", "property_unit": unit.name, "customer": customer.name,
			"reserved_on": today(), "expiry_date": add_days(today(), 14),
		}).insert()
		self.addCleanup(frappe.delete_doc, "Customer", customer.name, force=True, ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "Reservation", reservation.name, force=True, ignore_permissions=True)
		unit.reload()
		self.assertEqual(unit.status, "Reserved")
		return unit

	def assertRefused(self, unit, fragment):
		with self.assertRaises(frappe.ValidationError) as raised:
			unit.save()
		self.assertIn(fragment, str(raised.exception))

	def test_status_cannot_be_changed_by_saving(self):
		"""A Reserved unit saved back to Available could be reserved a second time."""
		unit = self._reserved_unit()
		unit.status = "Available"
		self.assertRefused(unit, "status changes when it is reserved")
		self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "status"), "Reserved")

	def test_active_reservation_cannot_be_edited(self):
		unit = self._reserved_unit()
		unit.active_reservation = None
		self.assertRefused(unit, "Active Reservation is set by the reservation")

	def test_list_price_is_fixed_once_the_unit_is_reserved(self):
		unit = self.make_unit()
		unit.list_price = 1_200_000
		unit.save()  # still Available: free to re-price
		self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "list_price"), 1_200_000)

		unit = self._reserved_unit(unit)
		unit.list_price = 100_000
		self.assertRefused(unit, "list price cannot be changed")
		self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "list_price"), 1_200_000)

	def test_other_fields_stay_editable_while_reserved(self):
		unit = self._reserved_unit()
		unit.size_sqft = 512
		unit.save()
		self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "size_sqft"), 512)

	def test_lowering_the_list_price_needs_discount_authority(self):
		"""A lower list price is a discount on every future sale, so it needs that authority."""
		unit = self.make_unit(list_price=10_000_000)
		unit.list_price = 12_000_000  # raising it is free
		unit.save()
		unit.list_price = 11_000_000
		with self.assertRaises(frappe.ValidationError) as raised:
			unit.save()
		self.assertIn("authorized", str(raised.exception))
		frappe.get_doc({
			"doctype": "Discount Approval Threshold", "role": "System Manager", "max_discount_percent": 10,
		}).insert()
		try:
			unit.reload()
			unit.list_price = 11_000_000
			unit.save()
			self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "list_price"), 11_000_000)
			# The 10% is measured from the highest price the unit has carried (12,000,000), so a
			# second cut that is small on its own but takes the total past 10% is refused.
			unit.reload()
			unit.list_price = 10_500_000
			with self.assertRaises(frappe.ValidationError):
				unit.save()
			unit.reload()
			unit.list_price = 10_800_000  # 10% off the peak exactly: allowed
			unit.save()
			# and the peak is the server's: a posted one is not believed
			unit.reload()
			unit.peak_list_price = 1
			unit.list_price = 10_000_000
			with self.assertRaises(frappe.ValidationError):
				unit.save()
			self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "peak_list_price"), 12_000_000)
		finally:
			frappe.delete_doc("Discount Approval Threshold", "System Manager", force=True, ignore_permissions=True)
