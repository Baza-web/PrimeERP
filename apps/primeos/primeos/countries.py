"""Where a business is: the currency its books are kept in, its time zone, and when its financial
year starts. Used when a new business is set up (tenant_setup.py) and to offer the choice on the
platform console. The facts come from Frappe's own list of countries; what it leaves out, or gives
the wrong way round for a business (a country's most remote time zone first), is put right here."""

import frappe
from frappe.utils import getdate, nowdate

HOME = "Sri Lanka"

# the time zone most of the country's business keeps, where the country has several
TIME_ZONES = {
	"United States": "America/New_York", "Canada": "America/Toronto", "Australia": "Australia/Sydney",
	"New Zealand": "Pacific/Auckland", "Brazil": "America/Sao_Paulo", "Mexico": "America/Mexico_City",
	"Indonesia": "Asia/Jakarta", "Malaysia": "Asia/Kuala_Lumpur", "Spain": "Europe/Madrid",
	"Portugal": "Europe/Lisbon", "Chile": "America/Santiago", "China": "Asia/Shanghai",
	"Russian Federation": "Europe/Moscow", "Kazakhstan": "Asia/Almaty", "Argentina": "America/Argentina/Buenos_Aires",
}
# the first month of the usual financial year, where it is not January
YEAR_STARTS = {"Sri Lanka": 4, "India": 4, "Japan": 4, "New Zealand": 4, "Australia": 7, "Pakistan": 7, "Bangladesh": 7}


def _all():
	from frappe.geo.country_info import get_all

	return get_all()


def place(country):
	"""{"country", "currency", "timezone"} or None: a country Frappe has no currency or time zone
	for is not offered, as a business there could not be set up right."""
	facts = _all().get(country or "")
	if not facts:
		return None
	zones = facts.get("timezones") or []
	currency, timezone = facts.get("currency"), TIME_ZONES.get(country) or (zones[0] if zones else None)
	if not currency or not timezone or not frappe.db.exists("Country", country) or not frappe.db.exists("Currency", currency):
		return None
	return {"country": country, "currency": currency, "timezone": timezone}


def places():
	have = set(frappe.get_all("Country", pluck="name"))
	currencies = set(frappe.get_all("Currency", pluck="name"))
	return [
		{"country": name, "currency": facts["currency"]}
		for name, facts in sorted(_all().items())
		if name in have and facts.get("currency") in currencies and (facts.get("timezones") or name in TIME_ZONES)
	]


def check(country=None, currency=None):
	"""The country and currency asked for a business, or the country's own currency when none is
	given. Raises, in plain words, for one that cannot be used."""
	country = (country or "").strip() or HOME
	found = place(country)
	if not found:
		frappe.throw(f"{country} is not a country a business can be set up in here.")
	currency = (currency or "").strip().upper() or found["currency"]
	if not frappe.db.exists("Currency", currency):
		frappe.throw(f"{currency} is not a currency.")
	return {**found, "currency": currency}


def year_around(country, day=None):
	"""The first and last day of the financial year that `day` (today) falls in."""
	from frappe.utils import add_days, add_months

	day = getdate(day or nowdate())
	month = YEAR_STARTS.get(country, 1)
	start = getdate(f"{day.year if day.month >= month else day.year - 1}-{month:02d}-01")
	return str(start), str(add_days(add_months(start, 12), -1))
