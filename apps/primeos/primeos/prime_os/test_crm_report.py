# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase

from primeos.prime_os.crm_report import list_customers, list_leads, summary


class TestCrmReport(FrappeTestCase):
	def setUp(self):
		self.project = frappe.get_all("Project", filters={"company": ["not like", "_Test%"]}, limit=1)[0].name
		self.company = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, limit=1)[0].name
		self.unit_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": "Test CRM Type", "project": self.project,
			"kind": "Apartment", "size_sqft": 600, "unit_count": 3,
		}).insert()
		self.unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TCRM-{frappe.generate_hash(length=6)}",
			"project": self.project, "company": self.company, "unit_type": self.unit_type.name,
			"list_price": 10_000_000,
		}).insert()

		self.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test CRM Customer", "customer_type": "Individual",
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert()

		self.new_lead = frappe.get_doc({
			"doctype": "Lead", "lead_name": "Test CRM New Lead", "status": "Lead",
		}).insert()
		self.visited_lead = frappe.get_doc({
			"doctype": "Lead", "lead_name": "Test CRM Visited Lead", "status": "Open",
		}).insert()
		self.site_visit = frappe.get_doc({
			"doctype": "Site Visit", "lead": self.visited_lead.name, "project": self.project,
			"scheduled_on": frappe.utils.now_datetime(),
		}).insert()
		self.quoted_lead = frappe.get_doc({
			"doctype": "Lead", "lead_name": "Test CRM Quoted Lead", "status": "Quotation",
		}).insert()
		self.quotation = frappe.get_doc({
			"doctype": "Property Quotation", "lead": self.quoted_lead.name, "customer": self.customer.name,
			"property_unit": self.unit.name, "company": self.company, "quoted_price": 10_000_000,
		}).insert()

		self.reservation = frappe.get_doc({
			"doctype": "Reservation", "customer": self.customer.name, "property_unit": self.unit.name,
			"reserved_on": frappe.utils.today(), "expiry_date": frappe.utils.add_days(frappe.utils.today(), 7),
		}).insert()

		self.noise_user = frappe.get_doc({
			"doctype": "User", "email": "test_crm_noise@primelands.lk", "first_name": "Noise",
			"send_welcome_email": 0,
		})
		if not frappe.db.exists("User", self.noise_user.email):
			self.noise_user.insert(ignore_permissions=True)

	def tearDown(self):
		frappe.delete_doc("Reservation", self.reservation.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Customer", self.customer.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Property Quotation", self.quotation.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Site Visit", self.site_visit.name, force=True, ignore_permissions=True)
		for lead in (self.new_lead, self.visited_lead, self.quoted_lead):
			frappe.delete_doc("Lead", lead.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Property Unit", self.unit.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Unit Type", self.unit_type.name, force=True, ignore_permissions=True)
		frappe.delete_doc("User", self.noise_user.name, force=True, ignore_permissions=True)
		frappe.db.commit()

	def test_new_lead_has_no_pipeline_stage_progress(self):
		row = next(r for r in list_leads() if r.name == self.new_lead.name)
		self.assertEqual(row.pipeline_stage, "New")

	def test_lead_with_site_visit_shows_that_stage(self):
		row = next(r for r in list_leads() if r.name == self.visited_lead.name)
		self.assertEqual(row.pipeline_stage, "Site Visit")

	def test_lead_with_quotation_shows_that_stage(self):
		row = next(r for r in list_leads() if r.name == self.quoted_lead.name)
		self.assertEqual(row.pipeline_stage, "Quotation")

	def test_customer_linked_units_include_reservation(self):
		row = next(r for r in list_customers() if r.name == self.customer.name)
		self.assertIn(self.unit.name, row.linked_units)

	def test_summary_counts_are_consistent(self):
		result = summary()
		leads = list_leads()
		customers = list_customers()
		self.assertEqual(result["total_leads"], len(leads))
		self.assertEqual(result["total_customers"], len(customers))

	def test_permission_denied_without_lead_read(self):
		try:
			frappe.set_user(self.noise_user.name)
			with self.assertRaises(frappe.PermissionError):
				list_leads()
		finally:
			frappe.set_user("Administrator")
