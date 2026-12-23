# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase

from primeos.sales_pipeline.discount_approval import LIMIT, ROLES, limits, save_limits

CLERK = "test_limits_clerk@example.test"


class TestDiscountLimits(FrappeTestCase):
	def setUp(self):
		if not frappe.db.exists("User", CLERK):
			frappe.get_doc({
				"doctype": "User", "email": CLERK, "first_name": "Clerk", "send_welcome_email": 0,
				"roles": [{"role": "Sales Manager"}],
			}).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")

	def of(self, role):
		return next(r["max_discount_percent"] for r in limits() if r["role"] == role)

	def test_a_limit_is_set_changed_and_taken_away(self):
		save_limits({"Sales Manager": 7.5})
		self.assertEqual(self.of("Sales Manager"), 7.5)
		save_limits(frappe.as_json({"Sales Manager": 5}))
		self.assertEqual(self.of("Sales Manager"), 5)
		save_limits({"Sales Manager": 0})
		self.assertEqual(self.of("Sales Manager"), 0)
		self.assertLessEqual({r["role"] for r in limits()} & {"Administrator", "Guest"}, set())

	def test_a_second_row_for_a_role_does_not_keep_a_higher_limit(self):
		for percent in (3, 9):
			frappe.get_doc({"doctype": LIMIT, "role": "Sales Executive", "max_discount_percent": percent}).insert(ignore_if_duplicate=True)
		save_limits({"Sales Executive": 2})
		self.assertEqual(self.of("Sales Executive"), 2)

	def test_what_is_not_a_limit_is_refused(self):
		for asked in ({"Sales Manager": 101}, {"Sales Manager": -1}, {"System Manager": 5}, {"All": 5}):
			with self.subTest(asked=asked), self.assertRaises(frappe.ValidationError):
				save_limits(asked)
		self.assertNotIn("All", ROLES)

	def test_the_people_it_limits_cannot_raise_it(self):
		frappe.set_user(CLERK)
		for ask in (limits, lambda: save_limits({"Sales Manager": 50})):
			with self.assertRaises(frappe.PermissionError):
				ask()
