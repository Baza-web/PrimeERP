# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

from unittest.mock import MagicMock, patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import nowdate

from primeos.currency_sync import DEFAULT_BASE_CURRENCY, sync_exchange_rates, sync_exchange_rates_now
from primeos.prime_os.currency_report import rates_overview

# ISO 4217 reserves XTS for testing; XTT/XTU are unassigned, so none can clash with real data.
TWO_DATES, ONE_DATE, NEVER_SYNCED = "XTS", "XTT", "XTU"
TEST_CURRENCIES = (TWO_DATES, ONE_DATE, NEVER_SYNCED)


def _store(from_currency, to_currency, rate, date):
	frappe.get_doc({
		"doctype": "Currency Exchange", "from_currency": from_currency, "to_currency": to_currency,
		"exchange_rate": rate, "date": date,
	}).insert(ignore_permissions=True)


class TestCurrencyReport(FrappeTestCase):
	def setUp(self):
		for code in TEST_CURRENCIES:
			if not frappe.db.exists("Currency", code):
				frappe.get_doc({"doctype": "Currency", "currency_name": code, "enabled": 1}).insert(
					ignore_permissions=True
				)
			else:
				frappe.db.set_value("Currency", code, "enabled", 1)

		_store(DEFAULT_BASE_CURRENCY, TWO_DATES, 0.01, "2099-01-01")
		_store(TWO_DATES, DEFAULT_BASE_CURRENCY, 100, "2099-01-01")
		_store(DEFAULT_BASE_CURRENCY, TWO_DATES, 0.0090909, "2099-01-02")
		_store(TWO_DATES, DEFAULT_BASE_CURRENCY, 110, "2099-01-02")
		_store(DEFAULT_BASE_CURRENCY, ONE_DATE, 0.5, "2099-01-01")
		_store(ONE_DATE, DEFAULT_BASE_CURRENCY, 2, "2099-01-01")

		self.noise_user = "test_currency_noise@primelands.lk"
		if not frappe.db.exists("User", self.noise_user):
			frappe.get_doc({
				"doctype": "User", "email": self.noise_user, "first_name": "Noise", "send_welcome_email": 0,
			}).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")
		for code in TEST_CURRENCIES:
			frappe.db.delete("Currency Exchange", {"from_currency": code})
			frappe.db.delete("Currency Exchange", {"to_currency": code})
			frappe.delete_doc("Currency", code, force=True, ignore_permissions=True)
		frappe.delete_doc("User", self.noise_user, force=True, ignore_permissions=True)
		frappe.db.commit()

	def _row(self, currency):
		return next(row for row in rates_overview()["rates"] if row["currency"] == currency)

	def test_latest_rate_and_stored_inverse_come_from_newest_date(self):
		row = self._row(TWO_DATES)
		self.assertEqual(str(row["date"]), "2099-01-02")
		self.assertAlmostEqual(row["rate"], 0.0090909, places=6)
		self.assertEqual(row["inverse"], 110)

	def test_change_is_measured_against_previous_stored_date(self):
		row = self._row(TWO_DATES)
		self.assertEqual(str(row["previous_date"]), "2099-01-01")
		self.assertAlmostEqual(row["change_pct"], 10.0)

	def test_single_stored_date_reports_no_change(self):
		row = self._row(ONE_DATE)
		self.assertEqual(row["inverse"], 2)
		self.assertIsNone(row["change_pct"])
		self.assertIsNone(row["previous_date"])

	def test_enabled_currency_never_synced_is_listed_without_rate(self):
		row = self._row(NEVER_SYNCED)
		self.assertIsNone(row["rate"])
		self.assertIsNone(row["inverse"])

	def test_base_currency_is_not_listed_against_itself(self):
		currencies = [row["currency"] for row in rates_overview()["rates"]]
		self.assertNotIn(DEFAULT_BASE_CURRENCY, currencies)

	def test_sync_is_idempotent_per_day(self):
		def fake_response(rate):
			response = MagicMock()
			response.json.return_value = {"result": "success", "rates": {TWO_DATES: rate}}
			return response

		with patch("primeos.currency_sync.requests.get", return_value=fake_response(0.02)):
			sync_exchange_rates()
		with patch("primeos.currency_sync.requests.get", return_value=fake_response(0.025)):
			result = sync_exchange_rates()

		self.assertIn(TWO_DATES, result["updated_currencies"])
		today = {"date": nowdate()}
		outward = frappe.get_all(
			"Currency Exchange",
			filters={**today, "from_currency": DEFAULT_BASE_CURRENCY, "to_currency": TWO_DATES},
			pluck="exchange_rate",
		)
		inward = frappe.get_all(
			"Currency Exchange",
			filters={**today, "from_currency": TWO_DATES, "to_currency": DEFAULT_BASE_CURRENCY},
			pluck="exchange_rate",
		)
		self.assertEqual(outward, [0.025])
		self.assertEqual(len(inward), 1)
		self.assertAlmostEqual(inward[0], 40, places=3)

	def test_manual_sync_requires_system_manager(self):
		frappe.set_user(self.noise_user)
		# If the guard ever regresses, fail here rather than run a real network sync.
		with patch("primeos.currency_sync.requests.get", side_effect=AssertionError("guard bypassed")):
			with self.assertRaises(frappe.PermissionError):
				sync_exchange_rates_now()

	def test_overview_denied_without_currency_exchange_read(self):
		frappe.set_user(self.noise_user)
		with self.assertRaises(frappe.PermissionError):
			rates_overview()
