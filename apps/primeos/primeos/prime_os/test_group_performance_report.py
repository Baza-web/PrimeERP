# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_months, getdate, today

from primeos.prime_os.group_performance_report import summary


class TestGroupPerformanceReport(FrappeTestCase):
	def setUp(self):
		self.project = frappe.get_all("Project", limit=1)[0].name
		self.company = frappe.db.get_value("Project", self.project, "company")

		self.lead = frappe.get_doc({"doctype": "Lead", "lead_name": "Test GPR Lead"}).insert(
			ignore_permissions=True
		)
		self.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test GPR Customer", "customer_type": "Individual",
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert()
		self.unit_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": "Test GPR Type", "project": self.project,
			"kind": "Apartment", "size_sqft": 600, "unit_count": 2,
		}).insert()
		self.unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TGPR-{frappe.generate_hash(length=6)}", "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name, "list_price": 5_000_000,
		}).insert()

		self.site_visit = frappe.get_doc({
			"doctype": "Site Visit", "lead": self.lead.name, "project": self.project,
			"property_unit": self.unit.name, "scheduled_on": today(),
		}).insert()
		self.quotation = frappe.get_doc({
			"doctype": "Property Quotation", "customer": self.customer.name, "property_unit": self.unit.name,
			"company": self.company, "quoted_price": 5_000_000,
		}).insert()
		self.reservation = frappe.get_doc({
			"doctype": "Reservation", "property_unit": self.unit.name, "customer": self.customer.name,
			"reserved_on": today(), "expiry_date": add_days(today(), 14),
		}).insert()
		self.agreement = frappe.get_doc({
			"doctype": "Sales Agreement", "reservation": self.reservation.name, "sale_price": 5_000_000,
			"discount_amount": 0,
		}).insert()
		self.agreement.submit()

		# Overdue by construction: anchor two months ago, so installment 1's due date is in the past.
		self.plan = frappe.get_doc({
			"doctype": "Sale Payment Plan", "customer": self.customer.name, "property_unit": self.unit.name,
			"company": self.company, "total_price": 5_000_000, "anchor_date": add_months(today(), -2),
			"installments": [
				{"installment_no": 1, "period_label": "Booking", "percent_of_price": 100,
					"due_date_basis": "Calendar Month from Agreement Date"},
			],
		}).insert()
		self.plan.resolve_due_dates()
		self.plan.reload()

		self.milestone_done = frappe.get_doc({
			"doctype": "Construction Milestone", "project": self.project, "milestone_name": "Test GPR Done",
			"sequence": 1, "status": "Completed", "target_date": add_days(today(), -10),
			"actual_completion_date": add_days(today(), -8),
		}).insert()
		self.milestone_overdue = frappe.get_doc({
			"doctype": "Construction Milestone", "project": self.project, "milestone_name": "Test GPR Overdue",
			"sequence": 2, "status": "In Progress", "target_date": add_days(today(), -5),
		}).insert()

		self.employee = frappe.get_doc({
			"doctype": "Employee", "first_name": "Test", "last_name": "GPR", "company": self.company,
			"status": "Active", "gender": "Male", "date_of_birth": add_days(today(), -365 * 30),
			"date_of_joining": today(),
		}).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.delete_doc("Employee", self.employee.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Construction Milestone", self.milestone_done.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Construction Milestone", self.milestone_overdue.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Sale Payment Plan", self.plan.name, force=True, ignore_permissions=True)
		self.agreement.reload()
		if self.agreement.docstatus == 1:
			self.agreement.cancel()
		frappe.delete_doc("Sales Agreement", self.agreement.name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Reservation", filters={"customer": self.customer.name}, pluck="name"):
			doc = frappe.get_doc("Reservation", name)
			if doc.status == "Active":
				frappe.get_doc("Property Unit", doc.property_unit).release(doc.name)
			frappe.delete_doc("Reservation", name, force=True, ignore_permissions=True)
		frappe.delete_doc("Property Quotation", self.quotation.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Site Visit", self.site_visit.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Property Unit", self.unit.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Unit Type", self.unit_type.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Customer", self.customer.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Lead", self.lead.name, force=True, ignore_permissions=True)
		frappe.db.commit()

	def test_sales_funnel_counts_and_conversion_rates(self):
		result = summary(company=self.company)
		funnel = result["sales_funnel"]
		self.assertGreaterEqual(funnel["site_visits"], 1)
		self.assertGreaterEqual(funnel["quotations"], 1)
		self.assertGreaterEqual(funnel["reservations"], 1)
		self.assertGreaterEqual(funnel["signed_agreements"], 1)
		# of everything the company has, not only of this test's own sale
		self.assertEqual(
			funnel["reservation_to_agreement_percent"], round(100 * funnel["signed_agreements"] / funnel["reservations"], 1)
		)

	def test_collections_overdue_rollup(self):
		result = summary(company=self.company)
		self.assertGreaterEqual(result["collections"]["overdue_count"], 1)
		self.assertGreaterEqual(result["collections"]["overdue_amount"], 5_000_000)

	def test_construction_completion_and_overdue(self):
		result = summary(company=self.company)
		construction = result["construction"]
		self.assertGreaterEqual(construction["total_milestones"], 2)
		self.assertGreaterEqual(construction["completed_milestones"], 1)
		self.assertGreaterEqual(construction["overdue_milestones"], 1)
		self.assertIsNotNone(construction["completion_percent"])

	def test_headcount_reflects_active_employee(self):
		result = summary(company=self.company)
		self.assertGreaterEqual(result["headcount"], 1)

	def test_percent_helper_handles_zero_denominator(self):
		result = summary(company="_Test Company With No Sales Pipeline Data Whatsoever")
		self.assertIsNone(result["sales_funnel"]["visit_to_quotation_percent"])
		self.assertEqual(result["sales_funnel"]["site_visits"], 0)

	def test_permission_denied_without_role(self):
		user = frappe.get_doc({
			"doctype": "User", "email": "test_gpr_norole@example.com", "first_name": "NoRole",
			"send_welcome_email": 0,
		})
		if not frappe.db.exists("User", user.email):
			user.insert(ignore_permissions=True)
		try:
			frappe.set_user(user.email)
			with self.assertRaises(frappe.PermissionError):
				summary(company=self.company)
		finally:
			frappe.set_user("Administrator")
			frappe.delete_doc("User", "test_gpr_norole@example.com", force=True, ignore_permissions=True)
