# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""What the site's bare address opens."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.website.path_resolver import resolve_redirect
from frappe.website.utils import get_home_page


class TestFrontDoor(FrappeTestCase):
	def test_the_bare_address_opens_prime_os_for_everybody(self):
		frappe.cache.delete_key("website_redirects")
		for user in ("Guest", "Administrator"):
			frappe.set_user(user)
			with self.assertRaises(frappe.Redirect) as sent:
				resolve_redirect("")
			self.assertEqual((frappe.flags.redirect_location, sent.exception.http_status_code), ("/prime-os", 302))
			self.assertEqual(get_home_page(), "prime-os")
		frappe.set_user("Administrator")

	def test_other_addresses_stay_as_they_are(self):
		for path in ("prime-os", "prime-os/studio", "app", "login", "update-password"):
			self.assertIsNone(resolve_redirect(path))
