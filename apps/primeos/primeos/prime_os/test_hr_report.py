# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from primeos.prime_os.hr_report import employee_directory, headcount, pending_leave_applications

COMPANY = "Prime Lands Public Limited"


class TestHrReport(FrappeTestCase):
	def setUp(self):
		self.employee = frappe.get_doc({
			"doctype": "Employee", "first_name": "Test", "last_name": "HR", "company": COMPANY,
			"status": "Active", "gender": "Male", "department": None,
			"date_of_birth": add_days(nowdate(), -365 * 30), "date_of_joining": nowdate(),
		}).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.delete_doc("Employee", self.employee.name, force=True, ignore_permissions=True)
		frappe.db.commit()

	def test_headcount_counts_the_active_employee(self):
		result = headcount(company=COMPANY)
		self.assertGreaterEqual(result["active_employees"], 1)
		self.assertGreaterEqual(result["total_employees"], 1)

	def test_headcount_excludes_test_fixture_companies(self):
		result = headcount()
		company_names = {row["company"] for row in result["headcount_by_company"]}
		self.assertTrue(all(not name.startswith("_Test") for name in company_names))
		self.assertIn(COMPANY, company_names)

	def test_employee_directory_includes_the_new_employee(self):
		rows = employee_directory(company=COMPANY)
		names = {row["name"] for row in rows}
		self.assertIn(self.employee.name, names)

	def test_pending_leave_applications_does_not_include_unrelated_employee(self):
		rows = pending_leave_applications(company=COMPANY)
		self.assertNotIn(self.employee.name, {r.get("employee") for r in rows})

	def test_permission_denied_without_employee_read_role(self):
		user = frappe.get_doc({
			"doctype": "User", "email": "test_hr_norole@example.com", "first_name": "NoRole",
			"send_welcome_email": 0,
		})
		if not frappe.db.exists("User", user.email):
			user.insert(ignore_permissions=True)
		try:
			frappe.set_user(user.email)
			with self.assertRaises(frappe.PermissionError):
				headcount(company=COMPANY)
		finally:
			frappe.set_user("Administrator")
			frappe.delete_doc("User", "test_hr_norole@example.com", force=True, ignore_permissions=True)
