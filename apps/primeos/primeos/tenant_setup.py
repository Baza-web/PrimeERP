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
where tenant.json is {"company": "...", "abbr": "...", "owners": [{"email": "...", "first_name": "...", "password": "..."}]}.
Both are safe to run again: a company or an owner already there is left as it is, and so is
that owner's password (give "reset_password": true for an owner to set it again).
"""

import json
import sys

import frappe
from frappe.utils import getdate, nowdate

# roles every signed-in user has anyway, or that stand for the system itself
AUTOMATIC_ROLES = ("Administrator", "Guest", "All", "Desk User")


def complete_setup(company, abbr, country="Sri Lanka", currency="LKR", timezone="Asia/Colombo", language="en"):
	"""Finish the site's first-run setup with this company. Does nothing once the site is set up."""
	company, abbr = (company or "").strip(), (abbr or "").strip().upper()
	if not company or not abbr:
		frappe.throw("Give the company's name and its short code.")
	if frappe.db.exists("Company", company):
		return {"company": company, "created": False}
	if frappe.get_all("Company", filters={"name": ["not like", "\\_Test%"]}, limit=1):
		frappe.throw("This site already belongs to another company. Each tenant has a site of its own.")

	from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

	year = getdate(nowdate()).year
	result = setup_complete({
		"language": language, "country": country, "timezone": timezone, "currency": currency,
		"company_name": company, "company_abbr": abbr, "chart_of_accounts": "Standard",
		# the calendar year, as the group's first site uses
		"fy_start_date": f"{year}-01-01", "fy_end_date": f"{year}-12-31",
		"full_name": "Administrator", "setup_demo": 0,
	})
	if isinstance(result, dict) and result.get("status") == "fail":
		frappe.throw(f"Setup failed: {result.get('fail') or result}")
	if not frappe.db.exists("Company", company):
		frappe.throw("Setup finished without making the company. Nothing more was done.")
	frappe.db.commit()
	return {"company": company, "created": True}


def owner_roles():
	"""Every role a person can hold: an owner sees and does everything in their own business."""
	return frappe.get_all(
		"Role",
		# desk roles only: Customer, Supplier and the like are for people outside the business
		filters={"disabled": 0, "desk_access": 1, "name": ["not in", AUTOMATIC_ROLES]},
		pluck="name", order_by="name",
	)


def add_owner(email, first_name=None, password=None, reset_password=False):
	"""Make an owner account, or bring an existing one up to an owner's roles.

	An owner's company access is not restricted (no Company user permission), and no welcome email
	is sent: the password is the one the business asked for, set here on a new account. An account
	already there keeps the password its owner has, unless `reset_password` is given.

	Nothing is committed here: the caller does that."""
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
	return {"email": email, "created": created, "roles_added": added}


def run(site):
	"""Set up `site` from the JSON on standard input (see the module note)."""
	spec = json.load(sys.stdin)
	frappe.init(site=site)
	frappe.connect()
	try:
		frappe.set_user("Administrator")
		out = {"setup": complete_setup(spec["company"], spec["abbr"])}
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
