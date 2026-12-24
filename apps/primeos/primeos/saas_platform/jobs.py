"""The provisioner's side of the Platform console. Run by root on the server
(infra/server/tenant_provision.py, through saas_platform/run_job.py); nothing here can be called
from a browser.

    pending()                  what is waiting to be done, worked out from the Tenant records
    report(site, ...)          what the provisioner did, written back
    adopt(site, ...)           note down a site that was set up by hand before the console
    site_stats(owners)         run on a business's own site: how many people, last sign-in
    next_check()               the business to be checked now, if any (primeos/system_check)
    report_checks(site, ...)   what that check found

Nothing here commits: run_job does that when the function returns.
"""

import json
import re

import frappe
from frappe.utils import cint, flt, get_datetime, now_datetime, today

from primeos import plans
from primeos.saas_platform import api, client_list
from primeos.tenant_setup import PLATFORM_ROLE


def _platform_only():
	if not api.is_platform_site():
		frappe.throw("This is not the platform's site.")


def end_subscriptions():
	"""Suspend the businesses whose paid time is over, where the platform admin has asked for that
	(`sub_auto_suspend`). It only writes down that a suspension is wanted, as the console's own
	button does; the provisioner then carries it out. A business without that setting is never
	touched, however old its date."""
	_platform_only()
	ended = []
	names = frappe.get_all(
		"Tenant",
		filters={
			"status": "Live", "wanted": "Live", "sub_auto_suspend": 1, "sub_until": ["<", today()],
			"site": ["!=", api.this_site()],
		},
		pluck="name",
	)
	for name in names:
		frappe.db.savepoint("subscription")
		try:
			doc = frappe.get_doc("Tenant", name)
			if not api.has_ended(doc) or doc.wanted != "Live":
				continue
			doc.wanted = "Suspended"
			doc.sub_ended = 1
			doc.save(ignore_permissions=True)
			api._note(doc, "Suspended by itself: the subscription ended")
			ended.append(name)
		except Exception:
			# changed in the console at this very moment, say: looked at again in a minute
			frappe.db.rollback(save_point="subscription")
	return ended


def pending():
	_platform_only()
	try:
		end_subscriptions()
	except Exception:
		# e.g. new code on a site not migrated yet: the other businesses' work must still be done
		frappe.log_error("Subscriptions could not be looked at")
	try:
		client_list.follow()
	except Exception:
		frappe.log_error("The list of clients could not be looked at")
	jobs = []
	for name in frappe.get_all("Tenant", pluck="name", order_by="creation"):
		doc = frappe.get_doc("Tenant", name)
		if doc.site == api.this_site():
			continue  # the platform's own site is never set up, suspended or given owners from here
		owners = [{"email": o.email, "first_name": o.first_name} for o in doc.owners]
		base = {"site": doc.site, "business_name": doc.business_name, "note": doc.note, "request_id": doc.request_id}
		# "Setting up" still there when a run starts means the last run died part way: go on
		if doc.status in ("Requested", "Setting up"):
			jobs.append({**base, "kind": "create", "company": doc.company_name, "abbr": doc.abbr, "owners": owners,
				"country": doc.country, "currency": doc.currency})
		elif doc.status == "Waiting for address":
			jobs.append({**base, "kind": "address"})
		elif doc.status == "Live" and doc.wanted == "Suspended":
			jobs.append({**base, "kind": "suspend"})
		elif doc.status == "Suspended" and doc.wanted == "Live":
			jobs.append({**base, "kind": "resume"})
		if doc.status in ("Live", "Waiting for address"):
			todo = [
				{"email": o.email, "first_name": o.first_name}
				for o in doc.owners if o.state == "Waiting" or o.wants_link
			]
			if todo:
				jobs.append({**base, "kind": "owners", "owners": todo})
			if plans.known(doc.plan) != (doc.plan_on_site or ""):
				jobs.append({**base, "kind": "plan", "plan": plans.known(doc.plan)})
	return jobs


