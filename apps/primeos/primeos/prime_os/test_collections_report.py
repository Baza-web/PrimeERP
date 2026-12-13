# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_months, get_first_day, get_last_day, getdate, today

from primeos.prime_os.collections_report import monthly_commitments, pending


class TestCollectionsReport(FrappeTestCase):
	def setUp(self):
		self.company = frappe.get_all("Company", limit=1)[0].name
		self.project = frappe.get_all("Project", limit=1)[0].name
		self.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test CR Customer", "customer_type": "Individual",
			# Explicit, not left to the site's global "customer_group" default: that default can
			# point at the group-type tree root ("All Customer Groups") rather than a leaf, which
			# ERPNext's own Customer.validate_customer_group() rejects.
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert()
		self.unit_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": "Test CR Type", "project": self.project,
			"kind": "Apartment", "size_sqft": 600, "unit_count": 1,
		}).insert()
		self.unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TCR-{frappe.generate_hash(length=6)}", "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name, "list_price": 1_000_000,
		}).insert()
		self.plan = frappe.get_doc({
			"doctype": "Sale Payment Plan",
			"customer": self.customer.name,
			"property_unit": self.unit.name,
			"company": self.company,
			"total_price": 1_000_000,
			"anchor_date": today(),
			"installments": [
				{"installment_no": 1, "period_label": "Booking", "percent_of_price": 40,
					"due_date_basis": "Calendar Month from Agreement Date"},
				{"installment_no": 2, "period_label": "Month 2", "percent_of_price": 60,
					"due_date_basis": "Calendar Month from Agreement Date"},
			],
		}).insert()
		self.plan.resolve_due_dates()
		self.plan.reload()

	def tearDown(self):
		frappe.delete_doc("Sale Payment Plan", self.plan.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Property Unit", self.unit.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Unit Type", self.unit_type.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Customer", self.customer.name, force=True, ignore_permissions=True)
		frappe.db.commit()

	def test_monthly_commitments_current_month_includes_only_this_months_row(self):
		result = monthly_commitments()
		row_names = {r["row_name"] for r in result["rows"]}
		self.assertIn(self.plan.installments[0].name, row_names)
		self.assertNotIn(self.plan.installments[1].name, row_names)
		self.assertEqual(result["period_start"], get_first_day(today()))
		self.assertEqual(result["period_end"], get_last_day(today()))
		self.assertGreaterEqual(result["total_due"], 400_000)

	def test_monthly_commitments_for_a_given_period(self):
		next_month = add_months(getdate(today()), 1)
		period = next_month.strftime("%Y-%m")
		result = monthly_commitments(period=period)
		row_names = {r["row_name"] for r in result["rows"]}
		self.assertIn(self.plan.installments[1].name, row_names)
		self.assertNotIn(self.plan.installments[0].name, row_names)

	def test_pending_filtered_by_customer_excludes_other_customers(self):
		rows = pending(customer=self.customer.name)
		row_names = {r["row_name"] for r in rows}
		self.assertEqual(row_names, {self.plan.installments[0].name, self.plan.installments[1].name})
		for row in rows:
			self.assertEqual(row["status"], "Pending")

	def test_pending_excludes_fully_paid_rows(self):
		frappe.db.set_value(
			"Payment Plan Installment Row", self.plan.installments[0].name,
			"paid_amount", self.plan.installments[0].amount,
		)
		rows = pending(customer=self.customer.name)
		row_names = {r["row_name"] for r in rows}
		self.assertNotIn(self.plan.installments[0].name, row_names)
		self.assertIn(self.plan.installments[1].name, row_names)
