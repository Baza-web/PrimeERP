# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase

from primeos.patches import one_top_department


class TestOneTopDepartment(FrappeTestCase):
	def test_every_company_hangs_under_one_top_and_a_new_one_can_be_added(self):
		frappe.set_user("Administrator")
		one_top_department.execute()
		tops = lambda: frappe.get_all("Department", filters={"parent_department": ["in", ["", None]]}, fields=["name", "company"])  # noqa: E731
		self.assertEqual([t.company or "" for t in tops()], [""])
		frappe.get_doc({
			"doctype": "Company", "company_name": "One Top Check", "abbr": "OTC", "default_currency": "LKR", "country": "Sri Lanka",
			"create_chart_of_accounts_based_on": "Standard Template", "chart_of_accounts": "Standard",
		}).insert()
		self.assertTrue(frappe.db.exists("Department", {"company": "One Top Check"}))
		# a second time changes nothing
		one_top_department.execute()
		self.assertEqual(len(tops()), 1)
