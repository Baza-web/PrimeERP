# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Who may open the Accounts department.

Two things have to be true, and both are read on the server for every call:

1. the department is switched on for this business's site: `primeos_accounts` in the site's own
   site_config.json. It is off unless set, no one can set it from the browser, and the platform's
   own site never has it (`is_on`);
2. the person has been given access: ERPNext's own Accounts User or Accounts Manager role, which
   the business's owner gives from the Admin Panel (people.py).

What a person may then do is ERPNext's to say: every document is read, made, submitted and
cancelled under its permissions. Which companies they see is access.company_scope, as in every
other report, and the test companies ERPNext leaves on a development site are never among them.

The books are ERPNext's. Nothing in this package keeps a figure of its own."""

import frappe
from frappe import _
from frappe.utils import cint, getdate, nowdate

from primeos.prime_os.access import company_scope, visible_companies
from primeos.tenant_setup import is_platform_site

SWITCH = "primeos_accounts"
USER, MANAGER = "Accounts User", "Accounts Manager"
ROLES = (USER, MANAGER)


def is_on():
	"""Is the Accounts department switched on for this site?"""
	return bool(cint(frappe.conf.get(SWITCH))) and not is_platform_site()


def has_access(user=None):
	return bool(set(ROLES) & set(frappe.get_roles(user or frappe.session.user)))


def guard():
	"""The first line of everything a browser can call here."""
	if not is_on():
		frappe.throw(_("The Accounts department is not switched on for this business."), frappe.PermissionError)
	if not has_access():
		frappe.throw(
			_("You have not been given access to Accounts. The owner of the business can give it in the Admin Panel."),
			frappe.PermissionError,
		)


def companies():
	"""The companies whose books this person may see."""
	guard()
	return visible_companies(company_scope(None))


def one_company(company):
	"""The company asked for, if its books are this person's to see."""
	guard()
	if not company or not isinstance(company, str):
		frappe.throw(_("Choose a company."))
	company_scope(company)
	if company not in visible_companies([company]):
		frappe.throw(_("There is no company called {0}.").format(company), frappe.PermissionError)
	return company


def one_account(account, company, kinds=None):
	"""An account of this company, as (name, account_type, ...). Another company's is refused."""
	row = None
	if account and isinstance(account, str):
		row = frappe.db.get_value(
			"Account", account,
			["name", "account_name", "company", "is_group", "account_type", "root_type", "account_currency", "disabled"],
			as_dict=True,
		)
	if not row or row.company != company:
		frappe.throw(_("{0} is not an account of {1}.").format(account or _("That"), company), frappe.PermissionError)
	if kinds and row.account_type not in kinds:
		frappe.throw(_("{0} is not a {1} account.").format(account, _(" or ").join(k.lower() for k in kinds)))
	return row


def currency_of(company):
	return frappe.get_cached_value("Company", company, "default_currency")


def dates(from_date=None, to_date=None):
	"""The days a report covers. Nothing given means this month so far."""
	end = getdate(to_date) if to_date else getdate(nowdate())
	start = getdate(from_date) if from_date else end.replace(day=1)
	if start > end:
		frappe.throw(_("The first day comes after the last day."))
	return start, end
