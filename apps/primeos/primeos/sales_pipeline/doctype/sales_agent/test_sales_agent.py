# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase


class TestSalesAgent(FrappeTestCase):
	def setUp(self):
		self.company = frappe.get_all("Company", limit=1)[0].name

	def tearDown(self):
		for name in frappe.get_all("Sales Agent", filters={"agent_name": ["like", "Test Agent%"]}, pluck="name"):
			frappe.delete_doc("Sales Agent", name, force=True, ignore_permissions=True)

	def make(self, **kwargs):
		data = {
			"doctype": "Sales Agent", "agent_name": "Test Agent A", "agent_type": "Internal Executive",
			"company": self.company,
		}
		data.update(kwargs)
		return frappe.get_doc(data)

	def test_rejects_zero_commission_rate(self):
		with self.assertRaises(frappe.ValidationError):
			self.make(commission_structure=[{"tier": "Standard", "rate_percent": 0}]).insert()

	def test_rejects_self_reporting(self):
		agent = self.make().insert()
		agent.reports_to = agent.name
		with self.assertRaises(frappe.ValidationError):
			agent.save()

	def test_applicable_commission_rate_uses_first_tier_not_highest(self):
		agent = self.make(commission_structure=[
			{"tier": "Standard", "rate_percent": 2},
			{"tier": "Top Performer", "rate_percent": 5},
		]).insert()
		tier, rate = agent.applicable_commission_rate()
		self.assertEqual(tier, "Standard")
		self.assertEqual(rate, 2)

	def test_applicable_commission_rate_none_without_structure(self):
		agent = self.make().insert()
		tier, rate = agent.applicable_commission_rate()
		self.assertIsNone(tier)
		self.assertEqual(rate, 0)
