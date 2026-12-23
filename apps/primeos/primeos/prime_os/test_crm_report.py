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

	def test_someone_kept_to_one_company_sees_its_customers_and_not_anothers(self):
		from unittest.mock import patch

		untouched = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test CRM Untouched", "customer_type": "Individual",
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert()
		self.addCleanup(frappe.delete_doc, "Customer", untouched.name, force=True, ignore_permissions=True)
		# entered by somebody else: one's own entries always show
		frappe.db.set_value("Customer", {"name": ["in", [self.customer.name, untouched.name]]}, "owner", "Guest")
		company = frappe.db.get_value("Property Unit", self.unit.name, "company")

		def seen(scope):
			with patch("primeos.prime_os.crm_report.company_scope", return_value=scope):
				return {r.name for r in list_customers()}

		self.assertLessEqual({self.customer.name, untouched.name}, seen([company]))
		elsewhere = seen(["Some Other Company"])
		self.assertNotIn(self.customer.name, elsewhere)
		self.assertIn(untouched.name, elsewhere)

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


class TestConvertLead(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.lead = frappe.get_doc({
			"doctype": "Lead", "first_name": "Test Convert", "last_name": frappe.generate_hash(length=6),
			"status": "Open",
		}).insert()
		self.customers = []

	def tearDown(self):
		frappe.set_user("Administrator")
		for name in frappe.get_all("Customer", filters={"lead_name": self.lead.name}, pluck="name"):
			frappe.delete_doc("Customer", name, force=True, ignore_permissions=True)
		frappe.delete_doc("Lead", self.lead.name, force=True, ignore_permissions=True)

	def test_convert_creates_a_linked_customer_and_marks_the_lead_converted(self):
		from primeos.prime_os.crm_report import convert_lead

		result = convert_lead(self.lead.name, "Individual")
		customer = frappe.get_doc("Customer", result["customer"])
		self.assertEqual(customer.lead_name, self.lead.name)
		self.assertEqual(customer.customer_group, "Individual")
		self.assertEqual(customer.customer_type, "Individual")
		self.assertEqual(result["lead_status"], "Converted")
		self.assertEqual(frappe.db.get_value("Lead", self.lead.name, "status"), "Converted")

	def test_a_lead_cannot_be_converted_twice(self):
		from primeos.prime_os.crm_report import convert_lead

		convert_lead(self.lead.name, "Individual")
		with self.assertRaises(frappe.ValidationError):
			convert_lead(self.lead.name, "Individual")
		self.assertEqual(frappe.db.count("Customer", {"lead_name": self.lead.name}), 1)

	def test_a_group_customer_group_is_refused(self):
		from primeos.prime_os.crm_report import convert_lead

		with self.assertRaises(frappe.ValidationError):
			convert_lead(self.lead.name, "All Customer Groups")
		self.assertEqual(frappe.db.count("Customer", {"lead_name": self.lead.name}), 0)

	def test_convert_needs_lead_write_permission(self):
		from primeos.prime_os.crm_report import convert_lead

		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			convert_lead(self.lead.name, "Individual")

	def test_lead_write_without_customer_create_is_refused_and_changes_nothing(self):
		# In ERPNext a Sales Manager can edit Leads but only read Customers; converting needs both.
		from primeos.prime_os.crm_report import convert_lead

		user = "test_convert_sales_manager@primelands.test"
		if not frappe.db.exists("User", user):
			frappe.get_doc({
				"doctype": "User", "email": user, "first_name": "Convert Test", "send_welcome_email": 0,
			}).insert(ignore_permissions=True)
		frappe.get_doc("User", user).add_roles("Sales Manager")
		frappe.set_user(user)
		self.assertTrue(frappe.has_permission("Lead", "write", doc=self.lead))
		with self.assertRaises(frappe.PermissionError):
			convert_lead(self.lead.name, "Individual")
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.count("Customer", {"lead_name": self.lead.name}), 0)
		self.assertEqual(frappe.db.get_value("Lead", self.lead.name, "status"), "Open")
