# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase

COMPANY = "Prime Lands Public Limited"


class TestBOQ(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.project = frappe.get_doc(
			{"doctype": "Project", "project_name": "Test BOQ Project — " + frappe.generate_hash(length=8), "company": COMPANY}
		).insert()

	def tearDown(self):
		frappe.set_user("Administrator")
		for n in frappe.get_all("BOQ", filters={"project": self.project.name}, pluck="name"):
			frappe.delete_doc("BOQ", n, force=1, ignore_permissions=True)
		frappe.delete_doc("Project", self.project.name, force=1, ignore_permissions=True)

	def make_boq(self, **kwargs):
		defaults = {
			"doctype": "BOQ",
			"project": self.project.name,
			"items": [
				{"category": "Civil", "description": "Excavation", "uom": "Cum", "quantity": 100, "rate": 50},
			],
		}
		defaults.update(kwargs)
		doc = frappe.get_doc(defaults)
		doc.insert()
		return doc

	def test_company_defaulted_from_project(self):
		doc = self.make_boq()
		self.assertEqual(doc.company, COMPANY)

	def test_item_amount_and_total_calculated(self):
		doc = self.make_boq(
			items=[
				{"category": "Civil", "description": "Excavation", "uom": "Cum", "quantity": 100, "rate": 50},
				{"category": "Civil", "description": "Backfill", "uom": "Cum", "quantity": 20, "rate": 30},
			]
		)
		self.assertEqual(doc.items[0].amount, 5000)
		self.assertEqual(doc.items[1].amount, 600)
		self.assertEqual(doc.total_amount, 5600)

	def test_approving_without_items_fails(self):
		doc = self.make_boq(items=[])
		doc.status = "Approved"
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_approval_requires_approver_role(self):
		doc = self.make_boq()

		user = "test_boq_pm@example.com"
		if not frappe.db.exists("User", user):
			frappe.get_doc(
				{
					"doctype": "User",
					"email": user,
					"first_name": "PM",
					"send_welcome_email": 0,
					"roles": [{"role": "Project Manager"}],
				}
			).insert(ignore_permissions=True)

		frappe.set_user(user)
		try:
			doc.reload()
			doc.status = "Approved"
			self.assertRaises(frappe.ValidationError, doc.save)
		finally:
			frappe.set_user("Administrator")

	def test_approval_by_finance_manager_stamps_approver(self):
		doc = self.make_boq()
		doc.status = "Approved"
		doc.save()
		self.assertEqual(doc.status, "Approved")
		self.assertEqual(doc.approved_by, "Administrator")
		self.assertIsNotNone(doc.approved_on)

	def test_cannot_edit_items_while_approved(self):
		doc = self.make_boq()
		doc.status = "Approved"
		doc.save()

		doc.append("items", {"category": "Other", "description": "sneaky", "uom": "Nos", "quantity": 1, "rate": 1})
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_rejecting_then_editing_is_allowed(self):
		doc = self.make_boq()
		doc.status = "Approved"
		doc.save()

		doc.status = "Draft"
		doc.save()
		self.assertIsNone(doc.approved_by)

		doc.append("items", {"category": "Other", "description": "now allowed", "uom": "Nos", "quantity": 1, "rate": 1})
		doc.save()
		self.assertEqual(len(doc.items), 2)
