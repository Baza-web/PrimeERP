"""Set up a new tenant: a company of its own on a site of its own, and its owner accounts.

Every business that uses PRIME OS has its own site, so its own database: nothing is shared with
another business. `bench new-site … --install-app erpnext --install-app hrms --install-app primeos`
makes the empty site; this module does what the setup wizard would, without a person clicking
through it, and adds the owners.

Run inside the bench, once the site exists:
	bench --site <site> execute primeos.tenant_setup.complete_setup --kwargs "{'company': 'Acme', 'abbr': 'ACME'}"
or, with the owners (their passwords come on standard input, never on the command line or in a file
kept in the repository):
	cd sites && ../env/bin/python ../apps/primeos/primeos/tenant_setup.py <site> < tenant.json
where tenant.json is {"company": "...", "abbr": "...", "country": "...", "owners": [{"email": "...", "first_name": "...", "password": "..."}]}.
Both are safe to run again: a company or an owner already there is left as it is, and so is
that owner's password (give "reset_password": true for an owner to set it again).
"""

import json
import sys

import frappe
from frappe.utils import cint

from primeos import countries

# roles every signed-in user has anyway, or that stand for the system itself
AUTOMATIC_ROLES = ("Administrator", "Guest", "All", "Desk User")
# the role that runs the Platform console. It means something only on the platform's own site,
# and an owner of a business is never given it.
PLATFORM_ROLE = "Platform Admin"


def is_platform_site():
	"""Is this the platform's own site (the one with the console), not a business's?"""
	return cint(frappe.conf.get("primeos_platform")) == 1


def complete_setup(company, abbr, country=None, currency=None, language="en"):
	"""Finish the site's first-run setup with this company. Does nothing once the site is set up.

	Its books are kept in the currency of its country (Sri Lanka unless another is given), or in
	`currency` when the business asked for another. ERPNext does not let that change once anything
	has been posted."""
	company, abbr = (company or "").strip(), (abbr or "").strip().upper()
	if not company or not abbr:
		frappe.throw("Give the company's name and its short code.")
	from primeos.prime_os.branding import NAME_KEY, PRODUCT_KEY, PRODUCT_SOLD, TEST_COMPANIES, set_business_name

	if frappe.db.exists("Company", company):
		# a site set up before sites kept their name
		if not frappe.db.get_global(NAME_KEY):
			set_business_name(company)
			frappe.db.commit()
		return {"company": company, "created": False}
	if frappe.get_all("Company", filters={"name": ["not like", TEST_COMPANIES]}, limit=1):
		frappe.throw("This site already belongs to another company. Each tenant has a site of its own.")

	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	where = countries.check(country, currency)
	year_start, year_end = countries.year_around(where["country"])
	result = setup_complete({
		"language": language, "country": where["country"], "timezone": where["timezone"], "currency": where["currency"],
		"company_name": company, "company_abbr": abbr, "chart_of_accounts": "Standard",
		"fy_start_date": year_start, "fy_end_date": year_end,
		"full_name": "Administrator", "setup_demo": 0,
	})
	if isinstance(result, dict) and result.get("status") == "fail":
		frappe.throw(f"Setup failed: {result.get('fail') or result}")
	if not frappe.db.exists("Company", company):
		frappe.throw("Setup finished without making the company. Nothing more was done.")
	# what the sign-in page and the menu call this site
	set_business_name(company)
	frappe.db.set_global(PRODUCT_KEY, PRODUCT_SOLD)
	# the currencies its prices can be shown in; the daily sync records their rates
	from primeos.property.studio import DISPLAY_CURRENCIES

	for shown in DISPLAY_CURRENCIES:
		if frappe.db.exists("Currency", shown):
			frappe.db.set_value("Currency", shown, "enabled", 1)
	frappe.db.commit()
	return {"company": company, "created": True, "currency": where["currency"]}


def owner_roles():
	"""Every role a person can hold: an owner sees and does everything in their own business."""
	return frappe.get_all(
		"Role",
		# desk roles only: Customer, Supplier and the like are for people outside the business
		filters={"disabled": 0, "desk_access": 1, "name": ["not in", (*AUTOMATIC_ROLES, PLATFORM_ROLE)]},
		pluck="name", order_by="name",
	)


# how long a set-password link handed to a new owner works
LINK_DAYS = 7


