# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import now_datetime


class TestSiteVisit(FrappeTestCase):
	def setUp(self):
		self.project = frappe.get_all("Project", limit=1)[0].name
		self.company = frappe.get_all("Company", limit=1)[0].name
		self.lead = frappe.get_doc({
			"doctype": "Lead", "lead_name": "Test SV Lead", "status": "Lead",
		}).insert()
		self.unit_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": "Test SV Type", "project": self.project,
			"kind": "Apartment", "size_sqft": 600, "unit_count": 3,
		}).insert()
		self.other_project = frappe.get_doc({
			"doctype": "Project", "project_name": "Test SV Other Project", "company": self.company,
		}).insert()
		self.unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TSV-{frappe.generate_hash(length=6)}", "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name,
		}).insert()

	def tearDown(self):
		for name in frappe.get_all("Site Visit", filters={"lead": self.lead.name}, pluck="name"):
			frappe.delete_doc("Site Visit", name, force=True, ignore_permissions=True)
		frappe.delete_doc("Property Unit", self.unit.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Unit Type", self.unit_type.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Project", self.other_project.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Lead", self.lead.name, force=True, ignore_permissions=True)

	def test_unit_from_other_project_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({
				"doctype": "Site Visit", "lead": self.lead.name, "property_unit": self.unit.name,
				"project": self.other_project.name, "scheduled_on": now_datetime(),
			}).insert()

	def test_matching_project_saves(self):
		visit = frappe.get_doc({
			"doctype": "Site Visit", "lead": self.lead.name, "property_unit": self.unit.name,
			"project": self.project, "scheduled_on": now_datetime(),
		}).insert()
		self.assertTrue(visit.name)
