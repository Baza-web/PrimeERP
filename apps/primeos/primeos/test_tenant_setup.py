"""A new tenant's owners: every role, no company restriction, the password they asked for."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils.password import check_password, update_password

from primeos import tenant_setup

OWNER = "owner.tenant.test@example.com"


class TestTenantSetup(FrappeTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		if frappe.db.exists("User", OWNER):
			frappe.delete_doc("User", OWNER, ignore_permissions=True, force=True)

	def test_an_owner_holds_every_role_and_signs_in_with_the_password_given(self):
		made = tenant_setup.add_owner(f"  {OWNER.upper()} ", "Owner", "Owner123")
		self.assertEqual((made["email"], made["created"]), (OWNER, True))
		user = frappe.get_doc("User", OWNER)
		self.assertEqual((user.enabled, user.user_type, user.first_name), (1, "System User", "Owner"))
		roles = {r.role for r in user.roles}
		self.assertTrue({"System Manager", "Super Admin"} <= roles)
		# every role there is, but for the ones HR keeps for people on the payroll
		self.assertTrue(set(tenant_setup.owner_roles()) - roles <= {"Employee", "Employee Self Service"})
		self.assertTrue(roles <= set(tenant_setup.owner_roles()))
		# never the role that runs the platform's console, even where that role exists
		self.assertNotIn(tenant_setup.PLATFORM_ROLE, roles)
		self.assertFalse(roles & set(tenant_setup.AUTOMATIC_ROLES))
		# an owner sees every company: no Company restriction
		self.assertFalse(frappe.get_all("User Permission", filters={"user": OWNER}))
		# the password asked for works even though the site's strength rule would refuse it
		self.assertEqual(check_password(OWNER, "Owner123"), OWNER)

	def test_a_company_with_one_cash_account_is_told_to_use_it(self):
		from primeos.install import fill_company_accounts

		company = next(
			(c for c in frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
			if frappe.db.count("Account", {"company": c, "account_type": "Cash", "is_group": 0, "disabled": 0}) == 1), None,
		)
		if not company:
			self.skipTest("no company here with one cash account")
		kept = frappe.db.get_value("Company", company, "default_cash_account")
		self.addCleanup(frappe.db.set_value, "Company", company, "default_cash_account", kept)
		frappe.db.set_value("Company", company, "default_cash_account", None)
		fill_company_accounts()
		self.assertEqual(
			frappe.db.get_value("Company", company, "default_cash_account"),
			frappe.db.get_value("Account", {"company": company, "account_type": "Cash", "is_group": 0, "disabled": 0}),
		)
		# a choice already made is left as it is
		frappe.db.set_value("Company", company, "default_cash_account", "Chosen by hand")
		fill_company_accounts()
		self.assertEqual(frappe.db.get_value("Company", company, "default_cash_account"), "Chosen by hand")

	def test_running_it_again_changes_nothing_and_keeps_the_password(self):
		tenant_setup.add_owner(OWNER, "Owner", "Owner123")
		# setting the tenant up again, same file, after the owner changed their password
		update_password(OWNER, "Changed-by-the-owner-77")
		again = tenant_setup.add_owner(OWNER, "Owner", "Owner123")
		self.assertEqual((again["created"], again["roles_added"]), (False, 0))
		self.assertEqual(check_password(OWNER, "Changed-by-the-owner-77"), OWNER)
		# only when asked to
		tenant_setup.add_owner(OWNER, "Owner", "Owner123", reset_password=True)
		self.assertEqual(check_password(OWNER, "Owner123"), OWNER)

	def test_an_owner_can_be_given_a_link_instead_of_a_password(self):
		made = tenant_setup.owner_links([{"email": OWNER, "first_name": "Owner"}])[0]
		self.assertTrue(made["created"])
		self.assertIn("/update-password?key=", made["link"])
		self.assertTrue(frappe.db.get_value("User", OWNER, "reset_password_key"))
		again = tenant_setup.owner_links([{"email": OWNER}])[0]
		self.assertFalse(again["created"])
		self.assertNotEqual(again["link"], made["link"])
		# the link works for a week, wherever it was made (Frappe's own default is 20 minutes)
		self.assertEqual(
			frappe.utils.cint(frappe.db.get_single_value("System Settings", "reset_password_link_expiry_duration")),
			tenant_setup.LINK_DAYS * 86400,
		)

	def test_a_link_is_at_the_address_people_reach_the_site_by(self):
		"""On the server Frappe added its own web server's port to the link (…:8000/update-password),
		which nobody outside can open."""
		made = "http://qa.example.com:8000/update-password?key=abc"
		with patch.dict(frappe.local.conf, {"host_name": "https://qa.example.com"}):
			self.assertEqual(tenant_setup.at_own_address(made), "https://qa.example.com/update-password?key=abc")
		# a site that has not been told its address keeps the link Frappe made
		with patch.dict(frappe.local.conf, {"host_name": ""}):
			self.assertEqual(tenant_setup.at_own_address(made), made)

	def test_a_site_belongs_to_one_company(self):
		existing = frappe.db.get_value("Company", {"name": ["not like", "_Test%"]}, "name")
		self.assertEqual(tenant_setup.complete_setup(existing, "X"), {"company": existing, "created": False})
		with self.assertRaises(frappe.ValidationError):
			tenant_setup.complete_setup("Some Other Business Ltd", "SOB")
		with self.assertRaises(frappe.ValidationError):
			tenant_setup.complete_setup("", "")
		with self.assertRaises(frappe.ValidationError):
			tenant_setup.add_owner("not-an-email")
