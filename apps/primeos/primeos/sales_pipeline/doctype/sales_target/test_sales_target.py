# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today


class TestSalesTarget(FrappeTestCase):
	def setUp(self):
		self.company = frappe.get_all("Company", limit=1)[0].name
		self.agent = frappe.get_doc({
			"doctype": "Sales Agent", "agent_name": "Test TGT Agent", "agent_type": "Internal Executive",
			"company": self.company,
		}).insert()

	def tearDown(self):
		for name in frappe.get_all("Sales Target", filters={"sales_agent": self.agent.name}, pluck="name"):
			frappe.delete_doc("Sales Target", name, force=True, ignore_permissions=True)
		frappe.delete_doc("Sales Agent", self.agent.name, force=True, ignore_permissions=True)

	def test_period_end_before_start_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({
				"doctype": "Sales Target", "sales_agent": self.agent.name,
				"period_start": today(), "period_end": add_days(today(), -1), "target_units": 5,
			}).insert()

	def test_achieved_defaults_to_zero_with_no_agreements(self):
		target = frappe.get_doc({
			"doctype": "Sales Target", "sales_agent": self.agent.name,
			"period_start": add_days(today(), -30), "period_end": add_days(today(), 30),
			"target_units": 5, "target_value": 50_000_000,
		}).insert()
		self.assertEqual(target.achieved_units, 0)
		self.assertEqual(target.achieved_value, 0)
