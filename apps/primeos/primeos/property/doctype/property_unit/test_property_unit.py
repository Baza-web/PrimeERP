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
