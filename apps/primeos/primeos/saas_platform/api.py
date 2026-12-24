"""The Platform console: the businesses that run on this installation, each on its own site.

Only a platform site answers (site_config `primeos_platform`), and only to a Platform Admin. A
business's own site never does: it holds no list of the other businesses and cannot reach them.

Nothing here touches another site. A request is written down as a `Tenant`; the server's
provisioner (infra/server/tenant_provision.py, run by root on a timer) reads what is asked for
through `jobs.py`, does the work, and reports back. So the web process never holds the database
root password and never runs a command.

No role may read or change a `Tenant` through the general document calls or the Desk: every
change goes through the functions here, which check for a platform admin first and then write
with the permission check off. That keeps the rules below (what may be withdrawn, which site may
be suspended, where a setting up has got to) from being stepped round.

What a platform admin can do, said plainly: add an owner to any business listed here, and ask for
a set-password link for any of its owners. An owner holds every role in their business, so this
role reaches every business's data. That is what running the platform means; it is why the role
exists only on the platform's site, why the console asks before each of these, and why each one
is written down (`Tenant Event`, read with `history`): who, when, which business, which email.
Never the link.
"""

import hashlib
import json
import math
import re

import frappe
from frappe.utils import add_days, cint, date_diff, formatdate, get_datetime, getdate, now_datetime, today

from primeos import countries, plans
from primeos.tenant_setup import LINK_DAYS, PLATFORM_ROLE, is_platform_site  # noqa: F401

ADMIN_ROLE = PLATFORM_ROLE
# names the platform or the mail system uses, never a business's address
RESERVED = {
	"www", "mail", "smtp", "imap", "pop", "ftp", "ns1", "ns2", "api", "app", "admin", "platform",
	"primeos", "status", "support", "help", "billing", "static", "cdn", "autodiscover", "webmail",
}
OPEN = ("Requested", "Setting up", "Waiting for address")
# the console points out a subscription with this many days left, or fewer
ENDS_SOON_DAYS = 14


def this_site():
	return frappe.local.site


def domain():
	return (frappe.conf.get("primeos_tenant_domain") or "").strip().lower()


