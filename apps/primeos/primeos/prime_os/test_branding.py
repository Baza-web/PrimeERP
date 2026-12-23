# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""The business name a site shows on its sign-in page (primeos.prime_os.branding)."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from primeos.prime_os import branding


class TestBranding(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.kept = (frappe.db.get_global(branding.NAME_KEY), frappe.db.get_global(branding.COMPANIES_KEY))
		# a business's site, whatever this bench is set up as
		self.site_kind = patch("primeos.tenant_setup.is_platform_site", return_value=False)
		self.site_kind.start()
		self.addCleanup(self.site_kind.stop)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.set_global(branding.NAME_KEY, self.kept[0])
		frappe.db.set_global(branding.COMPANIES_KEY, self.kept[1])

	def test_a_site_says_the_name_it_was_given(self):
		branding.set_business_name("  Test Realty Group ", ["Test Homes Ltd", "", "Test Land Ltd"])
		frappe.set_user("Guest")  # the sign-in page asks before anyone is signed in
		got = branding.get()
		self.assertEqual(got["business_name"], "Test Realty Group")
		self.assertEqual(got["companies"], ["Test Homes Ltd", "Test Land Ltd"])
		# nothing else about the site is told to a stranger
		self.assertEqual(set(got), {"business_name", "companies", "product", "sample_data"})

	def test_companies_are_listed_only_where_the_site_chose_to(self):
		branding.set_business_name("Test Realty Group", [])
		self.assertEqual(branding.get()["companies"], [])
		frappe.db.set_global(branding.COMPANIES_KEY, "not a list")
		self.assertEqual(branding.get()["companies"], [])

	def test_a_name_is_needed_and_only_the_server_sets_it(self):
		self.assertRaises(frappe.ValidationError, branding.set_business_name, " ")
		self.assertNotIn(branding.set_business_name, frappe.whitelisted)
		self.assertIn(branding.get, frappe.guest_methods)

	def test_no_name_kept_and_several_companies_says_nothing(self):
		frappe.db.set_global(branding.NAME_KEY, None)
		# the companies ERPNext's tests leave behind are not this site's business
		real = [c for c in frappe.get_all("Company", pluck="name") if not c.startswith("_Test")]
		self.assertTrue(len(real) < len(frappe.get_all("Company")), "this site has no _Test companies to leave out")
		self.assertEqual(branding.business_name(), real[0] if len(real) == 1 else "")

	def test_the_platform_site_names_no_business(self):
		branding.set_business_name("Test Realty Group", ["Test Homes Ltd"])
		with patch("primeos.tenant_setup.is_platform_site", return_value=True):
			self.assertEqual(branding.get(), {
				"business_name": "", "companies": [], "product": branding.product_name(), "sample_data": False,
			})