def live_sites():
	"""The businesses that are running, each with the owners whose set-password link is still
	shown in the console (the only people the business's site is asked about)."""
	_platform_only()
	out = []
	for name in frappe.get_all("Tenant", filters={"status": "Live", "site": ["!=", api.this_site()]}, pluck="name"):
		doc = frappe.get_doc("Tenant", name)
		out.append({
			"site": doc.site, "request_id": doc.request_id,
			"owners": [o.email for o in doc.owners if o.password_link],
		})
	return out


def report(
	site, status=None, note=None, owners=None, users=None, last_seen=None, link_used=None, site_made=None,
	request_id=None, plan_on_site=None,
):
	"""Write back what was done. `owners`: [{"email", "link"}] made or given a new link.
	`link_used`: owners who have chosen their password, so their link is spent. `site_made`:
	the site and its database now exist.

	`request_id` says which request the provisioner is speaking of. The list it works from was
	read when its run started: a request withdrawn since, or withdrawn and asked for again under
	the same address, is another request, and answers `gone` with nothing written. With nothing
	to write, this only answers where the request stands now and what is wanted of it."""
	_platform_only()
	if not frappe.db.exists("Tenant", site):
		return {"site": site, "gone": True}
	doc = frappe.get_doc("Tenant", site)
	if request_id and doc.request_id != request_id:
		return {"site": site, "gone": True}
	if all(v is None for v in (status, note, owners, users, last_seen, link_used, site_made, plan_on_site)):
		return {"site": site, "status": doc.status, "wanted": doc.wanted}
	if status:
		if status == "Live" and not doc.set_up_on:
			doc.set_up_on = now_datetime()
		doc.status = status
	if site_made is not None:
		doc.site_made = 1 if site_made else 0
	if plan_on_site is not None:
		doc.plan_on_site = plan_on_site[:80]
	if note is not None:
		doc.note = (note or "")[:1000]
	by_email = {o.email: o for o in doc.owners}
	fresh = set()
	for o in owners or []:
		row = by_email.get((o.get("email") or "").lower())
		# one the site could not add stays waiting: it is not shown as added
		if not row or o.get("error"):
			continue
		row.state = "Added"
		row.wants_link = 0
		if o.get("link"):
			row.password_link = o["link"]
			row.link_made_on = now_datetime()
			fresh.add(row.email)
	for email in link_used or []:
		row = by_email.get((email or "").lower())
		# a link made in this very report is newer than what the site was asked
		if row and row.password_link and row.email not in fresh and not row.wants_link:
			row.password_link = None
	if users is not None:
		doc.users = users
	if last_seen:
		doc.last_seen = last_seen
	doc.save(ignore_permissions=True)
	return {"site": site, "status": doc.status, "wanted": doc.wanted}


# every running business is checked once a night, between these hours of the platform site's clock
NIGHT = range(1, 6)
RUNS_KEPT = 60  # of each business
EMAIL = re.compile(r"[^\s@<>\"']+@[^\s@<>\"']+")


def next_check():
	"""The one business to check now, or None: one that was asked for in the console, else, at
	night, one not checked since the night began. It is noted as started here and now, so a check
	that breaks off is not begun again every minute; the console says that it gave no answer."""
	_platform_only()
	now = now_datetime()
	live = frappe.get_all(
		"Tenant", filters={"status": "Live", "wanted": "Live", "site": ["!=", api.this_site()]},
		fields=["name", "check_wanted", "checked_on"], order_by="checked_on asc, creation asc",
	)
	due = next((t for t in live if t.check_wanted), None)
	if not due and now.hour in NIGHT:
		began = now.replace(hour=NIGHT[0], minute=0, second=0, microsecond=0)
		due = next((t for t in live if not t.checked_on or get_datetime(t.checked_on) < began), None)
	if not due:
		return None
	doc = frappe.get_doc("Tenant", due.name)
	by_hand = cint(doc.check_wanted)
	doc.check_wanted, doc.checked_on = 0, now
	doc.save(ignore_permissions=True)
	return {"site": doc.site, "request_id": doc.request_id, "by_hand": by_hand}


