"""Multi-currency exchange rate sync for Prime OS.

Populates Frappe's built-in `Currency Exchange` doctype daily, so ERPNext's
native multi-currency conversion (sales, collections, reporting) works
against live rates for every enabled Currency, without a manual rate entry.

Source: https://open.er-api.com (free, keyless, daily-updated mid-market
rates; part of the exchangerate-api.com project). The user asked for
fawazahmed0/exchange-api specifically, but that project serves its data
from cdn.jsdelivr.net / currency-api.pages.dev, which this environment's
network policy does not allow reaching. open.er-api.com is already
allow-listed here and is functionally equivalent for this purpose (free,
no API key, daily update, includes LKR) -- flagged in ORG_SETUP.md /
BRD.md rather than silently swapped.
"""

import os

import requests

import frappe
from frappe.utils import nowdate

EXCHANGE_RATE_SOURCE_URL = "https://open.er-api.com/v6/latest/{base}"
DEFAULT_BASE_CURRENCY = "LKR"
REQUEST_TIMEOUT_SECONDS = 15

# Verify against the system CA bundle rather than requests' vendored
# certifi store: on Debian/Ubuntu-based images (frappe/bench included)
# this is the trust store `update-ca-certificates` writes to, so it
# picks up a locally-trusted intercepting proxy (e.g. this dev sandbox)
# the same way curl/system tools already do, while still verifying
# normally in production, where no such proxy cert is installed.
_SYSTEM_CA_BUNDLE = "/etc/ssl/certs/ca-certificates.crt"


def _tls_verify_option():
	return _SYSTEM_CA_BUNDLE if os.path.exists(_SYSTEM_CA_BUNDLE) else True


def sync_exchange_rates(base_currency: str | None = None) -> dict:
	"""Fetch latest rates and upsert `Currency Exchange` records (both
	directions) for every enabled Currency against the base currency.

	Safe to call repeatedly (idempotent per calendar day): an existing
	record for the same from/to/date is updated in place, not duplicated.
	"""
	base_currency = base_currency or DEFAULT_BASE_CURRENCY

	response = requests.get(
		EXCHANGE_RATE_SOURCE_URL.format(base=base_currency),
		timeout=REQUEST_TIMEOUT_SECONDS,
		verify=_tls_verify_option(),
	)
	response.raise_for_status()
	payload = response.json()

	if payload.get("result") != "success":
		frappe.log_error(
			title="Prime OS currency sync failed",
			message=f"Unexpected response from exchange rate source: {payload}",
		)
		return {"status": "error", "detail": "unexpected_response"}

	rates = payload.get("rates", {})
	today = nowdate()
	updated = []

	enabled_currencies = frappe.get_all("Currency", filters={"enabled": 1}, pluck="name")

	for currency in enabled_currencies:
		if currency == base_currency:
			continue
		rate = rates.get(currency)
		if not rate:
			continue
		_upsert_currency_exchange(base_currency, currency, rate, today)
		_upsert_currency_exchange(currency, base_currency, 1 / rate, today)
		updated.append(currency)

	frappe.db.commit()
	return {"status": "ok", "base_currency": base_currency, "date": today, "updated_currencies": updated}


def _upsert_currency_exchange(from_currency: str, to_currency: str, rate: float, date: str) -> None:
	existing_name = frappe.db.get_value(
		"Currency Exchange",
		{"from_currency": from_currency, "to_currency": to_currency, "date": date},
	)
	if existing_name:
		doc = frappe.get_doc("Currency Exchange", existing_name)
		doc.exchange_rate = rate
		doc.save(ignore_permissions=True)
	else:
		frappe.get_doc(
			{
				"doctype": "Currency Exchange",
				"date": date,
				"from_currency": from_currency,
				"to_currency": to_currency,
				"exchange_rate": rate,
			}
		).insert(ignore_permissions=True)


@frappe.whitelist()
def sync_exchange_rates_now():
	"""Whitelisted manual trigger (e.g. a 'Sync Now' button), in addition
	to the daily scheduled task registered in hooks.py."""
	# Not frappe.only_for(): it returns early whenever flags.in_test is set, so the guard
	# could never be covered by a test.
	if "System Manager" not in frappe.get_roles():
		frappe.throw(frappe._("Only a System Manager can trigger a currency sync."), frappe.PermissionError)
	return sync_exchange_rates()
