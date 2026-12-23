# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_months, today

from primeos.automation import _alert_overdue_collections, _alert_overdue_milestones


def _make_test_user(email, role):
	user = frappe.get_doc({
		"doctype": "User", "email": email, "first_name": "Test", "send_welcome_email": 0,
	})
	if not frappe.db.exists("User", email):
		user.insert(ignore_permissions=True)
		user.add_roles(role)
	return frappe.get_doc("User", email)


class TestAutomation(FrappeTestCase):
	def setUp(self):
		self.project = frappe.get_all("Project", limit=1)[0].name
		self.company = frappe.db.get_value("Project", self.project, "company")
		self.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test AUTO Customer", "customer_type": "Individual",
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert()
		self.unit_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": "Test AUTO Type", "project": self.project,
			"kind": "Apartment", "size_sqft": 600, "unit_count": 1,
		}).insert()
		self.unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TAUTO-{frappe.generate_hash(length=6)}",
			"project": self.project, "company": self.company, "unit_type": self.unit_type.name,
			"list_price": 1_000_000,
		}).insert()
		self.plan = frappe.get_doc({
			"doctype": "Sale Payment Plan", "customer": self.customer.name, "property_unit": self.unit.name,
			"company": self.company, "total_price": 1_000_000, "anchor_date": add_months(today(), -2),
			"installments": [
				{"installment_no": 1, "period_label": "Booking", "percent_of_price": 100,
					"due_date_basis": "Calendar Month from Agreement Date"},
			],
		}).insert()
		self.plan.resolve_due_dates()
		self.plan.reload()

		self.milestone = frappe.get_doc({
			"doctype": "Construction Milestone", "project": self.project, "milestone_name": "Test AUTO Milestone",
			"sequence": 1, "status": "In Progress", "target_date": add_days(today(), -5),
		}).insert()

		self.finance_user = _make_test_user("test_auto_finance@example.com", "Finance Officer")
		self.pm_user = _make_test_user("test_auto_pm@example.com", "Project Manager")

	def tearDown(self):
		frappe.delete_doc("Construction Milestone", self.milestone.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Sale Payment Plan", self.plan.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Property Unit", self.unit.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Unit Type", self.unit_type.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Customer", self.customer.name, force=True, ignore_permissions=True)
		for email in ("test_auto_finance@example.com", "test_auto_pm@example.com"):
			frappe.db.delete("Notification Log", {"for_user": email})
			frappe.delete_doc("User", email, force=True, ignore_permissions=True)
		frappe.db.commit()

	def test_overdue_collections_installment_notifies_finance_role(self):
		row_name = self.plan.installments[0].name
		_alert_overdue_collections()
		self.assertTrue(frappe.db.exists("Notification Log", {
			"for_user": self.finance_user.name,
			"document_type": "Payment Plan Installment Row",
			"document_name": row_name,
		}))

	def test_an_instalment_paid_in_part_is_still_chased_until_it_is_all_in(self):
		from primeos.prime_os.payment_plan_utils import installment_status, is_overdue

		row = self.plan.installments[0]
		told = {"for_user": self.finance_user.name, "document_type": "Payment Plan Installment Row", "document_name": row.name}
		row.db_set("paid_amount", row.amount)
		_alert_overdue_collections()
		self.assertFalse(frappe.db.exists("Notification Log", told))
		row.db_set("paid_amount", row.amount / 2)
		self.assertEqual((installment_status(row), is_overdue(row)), ("Partially Paid", True))
		self.assertFalse(is_overdue(row, today=row.due_date))
		_alert_overdue_collections()
		self.assertTrue(frappe.db.exists("Notification Log", told))

	def test_overdue_milestone_notifies_project_manager_role(self):
		_alert_overdue_milestones()
		self.assertTrue(frappe.db.exists("Notification Log", {
			"for_user": self.pm_user.name,
			"document_type": "Construction Milestone",
			"document_name": self.milestone.name,
		}))

	def test_no_duplicate_notification_on_second_run(self):
		_alert_overdue_milestones()
		_alert_overdue_milestones()
		count = frappe.db.count("Notification Log", filters={
			"for_user": self.pm_user.name,
			"document_type": "Construction Milestone",
			"document_name": self.milestone.name,
		})
		self.assertEqual(count, 1)
