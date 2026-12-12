# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase

COMPANY = "Prime Lands Public Limited"


class TestProjectBudget(FrappeTestCase):
	def tearDown(self):
		for n in frappe.get_all("Project", filters={"project_name": ["like", "Test PB %"]}, pluck="name"):
			frappe.delete_doc("Project", n, force=1, ignore_permissions=True)

	def make_project(self, **kwargs):
		defaults = {
			"doctype": "Project",
			"project_name": "Test PB — " + frappe.generate_hash(length=8),
			"company": COMPANY,
		}
		defaults.update(kwargs)
		doc = frappe.get_doc(defaults)
		doc.insert()
		return doc

	def test_total_budget_auto_calculated(self):
		proj = self.make_project(
			budget_lines=[
				{"category": "Land", "description": "Land", "budgeted_amount": 1000},
				{"category": "Construction", "description": "Build", "budgeted_amount": 2500},
			]
		)
		self.assertEqual(proj.total_budget, 3500)

	def test_approving_without_budget_lines_fails(self):
		proj = self.make_project()
		proj.budget_status = "Approved"
		self.assertRaises(frappe.ValidationError, proj.save)

	def test_approval_requires_finance_role(self):
		proj = self.make_project(budget_lines=[{"category": "Land", "description": "x", "budgeted_amount": 100}])

		user = "test_project_budget_sales@example.com"
		if not frappe.db.exists("User", user):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": user,
					"first_name": "Sales",
					"send_welcome_email": 0,
					"roles": [{"role": "Sales Manager"}],
				}
			).insert(ignore_permissions=True)

		frappe.set_user(user)
		try:
			proj.reload()
			proj.budget_status = "Approved"
			self.assertRaises(frappe.PermissionError, proj.save)
		finally:
			frappe.set_user("Administrator")

	def test_approval_by_finance_manager_succeeds_and_stamps_approver(self):
		proj = self.make_project(budget_lines=[{"category": "Land", "description": "x", "budgeted_amount": 100}])
		frappe.set_user("Administrator")
		proj.budget_status = "Approved"
		proj.save()
		self.assertEqual(proj.budget_status, "Approved")
		self.assertEqual(proj.budget_approved_by, "Administrator")
		self.assertIsNotNone(proj.budget_approved_on)

	def test_cannot_edit_budget_lines_while_approved(self):
		proj = self.make_project(budget_lines=[{"category": "Land", "description": "x", "budgeted_amount": 100}])
		proj.budget_status = "Approved"
		proj.save()

		proj.append("budget_lines", {"category": "Other", "description": "sneaky", "budgeted_amount": 1})
		self.assertRaises(frappe.ValidationError, proj.save)

	def test_rejecting_then_editing_is_allowed(self):
		proj = self.make_project(budget_lines=[{"category": "Land", "description": "x", "budgeted_amount": 100}])
		proj.budget_status = "Approved"
		proj.save()

		proj.budget_status = "Rejected"
		proj.save()
		self.assertIsNone(proj.budget_approved_by)

		proj.append("budget_lines", {"category": "Other", "description": "now allowed", "budgeted_amount": 50})
		proj.save()
		self.assertEqual(proj.total_budget, 150)
