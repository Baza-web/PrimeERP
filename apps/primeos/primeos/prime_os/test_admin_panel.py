# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase

from primeos.prime_os.admin_panel import list_users, set_company_access, toggle_user_enabled


class TestAdminPanel(FrappeTestCase):
	def setUp(self):
		self.company = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, limit=1)[0].name
		self.other_company = frappe.get_all(
			"Company", filters={"name": ["not in", ["_Test%", self.company]]}, limit=1
		)
		self.other_company = self.other_company[0].name if self.other_company else self.company

		# Note: deliberately NOT @example.com -- admin_panel.py excludes that domain as
		# ERPNext's own core test-fixture convention, so a fixture meant to look like a real
		# user needs a different domain, same as the real accounts use @primelands.lk.
		self.user = frappe.get_doc({
			"doctype": "User", "email": "test_admin_panel_user@primelands.lk", "first_name": "Admin",
			"last_name": "PanelUser", "send_welcome_email": 0,
		})
		if not frappe.db.exists("User", self.user.email):
			self.user.insert(ignore_permissions=True)
		self.user = frappe.get_doc("User", "test_admin_panel_user@primelands.lk")
		self.user.add_roles("Sales Manager")

		self.noise_user = frappe.get_doc({
			"doctype": "User", "email": "test_admin_panel_noise@primelands.lk", "first_name": "Noise",
			"send_welcome_email": 0,
		})
		if not frappe.db.exists("User", self.noise_user.email):
			self.noise_user.insert(ignore_permissions=True)

	def tearDown(self):
		frappe.db.delete("User Permission", {"user": "test_admin_panel_user@primelands.lk"})
		frappe.delete_doc("User", "test_admin_panel_user@primelands.lk", force=True, ignore_permissions=True)
		frappe.delete_doc("User", "test_admin_panel_noise@primelands.lk", force=True, ignore_permissions=True)
		frappe.db.commit()

	def test_real_user_listed_as_unrestricted_by_default(self):
		result = list_users()
		row = next(r for r in result["users"] if r["name"] == self.user.name)
		self.assertEqual(row["access"]["mode"], "unrestricted")
		self.assertFalse(row["is_super_admin"])

	def test_noise_user_excluded(self):
		result = list_users()
		names = [r["name"] for r in result["users"]]
		self.assertNotIn(self.noise_user.name, names)

	def test_set_company_access_scoped(self):
		set_company_access(self.user.name, is_super_admin=0, companies=[self.company])
		result = list_users()
		row = next(r for r in result["users"] if r["name"] == self.user.name)
		self.assertEqual(row["access"]["mode"], "scoped")
		self.assertEqual(row["access"]["companies"], [self.company])

	def test_set_company_access_super_admin_clears_user_permissions(self):
		set_company_access(self.user.name, is_super_admin=0, companies=[self.company])
		set_company_access(self.user.name, is_super_admin=1)
		result = list_users()
		row = next(r for r in result["users"] if r["name"] == self.user.name)
		self.assertEqual(row["access"]["mode"], "all")
		self.assertTrue(row["is_super_admin"])
		self.assertEqual(
			frappe.db.count("User Permission", {"user": self.user.name, "allow": "Company"}), 0
		)

	def test_toggle_user_enabled(self):
		toggle_user_enabled(self.user.name, 0)
		self.assertEqual(frappe.db.get_value("User", self.user.name, "enabled"), 0)
		toggle_user_enabled(self.user.name, 1)
		self.assertEqual(frappe.db.get_value("User", self.user.name, "enabled"), 1)

	def test_cannot_disable_own_account(self):
		with self.assertRaises(frappe.ValidationError):
			toggle_user_enabled(frappe.session.user, 0)

	def test_permission_denied_without_role(self):
		try:
			frappe.set_user(self.noise_user.name)
			with self.assertRaises(frappe.PermissionError):
				list_users()
		finally:
			frappe.set_user("Administrator")
