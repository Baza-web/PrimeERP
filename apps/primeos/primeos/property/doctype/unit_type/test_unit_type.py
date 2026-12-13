# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase


class TestUnitType(FrappeTestCase):
	def setUp(self):
		self.project = frappe.get_all("Project", limit=1)[0].name

	def tearDown(self):
		for name in frappe.get_all("Unit Type", filters={"type_name": ["like", "Test UT %"]}, pluck="name"):
			frappe.delete_doc("Unit Type", name, force=True, ignore_permissions=True)

	def make(self, **kwargs):
		data = {
			"doctype": "Unit Type",
			"type_name": "Test UT Studio",
			"project": self.project,
			"kind": "Apartment",
			"size_sqft": 500,
			"bedrooms": 0,
			"unit_count": 5,
		}
		data.update(kwargs)
		return frappe.get_doc(data)

	def test_rejects_zero_size(self):
		with self.assertRaises(frappe.ValidationError):
			self.make(size_sqft=0).insert()

	def test_rejects_zero_unit_count(self):
		with self.assertRaises(frappe.ValidationError):
			self.make(unit_count=0).insert()

	def test_valid_unit_type_saves(self):
		doc = self.make().insert()
		self.assertTrue(doc.name)

	def test_client_view_filters_internal_only_documents(self):
		doc = self.make(plan_documents=[
			{"title": "Public Floor Plan", "attachment": "/files/public.png", "include_in_client_view": 1},
			{"title": "Internal Structural Plan", "attachment": "/files/internal.png", "include_in_client_view": 0},
		]).insert()
		view = doc.get_client_view()
		titles = [d["title"] for d in view["plan_documents"]]
		self.assertIn("Public Floor Plan", titles)
		self.assertNotIn("Internal Structural Plan", titles)
