# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Currency Exchange screen: a read view over the `Currency Exchange` records
`primeos.currency_sync` already writes daily (DATABASE_ARCHITECTURE.md §5).

No new doctype. Every figure comes from stored records: the latest rate per tracked currency,
its stored reverse record (X -> base, kept by the sync itself, so no precision is lost by
inverting), and the change against the previous date that currency has a stored record for --
shown only when such a date exists. The approved mockup's "Next sync in 23h 58m" countdown is
not reproduced: Frappe's daily scheduler fires on the first tick after midnight rather than at a
fixed time, so any countdown would be a guess. Whether the scheduler is actually enabled on this
site is reported as-is instead.
"""

from urllib.parse import urlparse

import frappe
from frappe.utils.scheduler import is_scheduler_disabled

from primeos.currency_sync import DEFAULT_BASE_CURRENCY, EXCHANGE_RATE_SOURCE_URL


def _history(currencies, from_base):
	"""Map each tracked currency to its stored records against the base currency, newest date
	first: base -> currency when `from_base`, else currency -> base."""
	if not currencies:
		return {}
	if from_base:
		other_side = "to_currency"
		filters = {"from_currency": DEFAULT_BASE_CURRENCY, "to_currency": ["in", currencies]}
	else:
		other_side = "from_currency"
		filters = {"from_currency": ["in", currencies], "to_currency": DEFAULT_BASE_CURRENCY}
	records = frappe.get_all(
		"Currency Exchange",
		filters=filters,
		fields=[other_side, "exchange_rate", "date", "modified"],
		order_by="date desc",
	)
	history = {}
	for row in records:
		history.setdefault(row[other_side], []).append(row)
	return history


@frappe.whitelist()
def rates_overview():
	frappe.has_permission("Currency Exchange", "read", throw=True)

	base = DEFAULT_BASE_CURRENCY
	tracked = sorted(
		name for name in frappe.get_all("Currency", filters={"enabled": 1}, pluck="name") if name != base
	)
	outward = _history(tracked, from_base=True)
	inward = _history(tracked, from_base=False)

	rows = []
	for currency in tracked:
		out_records = outward.get(currency, [])
		in_records = inward.get(currency, [])
		latest = out_records[0] if out_records else None
		latest_inverse = in_records[0] if in_records else None
		previous_inverse = in_records[1] if len(in_records) > 1 else None

		change_pct = None
		if latest_inverse and previous_inverse and previous_inverse.exchange_rate:
			change_pct = (
				(latest_inverse.exchange_rate - previous_inverse.exchange_rate)
				/ previous_inverse.exchange_rate
				* 100
			)

		rows.append(
			{
				"currency": currency,
				"rate": latest.exchange_rate if latest else None,
				"inverse": latest_inverse.exchange_rate if latest_inverse else None,
				"date": latest.date if latest else None,
				"updated_at": latest.modified if latest else None,
				"previous_date": previous_inverse.date if previous_inverse else None,
				"change_pct": change_pct,
			}
		)

	synced = [row["updated_at"] for row in rows if row["updated_at"]]
	return {
		"base_currency": base,
		"source": urlparse(EXCHANGE_RATE_SOURCE_URL).hostname,
		"last_synced": max(synced) if synced else None,
		"scheduler_enabled": not is_scheduler_disabled(),
		"can_sync": "System Manager" in frappe.get_roles(),
		"rates": rows,
	}