def add_owner(email, first_name=None, password=None, reset_password=False, link=False):
	"""Make an owner account, or bring an existing one up to an owner's roles.

	An owner's company access is not restricted (no Company user permission), and no welcome email
	is sent: the password is the one the business asked for, set here on a new account. An account
	already there keeps the password its owner has, unless `reset_password` is given.

	Nothing is committed here: the caller does that."""
	if is_platform_site():
		frappe.throw("This is the platform's own site. It has platform admins, not owners.")
	email = (email or "").strip().lower()
	if not email or "@" not in email:
		frappe.throw("Give the owner's email address.")
	created = not frappe.db.exists("User", email)
	if created:
		user = frappe.get_doc({
			"doctype": "User", "email": email, "first_name": (first_name or email.split("@")[0].title()).strip(),
			"enabled": 1, "send_welcome_email": 0, "user_type": "System User",
		})
		user.flags.no_welcome_mail = True
		user.insert(ignore_permissions=True)
	else:
		user = frappe.get_doc("User", email)
	have = {r.role for r in user.roles}
	missing = [role for role in owner_roles() if role not in have]
	if missing:
		user.add_roles(*missing)
		user.reload()
	# some roles do not stay on a person who is not on the payroll (HR takes them off again)
	added = len({r.role for r in user.roles} - have)
	if password and (created or reset_password):
		# The owner chose this password. It is set as given, even where the site's own strength
		# rule would refuse it; the owner is told to change it after first sign-in.
		from frappe.utils.password import update_password

		update_password(email, password)
	out = {"email": email, "created": created, "roles_added": added}
	if link:
		# No password is chosen for the owner: they get a link and choose their own.
		out["link"] = at_own_address(user._reset_password(send_email=False))
	return out


def at_own_address(link):
	"""The link, at the address people reach this site by (site_config `host_name`).

	Frappe builds a link from that address and then adds the port its own web server listens on,
	where the bench names one (`webserver_port`, as a bench in containers does). Nobody outside
	the server can open that port: the link has to be at the public address, as it is."""
	from urllib.parse import urlsplit, urlunsplit

	own = urlsplit((frappe.conf.get("host_name") or "").strip())
	if own.scheme not in ("http", "https") or not own.netloc:
		return link
	made = urlsplit(link)
	return urlunsplit((own.scheme, own.netloc, made.path, made.query, made.fragment))


def _week_long_links():
	"""A set-password link from this site works for LINK_DAYS (Frappe's own default is 20
	minutes). The setting is the site's: it covers its forgotten-password links too."""
	if cint(frappe.db.get_single_value("System Settings", "reset_password_link_expiry_duration")) != LINK_DAYS * 86400:
		frappe.db.set_single_value("System Settings", "reset_password_link_expiry_duration", LINK_DAYS * 86400)


def setup(company, abbr, owners=None, country=None, currency=None):
	"""Set this site up for a business and hand back a set-password link for each owner. Used by
	the Platform console's provisioner (saas_platform/run_job.py); no password passes through it.
	The caller commits."""
	out = {"setup": complete_setup(company, abbr, country, currency)}
	out["owners"] = owner_links(owners)
	return out


def owner_links(owners):
	"""Add owners to a site that is already set up, or give them a fresh link. The caller commits.

	One owner who cannot be added (an address the site will not take, say) does not hold up the
	rest: what was done for that one is undone, and the answer carries {"email", "error"} in
	place of a link."""
	if is_platform_site():
		frappe.throw("This is the platform's own site. It has platform admins, not owners.")
	_week_long_links()
	out = []
	for o in owners or []:
		frappe.db.savepoint("primeos_owner")
		try:
			out.append(add_owner(o["email"], o.get("first_name"), link=True))
		except Exception as error:
			frappe.db.rollback(save_point="primeos_owner")
			frappe.clear_messages()
			out.append({"email": (o.get("email") or "").strip().lower(), "error": str(error)[:300] or type(error).__name__})
	return out


def run(site):
	"""Set up `site` from the JSON on standard input (see the module note)."""
	spec = json.load(sys.stdin)
	frappe.init(site=site)
	frappe.connect()
	try:
		frappe.set_user("Administrator")
		out = {"setup": complete_setup(spec["company"], spec["abbr"], spec.get("country"), spec.get("currency"))}
		out["owners"] = [
			add_owner(o["email"], o.get("first_name"), o.get("password"), bool(o.get("reset_password")))
			for o in spec.get("owners") or []
		]
		frappe.db.commit()
		print(json.dumps(out))
	finally:
		frappe.destroy()


if __name__ == "__main__":
	run(sys.argv[1])
