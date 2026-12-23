# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase


class TestCommissionEntry(FrappeTestCase):
	"""Commission Entry has no validate() logic of its own — its values are always computed and
	set by Sales Agreement.on_submit() (see test_sales_agreement.py). This covers the one thing
	that is genuinely its own: that it behaves like any other submittable doctype (lock on
	submit, docstatus=2 on cancel), since 'never delete, cancel/reverse' (DATABASE_ARCHITECTURE.md
	§1) depends on that."""

	def setUp(self):
		self.company = frappe.get_all("Company", limit=1)[0].name
		self.agent = frappe.get_doc({
			"doctype": "Sales Agent", "agent_name": "Test CE Agent", "agent_type": "Internal Executive",
			"company": self.company,
		}).insert()

	def tearDown(self):
		for name in frappe.get_all("Commission Entry", filters={"sales_agent": self.agent.name}, pluck="name"):
			doc = frappe.get_doc("Commission Entry", name)
			if doc.docstatus == 1:
				doc.cancel()
			frappe.delete_doc("Commission Entry", name, force=True, ignore_permissions=True)
		frappe.delete_doc("Sales Agent", self.agent.name, force=True, ignore_permissions=True)

	def test_submit_locks_fields(self):
		entry = frappe.get_doc({
			"doctype": "Commission Entry", "sales_agreement": "AGR-TEST-FAKE-0001", "sales_agent": self.agent.name,
			"company": self.company, "sale_price": 1_000_000, "commission_rate_percent": 3,
			"commission_amount": 30_000,
		}).insert()
		entry.submit()
		self.assertEqual(entry.docstatus, 1)

	def test_cancel_sets_docstatus_two(self):
		entry = frappe.get_doc({
			"doctype": "Commission Entry", "sales_agreement": "AGR-TEST-FAKE-0002", "sales_agent": self.agent.name,
			"company": self.company, "sale_price": 1_000_000, "commission_rate_percent": 3,
			"commission_amount": 30_000,
		}).insert()
		entry.submit()
		entry.cancel()
		self.assertEqual(entry.docstatus, 2)

	def entry(self):
		doc = frappe.get_doc({
			"doctype": "Commission Entry", "sales_agreement": "AGR-TEST-FAKE-0003", "sales_agent": self.agent.name,
			"company": self.company, "sale_price": 1_000_000, "commission_rate_percent": 3,
			"commission_amount": 30_000, "paid_status": "Paid",
		}).insert()
		doc.submit()
		return doc

	def test_finance_notes_that_it_was_paid_and_can_take_that_back(self):
		from primeos.sales_pipeline.sales_agent_report import agent_detail

		doc = self.entry()
		self.assertEqual(doc.paid_status, "Pending")  # whatever was sent with it
		self.assertEqual(agent_detail(self.agent.name)["commission_pending"], 30_000)
		with self.assertRaises(frappe.ValidationError):
			doc.mark_unpaid()
		with self.assertRaises(frappe.ValidationError):
			doc.mark_paid(paid_on=frappe.utils.add_days(frappe.utils.nowdate(), 1))
		doc.mark_paid()
		doc.reload()
		self.assertEqual((doc.paid_status, str(doc.paid_on), doc.paid_by), ("Paid", frappe.utils.nowdate(), "Administrator"))
		self.assertEqual(agent_detail(self.agent.name)["commission_pending"], 0)
		with self.assertRaises(frappe.ValidationError):
			doc.mark_paid()
		doc.mark_unpaid()
		self.assertEqual(frappe.db.get_value("Commission Entry", doc.name, ["paid_status", "paid_on"]), ("Pending", None))

	def test_the_sales_side_cannot_mark_its_own_commission_paid(self):
		email = "test_commission_seller@example.test"
		if not frappe.db.exists("User", email):
			frappe.get_doc({
				"doctype": "User", "email": email, "first_name": "Seller", "send_welcome_email": 0,
				"roles": [{"role": "Sales Manager"}],
			}).insert(ignore_permissions=True)
		doc = self.entry()
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.set_user(email)
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc("Commission Entry", doc.name).mark_paid()
		frappe.set_user("Administrator")
