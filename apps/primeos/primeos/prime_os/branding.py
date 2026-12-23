# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Whose system this is: the business name a site shows on its sign-in page and in its menu.

Every business has a site of its own, and the sign-in pages would otherwise look the same. The
name is kept on the site (a site-wide default), set when the site is set up for its business.
A site with no name kept and exactly one company shows that company's name; otherwise none.

The sign-in page is shown to people who are not signed in, so `get` answers anyone. It says the
business name, whether sample data is loaded (the app marks itself while it is) and, only where
the site has chosen to list them, the names of its companies: nothing else, and not whether this is the platform's own site (which shows no name at all)."""

import json

import frappe

NAME_KEY = "primeos_business_name"
COMPANIES_KEY = "primeos_login_companies"
# set by primeos.demo while its sample records are on the site
SAMPLE_KEY = "primeos_sample_data"
# what the product calls itself here. The first site is Prime's own system, PRIME OS; a business
# that takes the product from the platform gets it under the name it is sold by.
PRODUCT_KEY = "primeos_product_name"
PRODUCT = "PRIME OS"
PRODUCT_SOLD = "RealtyOS"
# the companies ERPNext's own tests leave behind on a development site. No backslash before the
# underscore: frappe escapes the pattern again, and an escaped one matches nothing.
TEST_COMPANIES = "_Test%"


def business_name():
	name = (frappe.db.get_global(NAME_KEY) or "").strip()
	if name:
		return name
	companies = frappe.get_all("Company", filters={"name": ["not like", TEST_COMPANIES]}, pluck="name", limit=2)
	return companies[0] if len(companies) == 1 else ""


def product_name():
	return (frappe.db.get_global(PRODUCT_KEY) or "").strip() or PRODUCT


def set_business_name(name, login_companies=None):
	"""Keep the business name (and, if given, the company names the sign-in page lists; an empty
	list clears them). The caller commits. For the server's own use: it is not whitelisted."""
	name = (name or "").strip()
	if not name:
		frappe.throw("Give the business name.")
	frappe.db.set_global(NAME_KEY, name[:140])
	if login_companies is not None:
		names = [str(c).strip()[:140] for c in login_companies if str(c).strip()][:12]
		frappe.db.set_global(COMPANIES_KEY, json.dumps(names) if names else None)
	return {"business_name": business_name(), "login_companies": login_companies_listed()}


def login_companies_listed():
	try:
		names = json.loads(frappe.db.get_global(COMPANIES_KEY) or "[]")
	except ValueError:
		return []
	return [n for n in names if isinstance(n, str)] if isinstance(names, list) else []


@frappe.whitelist(allow_guest=True)
def get():
	from primeos.tenant_setup import is_platform_site

	if is_platform_site():
		return {"business_name": "", "companies": [], "product": product_name(), "sample_data": False}
	return {
		"business_name": business_name(), "companies": login_companies_listed(), "product": product_name(),
		"sample_data": bool(frappe.db.get_global(SAMPLE_KEY)),
	}
