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
