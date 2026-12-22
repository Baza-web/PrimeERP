"""Keep the business name on a site that has one company and no name kept yet.

A site shows its one company's name anyway; keeping it means the name stays when the business
adds a second company. A site with several companies is given its name by hand
(`primeos.prime_os.branding.set_business_name`)."""

import frappe

from primeos.prime_os.branding import NAME_KEY, business_name


def execute():
	if not frappe.db.get_global(NAME_KEY) and business_name():
		frappe.db.set_global(NAME_KEY, business_name())
