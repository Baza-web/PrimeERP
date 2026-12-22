"""A new tenant's owners: every role, no company restriction, the password they asked for."""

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
		self.assertFalse(roles & set(tenant_setup.AUTOMATIC_ROLES))
		# an owner sees every company: no Company restriction
		self.assertFalse(frappe.get_all("User Permission", filters={"user": OWNER}))
		# the password asked for works even though the site's strength rule would refuse it
		self.assertEqual(check_password(OWNER, "Owner123"), OWNER)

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

	def test_a_site_belongs_to_one_company(self):
		existing = frappe.db.get_value("Company", {"name": ["not like", "\\_Test%"]}, "name")
		self.assertEqual(tenant_setup.complete_setup(existing, "X"), {"company": existing, "created": False})
		with self.assertRaises(frappe.ValidationError):
			tenant_setup.complete_setup("Some Other Business Ltd", "SOB")
		with self.assertRaises(frappe.ValidationError):
			tenant_setup.complete_setup("", "")
		with self.assertRaises(frappe.ValidationError):
			tenant_setup.add_owner("not-an-email")
