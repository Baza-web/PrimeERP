# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""Where a business is: its currency, time zone and financial year (countries.py)."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from primeos import countries, currency_sync, tenant_setup


class TestCountries(FrappeTestCase):
	def test_a_country_brings_its_own_currency_and_time_zone(self):
		for country, currency, zone in (
			("Sri Lanka", "LKR", "Asia/Colombo"), ("India", "INR", "Asia/Kolkata"),
			("United States", "USD", "America/New_York"), ("Germany", "EUR", "Europe/Berlin"),
			("Australia", "AUD", "Australia/Sydney"), ("United Arab Emirates", "AED", "Asia/Dubai"),
		):
			with self.subTest(country=country):
				self.assertEqual(countries.check(country), {"country": country, "currency": currency, "timezone": zone})

	def test_nothing_given_is_sri_lanka_and_another_currency_may_be_asked_for(self):
		self.assertEqual(countries.check()["currency"], "LKR")
		self.assertEqual(countries.check("Maldives", "usd")["currency"], "USD")
		for country, currency in (("Atlantis", None), ("India", "ZZZ")):
			with self.subTest(country=country), self.assertRaises(frappe.ValidationError):
				countries.check(country, currency)

	def test_every_country_offered_can_be_set_up(self):
		offered = countries.places()
		self.assertGreater(len(offered), 150)
		for row in offered:
			with self.subTest(country=row["country"]):
				self.assertEqual(countries.check(row["country"])["currency"], row["currency"])

	def test_the_financial_year_is_the_one_today_is_in(self):
		self.assertEqual(countries.year_around("Sri Lanka", "2026-12-22"), ("2026-04-01", "2027-03-31"))
		self.assertEqual(countries.year_around("United States", "2026-12-22"), ("2026-01-01", "2026-12-31"))
		self.assertEqual(countries.year_around("India", "2027-02-01"), ("2026-04-01", "2027-03-31"))
		self.assertEqual(countries.year_around("India", "2026-04-01"), ("2026-04-01", "2027-03-31"))
		self.assertEqual(countries.year_around("Australia", "2026-06-30"), ("2025-07-01", "2026-06-30"))

	def test_setting_up_hands_the_country_on(self):
		asked = {}

		def wizard(args):
			asked.update(args)
			return {"status": "fail", "fail": "stopped here by the test"}

		real = frappe.get_all
		no_companies = lambda doctype, *a, **k: [] if doctype == "Company" else real(doctype, *a, **k)  # noqa: E731
		with patch("frappe.desk.page.setup_wizard.setup_wizard.setup_complete", wizard), \
				patch.object(frappe, "get_all", no_companies), self.assertRaises(frappe.ValidationError):
			tenant_setup.setup("Test Countries Ltd", "TCX", country="India")
		self.assertEqual((asked["country"], asked["currency"], asked["timezone"]), ("India", "INR", "Asia/Kolkata"))
		self.assertTrue(asked["fy_start_date"].endswith("-04-01"))

	def test_rates_are_kept_against_the_books_own_currency(self):
		with patch.object(frappe, "get_all", return_value=["INR", "INR"]):
			self.assertEqual(currency_sync.base_currency(), "INR")
		with patch.object(frappe, "get_all", return_value=["INR", "USD"]), \
				patch.object(frappe.db, "get_single_value", return_value="USD"):
			self.assertEqual(currency_sync.base_currency(), "USD")
		with patch.object(frappe, "get_all", return_value=[]):
			self.assertEqual(currency_sync.base_currency(), "LKR")
