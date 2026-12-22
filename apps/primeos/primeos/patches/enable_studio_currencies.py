"""Enable the currencies Studio prices can be shown in, so the daily rate sync records them."""

import frappe

from primeos.property.studio import DISPLAY_CURRENCIES


def execute():
	for currency in DISPLAY_CURRENCIES:
		if frappe.db.exists("Currency", currency):
			frappe.db.set_value("Currency", currency, "enabled", 1)
	try:
		from primeos.currency_sync import sync_exchange_rates

		sync_exchange_rates()
	except Exception:
		# no network during the migration: the daily sync records the rates later
		frappe.log_error(title="Studio currencies: first rate sync skipped")