def report_checks(site, result=None, problem=None, by_hand=0, request_id=None):
	"""Keep what a check found, on the platform's site and nowhere else. `problem`: why it could
	not be run at all."""
	_platform_only()
	tenant = frappe.db.get_value("Tenant", site, ["business_name", "request_id"], as_dict=True)
	if not tenant or (request_id and tenant.request_id != request_id):
		return {"site": site, "gone": True}
	result = result or {}

	def words(value, most):
		return EMAIL.sub("(email)", str(value or ""))[:most]

	checks = [
		{
			"area": words(c.get("area"), 60), "check": words(c.get("check"), 200), "ok": bool(c.get("ok")),
			"detail": words(c.get("detail"), 600), "seconds": round(flt(c.get("seconds")), 2),
		}
		for c in (result.get("checks") or [])[:300]
	]
	if not checks and not problem:
		problem = "The check gave no answer."
	run = frappe.get_doc({
		"doctype": "Tenant Check Run", "tenant": site, "business_name": tenant.business_name,
		"passed": sum(1 for c in checks if c["ok"]), "failed": sum(1 for c in checks if not c["ok"]),
		"seconds": flt(result.get("seconds")), "by_hand": 1 if cint(by_hand) else 0,
		"sample_data": 1 if result.get("sample_data") else 0, "problem": words(problem, 500),
		"checks": json.dumps(checks),
	}).insert(ignore_permissions=True)
	old = frappe.get_all(
		"Tenant Check Run", filters={"tenant": site}, pluck="name", order_by="creation desc, name desc",
		limit_start=RUNS_KEPT, limit_page_length=500,
	)
	if old:
		frappe.db.delete("Tenant Check Run", {"name": ["in", old]})
	return {"site": site, "run": run.name}


def adopt(site, business_name, company_name=None, abbr="CO", owners=None):
	"""Note down a business whose site already runs. Safe to run again."""
	_platform_only()
	if frappe.db.exists("Tenant", site):
		return {"site": site, "adopted": False}
	doc = frappe.get_doc({
		"doctype": "Tenant", "business_name": business_name, "site": site,
		"company_name": company_name or business_name, "abbr": abbr, "status": "Live", "wanted": "Live",
		"note": "Set up before the console; noted here.", "set_up_on": now_datetime(), "site_made": 1,
		"owners": [{"email": e, "state": "Added"} for e in owners or []],
	})
	doc.insert(ignore_permissions=True)
	return {"site": site, "adopted": True}


def site_stats(owners=None):
	"""Run on a business's own site. Counts, and for the owners the platform names (it already
	holds their emails) whether each has chosen a password: the site drops the reset key when
	the link is used. Nobody else's name leaves the site."""
	people = frappe.get_all(
		"User",
		filters={"enabled": 1, "user_type": "System User", "name": ["not in", ("Administrator", "Guest")]},
		fields=["name", "last_login"],
	)
	seen = [p.last_login for p in people if p.last_login]
	asked = [(e or "").strip().lower() for e in owners or []]
	keys = dict(frappe.get_all("User", filters={"name": ["in", asked]}, fields=["name", "reset_password_key"], as_list=True)) if asked else {}
	return {
		"users": len(people),
		"last_seen": str(max(seen)) if seen else None,
		"link_used": [e for e in asked if e in keys and not keys[e]],
	}


def add_platform_admin(email, first_name=None):
	"""Give a person the platform console on this site. Their password is set separately."""
	_platform_only()
	ensure_admin_role()
	email = email.strip().lower()
	if not frappe.db.exists("User", email):
		user = frappe.get_doc({
			"doctype": "User", "email": email, "first_name": first_name or email.split("@")[0].title(),
			"enabled": 1, "send_welcome_email": 0, "user_type": "System User",
		})
		user.flags.no_welcome_mail = True
		user.insert(ignore_permissions=True)
	user = frappe.get_doc("User", email)
	user.add_roles(PLATFORM_ROLE)
	return {"email": email, "roles": [r.role for r in user.roles]}


def ensure_admin_role():
	"""The role that runs the console exists only where there is a console."""
	_platform_only()
	if not frappe.db.exists("Role", PLATFORM_ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": PLATFORM_ROLE, "desk_access": 1}).insert(ignore_permissions=True)