def _is_admin(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or ADMIN_ROLE in frappe.get_roles(user)


def _require_admin():
	if not is_platform_site():
		frappe.throw("This site is one business's own. It has no platform console.", frappe.PermissionError)
	if not _is_admin():
		frappe.throw("Only a platform admin may see or change the businesses.", frappe.PermissionError)


def tenant_has_permission(doc, ptype=None, user=None, debug=False):
	"""hooks.py `has_permission`: whatever roles someone has been given, a Tenant is out of reach
	on a business's own site, and on the platform's site for anyone but a platform admin."""
	return is_platform_site() and _is_admin(user)


def tenant_query_conditions(user=None):
	"""hooks.py `permission_query_conditions`: the same, for lists."""
	return "" if is_platform_site() and _is_admin(user) else "1=0"


@frappe.whitelist()
def context():
	"""What the app needs to know to draw its menu: is this the platform's site, and may this
	person run it. Says nothing else, so it is safe for any signed-in person to ask."""
	platform = is_platform_site()
	return {"platform": platform, "admin": platform and _is_admin(), "domain": domain() if platform else "",
		"plan": plans.closed()}


def _has_password(o):
	"""Has this owner already got into their business? Added, and no link waiting to be used:
	they chose a password with the link they were given, or were set up before the console."""
	return o.state == "Added" and not o.password_link


def _note(doc, action, email=None):
	"""Write one line of history. Who is taken from the session, never from the caller. What the
	server does by itself (jobs.end_subscriptions) is written as Administrator."""
	frappe.get_doc({
		"doctype": "Tenant Event", "tenant": doc.site, "business_name": doc.business_name,
		"action": action, "email": (email or "")[:140], "by": frappe.session.user,
	}).insert(ignore_permissions=True)


def _owner_row(o):
	# A link works for LINK_DAYS from when it was made, by the server's clock. One that has run
	# out is not handed to the browser: the console offers a new one instead.
	left = None
	if o.password_link and o.link_made_on:
		left = (add_days(get_datetime(o.link_made_on), LINK_DAYS) - now_datetime()).total_seconds()
	expired = left is not None and left <= 0
	live = bool(o.password_link) and not expired
	return {
		"email": o.email, "first_name": o.first_name, "state": o.state, "wants_link": bool(o.wants_link),
		"password_link": o.password_link if live else None, "link_made_on": o.link_made_on,
		"link_expired": expired, "has_password": _has_password(o),
		# days left, rounded up: 1 means it runs out within a day
		"link_days_left": math.ceil(left / 86400) if live and left is not None else None,
	}


def days_left(doc):
	"""Whole days the subscription still runs, today included as 0 on its last day. Below zero once
	it has ended. None where no end is written down."""
	return date_diff(doc.sub_until, today()) if doc.sub_until else None


def has_ended(doc):
	"""`sub_until` is the last day that is paid for: it ends when that day is over."""
	return bool(doc.sub_until) and days_left(doc) < 0


def _stamp(doc):
	"""What the subscription says now, in short: two forms that read the same agree on it."""
	parts = [doc.plan or "", doc.sub_from or "", doc.sub_until or "", cint(doc.sub_auto_suspend), doc.sub_note or ""]
	return hashlib.sha256(json.dumps([str(p) for p in parts]).encode()).hexdigest()[:16]


def _subscription(doc):
	if not (doc.plan or doc.sub_from or doc.sub_until or doc.sub_note):
		return None
	return {
		"plan": doc.plan, "starts": doc.sub_from, "until": doc.sub_until, "note": doc.sub_note,
		"auto_suspend": bool(doc.sub_auto_suspend), "days_left": days_left(doc), "ended": has_ended(doc),
	}


def _row(doc):
	return {
		"subscription": _subscription(doc), "subscription_stamp": _stamp(doc), "suspended_by_end": bool(doc.sub_ended),
		"suspended_by_list": bool(doc.list_off),
		"name": doc.name, "business_name": doc.business_name, "site": doc.site,
		"company_name": doc.company_name, "abbr": doc.abbr, "country": doc.country, "currency": doc.currency, "status": doc.status, "wanted": doc.wanted,
		"note": doc.note, "users": doc.users, "last_seen": doc.last_seen, "set_up_on": doc.set_up_on,
		"site_made": bool(doc.site_made), "creation": doc.creation,
		"owners": [_owner_row(o) for o in doc.owners],
	}


@frappe.whitelist()
def tenants():
	_require_admin()
	rows = [_row(frappe.get_doc("Tenant", name)) for name in frappe.get_all("Tenant", pluck="name", order_by="creation")]
	count = lambda *s: sum(1 for r in rows if r["status"] in s)  # noqa: E731
	return {
		"domain": domain(),
		"server_ip": frappe.conf.get("primeos_server_ip") or "",
		"this_site": this_site(),
		"plans": plans.offered(),
		"today": today(),  # the day the subscriptions are counted by
		"tenants": rows,
		"summary": {
			"total": len(rows), "live": count("Live"), "open": count(*OPEN),
			"suspended": count("Suspended"), "failed": count("Failed"),
			"people": sum(r["users"] or 0 for r in rows),
			"ending": sum(1 for r in rows if _ends_soon(r["subscription"])),
			"ended": sum(1 for r in rows if r["subscription"] and r["subscription"]["ended"]),
		},
	}


def _ends_soon(sub):
	return bool(sub) and sub["days_left"] is not None and 0 <= sub["days_left"] <= ENDS_SOON_DAYS


def _owners(owners):
	if isinstance(owners, str):
		owners = json.loads(owners or "[]")
	out = []
	for o in owners or []:
		email = (o.get("email") or "").strip().lower()
		if email:
			out.append({"email": email, "first_name": (o.get("first_name") or "").strip()})
	return out


def suggest_abbr(business_name):
	words = re.findall(r"[A-Za-z0-9]+", business_name or "")
	abbr = "".join(w[0] for w in words).upper() if len(words) > 1 else (words[0][:3].upper() if words else "")
	abbr = re.sub(r"^[0-9]+", "", abbr)[:6]
	return abbr if len(abbr) >= 2 else (abbr + "CO")[:3]


@frappe.whitelist(methods=["POST"])
def request_tenant(business_name, address, company_name=None, abbr=None, owners=None, country=None, currency=None, plan=None):
	"""Ask for a new business. `address` is the first part of its address (acme for
	acme.<domain>). The server sets the site up within a few minutes; see `tenants` for how far
	it has got."""
	_require_admin()
	if not domain():
		frappe.throw("The platform's domain is not set (site_config primeos_tenant_domain).")
	label = (address or "").strip().lower()
	if label.endswith("." + domain()):
		label = label[: -len(domain()) - 1]
	if "." in label:
		frappe.throw(f"Give only the first part of the address: it will be <name>.{domain()}.")
	if label in RESERVED:
		frappe.throw(f"{label} is kept for the platform itself. Choose another address.")
	site = f"{label}.{domain()}"
	if site == this_site():
		frappe.throw("That is the platform's own address.")
	if frappe.db.exists("Tenant", site):
		frappe.throw(f"{site} is already taken.")
	owners = _owners(owners)
	if not owners:
		frappe.throw("Give at least one owner: someone has to be able to sign in.")
	business_name = (business_name or "").strip()
	if not business_name:
		frappe.throw("Give the business's name.")
	plan = (plan or "").strip()
	if plan and plan not in plans.names():
		frappe.throw(f"Choose one of the plans: {', '.join(plans.names())}.")
	where = countries.check(country, currency)
	doc = frappe.get_doc({
		"doctype": "Tenant", "business_name": business_name, "site": site,
		"company_name": (company_name or business_name).strip(),
		"abbr": (abbr or suggest_abbr(company_name or business_name)).strip().upper(),
		"country": where["country"], "currency": where["currency"], "plan": plan,
		"status": "Requested", "wanted": "Live", "note": "Waiting for the server to pick it up.",
		"owners": [{**o, "state": "Waiting"} for o in owners],
	})
	doc.insert(ignore_permissions=True)
	_note(doc, "Asked for this business", ", ".join(o["email"] for o in owners))
	return _row(doc)


@frappe.whitelist()
def places():
	"""The countries a business can be set up in, each with its currency."""
	_require_admin()
	return countries.places()


@frappe.whitelist()
def history(tenant=None, limit=40):
	"""What platform admins have done, newest first: for one business, or for all of them."""
	_require_admin()
	filters = {"tenant": tenant} if tenant else {}
	rows = frappe.get_all(
		"Tenant Event", filters=filters, fields=["tenant", "business_name", "action", "email", "by", "creation"],
		order_by="creation desc", limit=min(max(cint(limit), 1), 200),
	)
	return [{**r, "at": r.pop("creation")} for r in rows]


def _tenant(name):
	_require_admin()
	return frappe.get_doc("Tenant", name)


def _not_the_platform(doc):
	if doc.site == this_site():
		frappe.throw("This is the platform's own site. It has platform admins, not owners, and is not suspended from here.")


def _follows_a_list():
	from primeos.saas_platform import client_list

	return client_list.connected()


def _save(doc):
	doc.save(ignore_permissions=True)
	return _row(doc)


@frappe.whitelist(methods=["POST"])
def add_owner(tenant, email, first_name=None):
	doc = _tenant(tenant)
	_not_the_platform(doc)
	email = (email or "").strip().lower()
	if any(o.email == email for o in doc.owners):
		frappe.throw(f"{email} is already an owner of {doc.business_name}.")
	doc.append("owners", {"email": email, "first_name": (first_name or "").strip(), "state": "Waiting"})
	out = _save(doc)
	_note(doc, "Added an owner", email)
	return out


@frappe.whitelist(methods=["POST"])
def new_link(tenant, email, confirm_signed_in=0):
	"""Ask for a fresh set-password link for an owner (the old one stops working).

	Whoever holds the link chooses that owner's password. For an owner who already has one, that
	is taking their account over, so it is refused unless the caller says again, in so many
	words, that this is meant (`confirm_signed_in`)."""
	doc = _tenant(tenant)
	_not_the_platform(doc)
	if doc.status not in ("Live", "Waiting for address"):
		frappe.throw(f"A link can be made once {doc.business_name} is set up and not suspended.")
	row = next((o for o in doc.owners if o.email == (email or "").strip().lower()), None)
	if not row:
		frappe.throw("That person is not an owner of this business.")
	had_password = _has_password(row)
	if had_password and not cint(confirm_signed_in):
		frappe.throw(
			f"{row.email} already has a password for {doc.business_name}. A new link lets whoever holds it "
			"choose a new one. Confirm that this is what you mean."
		)
	row.wants_link = 1
	row.password_link = None
	out = _save(doc)
	_note(doc, "New password link (the owner already had a password)" if had_password else "New password link", row.email)
	return out


@frappe.whitelist(methods=["POST"])
def set_wanted(tenant, wanted):
	"""Suspend a business (nobody can sign in; its data is kept) or bring it back."""
	doc = _tenant(tenant)
	if wanted not in ("Live", "Suspended"):
		frappe.throw("A business is either Live or Suspended.")
	_not_the_platform(doc)
	if doc.status not in ("Live", "Suspended"):
		frappe.throw(f"{doc.business_name} is not set up yet.")
	if wanted == "Live" and doc.sub_auto_suspend and has_ended(doc):
		frappe.throw(
			f"The subscription of {doc.business_name} ended on {formatdate(doc.sub_until)}, and it is set to be "
			"suspended when that happens. Write down a later date, or turn that setting off, then bring it back."
		)
	if wanted == "Live" and doc.list_off and _follows_a_list():
		frappe.throw(
			f"{doc.business_name} is switched off in the list of clients in Baza ERP. Switch it on there, and it "
			"comes back by itself within a few minutes."
		)
	changed = doc.wanted != wanted
	doc.wanted = wanted
	doc.list_off = 0
	doc.sub_ended = 0  # from here on it is a person's decision, not the date's
	out = _save(doc)
	if changed:
		_note(doc, "Suspended" if wanted == "Suspended" else "Brought back")
	return out


@frappe.whitelist(methods=["POST"])
def set_subscription(tenant, plan=None, starts=None, until=None, auto_suspend=0, note=None, was=None):
	"""Write down what a business has subscribed to. `until` is the last day that is paid for;
	empty means no end. Nothing is charged from here and no price is kept.

	Only where `auto_suspend` is on does the date do anything by itself: the day after, the server
	suspends the business (jobs.end_subscriptions). A business suspended that way comes back when
	a date that has not passed is written down; one that a person suspended does not.

	`was` is the subscription's `stamp` as the form was opened with. A form left open on another
	screen would otherwise put an old last day back over a renewal, and close a paying business."""
	doc = _tenant(tenant)
	_not_the_platform(doc)
	if was is not None and was != _stamp(doc):
		frappe.throw("This subscription has been changed since you opened it. Close this, look at it again, then make your change.")
	plan, note = (plan or "").strip(), (note or "").strip()
	auto = cint(auto_suspend)
	try:
		starts = getdate(starts) if starts else None
		until = getdate(until) if until else None
	except Exception:
		frappe.throw("Give the dates as year-month-day.")
	# a name written down before plans opened and closed things may stay as it is
	if plan and plan not in plans.names() and plan != (doc.plan or ""):
		frappe.throw(f"Choose one of the plans: {', '.join(plans.names())}.")
	if len(note) > 500:
		frappe.throw("The note can be 500 letters at most.")
	if starts and until and until < starts:
		frappe.throw("The last day cannot be before the first.")
	if auto and not until:
		frappe.throw("Give the last day: without one there is nothing to suspend it on.")
	if auto and until < getdate(today()) and not doc.sub_ended:
		frappe.throw("That day has passed. To stop the business now, use Suspend.")
	doc.plan, doc.sub_from, doc.sub_until = plan, starts, until
	doc.sub_auto_suspend, doc.sub_note = auto, note
	# only a later last day brings it back: clearing the date is not a renewal
	back = bool(doc.sub_ended) and bool(until) and not has_ended(doc)
	if back:
		doc.wanted = "Live"
		doc.sub_ended = 0
	out = _save(doc)
	what = f"Subscription: {plan or 'no plan named'}, " + (f"until {until}" if until else "no end")
	_note(doc, what + (", suspended when it ends" if auto else ""))
	if back:
		_note(doc, "Brought back: the subscription was renewed")
	return out


@frappe.whitelist(methods=["POST"])
def retry(tenant):
	doc = _tenant(tenant)
	if doc.status != "Failed":
		frappe.throw("Only a setting up that failed can be tried again.")
	doc.status = "Requested"
	doc.note = "Waiting for the server to try again."
	out = _save(doc)
	_note(doc, "Tried the setting up again")
	return out


def can_withdraw(doc):
	"""A request can be taken back until its business has gone live: while it waits for the
	server, after a failure, or while it waits for an address that will never come (a typing
	slip in an address cannot be put right, only asked for again)."""
	return doc.status in ("Requested", "Failed", "Waiting for address") and not doc.set_up_on


@frappe.whitelist(methods=["POST"])
def withdraw(tenant):
	"""Take a request off the list. Nothing on the server is deleted from here, ever. Where the
	server had already made the site (`site_left`), that site, empty and never used, stays there
	and its address cannot be asked for again until someone removes the site on the server by
	hand. A business that has been live is not withdrawn at all."""
	doc = _tenant(tenant)
	if not can_withdraw(doc):
		frappe.throw("This business is set up, or is being set up right now. It cannot be withdrawn from here.")
	left = bool(doc.site_made)
	_note(doc, "Withdrawn (its site is left on the server)" if left else "Withdrawn")
	# gone for good: no copy is kept in Deleted Document, where the owners' links would sit
	frappe.delete_doc("Tenant", doc.name, ignore_permissions=True, force=True, delete_permanently=True)
	return {"withdrawn": tenant, "site_left": left}
