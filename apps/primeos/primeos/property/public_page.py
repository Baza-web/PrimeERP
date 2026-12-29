# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""A project's public page (DECISIONS D66): its film, its pictures, its homes and views, and a form to book
a viewing. Anybody with the address may open it, without signing in, once a person has opened the page.

It never says a price, nor which homes are sold or left. What a visitor writes becomes a lead, and where a
day was chosen also a Requested visit. The address may carry the code of an advert, a post or an agent
(Marketing Link): a new lead is counted to the first one that brought them, and stays with it."""

import re
from urllib.parse import quote

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, cint, cstr, flt, getdate, now_datetime, nowdate

from primeos.demo import names as demo_names
from primeos.demo import registry as demo_registry
from primeos.prime_os.access import allowed_companies
from primeos.property import buyer_link, hidden, studio
from primeos.prime_os.branding import business_name

PAGE = "/prime-os/see/"
PLAIN = "The page itself"  # the row of those who came without an advert
BEDROOMS = (1, 2, 3, 4, 5)
PENTHOUSE = "Penthouse"
MAX_WAITING = 200  # visits asked for on one project's page and not answered yet
MAX_WORDS = 2000
# requests taken: from one place in an hour (a whole hall can be behind one address), from one phone in a
# day, and for one project in a day
FROM_ONE_PLACE, FROM_ONE_PHONE, FOR_ONE_PROJECT = 100, 8, 400


def _open_page(key):
	"""The project whose open page has this address, or None. The same None for a page that is closed,
	a project that is hidden and an address nobody has."""
	if not isinstance(key, str) or not key:
		return None
	profile = frappe.db.get_value(
		"Project Profile", {"public_key": key, "public_on": 1},
		["name", "project", "company", "tagline", "phone", "whatsapp", "enquiries_to", "public_search"], as_dict=True,
	)
	if not profile or profile.project in hidden.names():
		return None
	project = frappe.db.get_value("Project", profile.project, ["project_name", "status"], as_dict=True)
	if not project or project.status == "Cancelled":
		return None
	profile.project_name = project.project_name
	return profile


def plain_link(project, make=False):
	"""The row that counts those who came without an advert; made when the page is first opened."""
	name = frappe.db.get_value("Marketing Link", {"project": project, "kind": "Page"})
	if name or not make:
		return name
	return frappe.get_doc({
		"doctype": "Marketing Link", "title": PLAIN, "kind": "Page", "channel": "Website", "project": project,
	}).insert(ignore_permissions=True).name


def _link_of(page, code):
	"""The advert, post or agent whose code came with the address; the page's own row for any other."""
	found = frappe.db.get_value(
		"Marketing Link", {"code": code, "project": page.project}, ["name", "title", "sales_agent"], as_dict=True,
	) if isinstance(code, str) and code else None
	if found:
		return found
	name = plain_link(page.project)
	return frappe.db.get_value("Marketing Link", name, ["name", "title", "sales_agent"], as_dict=True) if name else None


def _public(key, rows, kind=None):
	"""Media rows with private files served through `picture`, which asks again whether the page is open.
	A plan that is a PDF says so: its address does not, once it goes through `picture`."""
	plans = [m["row"] for m in rows if m["view_type"] == "Plan"]
	files = dict(frappe.get_all("Plan Document", filters={"name": ["in", plans]}, fields=["name", "attachment"], as_list=True, limit_page_length=0)) if plans else {}
	for m in rows:
		if cstr(files.get(m["row"])).split("?")[0].lower().endswith(".pdf"):
			m["pdf"] = True
		for field, night in (("url", ""), ("night_url", "&night=1")):
			if (m.get(field) or "").startswith("/api/method/"):
				m[field] = (
					f"/api/method/primeos.property.public_page.picture?key={quote(key)}&row={quote(m['row'])}"
					+ (f"&kind={quote(kind)}" if kind else "") + night
				)
		# which homes are on a floor is for the sales team's screen
		m.pop("floor_areas", None)
	return rows


def _shown(project):
	return [m for m in studio._media_rows("Project", [project])[project] if m["view_type"] in ("Photo", "Video", "Panorama", "Site Map")]


def _kinds(project):
	return frappe.get_all(
		"Unit Type", filters={"project": project},
		fields=["name", "type_name", "kind", "bedrooms", "bathrooms", "size_sqft", "storeys", "features", "residence_class"],
		order_by="bedrooms asc, size_sqft asc", limit_page_length=0,
	)


def _group_of(kind):
	return PENTHOUSE if cstr(kind.residence_class).strip() == PENTHOUSE else cint(kind.bedrooms)


def _homes(key, project):
	"""The kinds of home, put together the way a buyer asks for them: by bedrooms, the penthouses last."""
	kinds = _kinds(project)
	media = studio._media_rows("Unit Type", [k.name for k in kinds]) if kinds else {}
	groups = {}
	for k in kinds:
		cover = next((m for view in ("Cutaway", "Photo") for m in media.get(k.name, []) if m["view_type"] == view), None)
		if cover:
			_public(key, [cover], k.name)
		groups.setdefault(_group_of(k), []).append({
			"name": k.name, "type_name": k.type_name, "bedrooms": cint(k.bedrooms) or None, "bathrooms": cint(k.bathrooms) or None,
			"size_sqft": flt(k.size_sqft) or None, "storeys": studio.storeys_of(k),
			"picture": cover["url"] if cover else None, "night": cover.get("night_url") if cover else None, "ai": bool(cover and cover["ai_generated"]),
		})
	order = sorted((g for g in groups if g != PENTHOUSE), key=lambda g: g or 99) + ([PENTHOUSE] if PENTHOUSE in groups else [])
	return [{
		"key": cstr(g), "bedrooms": None if g == PENTHOUSE else g or None, "penthouse": g == PENTHOUSE, "types": groups[g],
		"size_from": min((t["size_sqft"] for t in groups[g] if t["size_sqft"]), default=None),
		"size_to": max((t["size_sqft"] for t in groups[g] if t["size_sqft"]), default=None),
	} for g in order]


def _is_sample(project):
	units = frappe.db.sql("select count(*), sum(is_sample_data) from `tabProperty Unit` where project = %s", project)[0]
	return project in demo_names("Project") or bool(units[0] and cint(units[1]) == units[0])


# ---- the visitor's side ----------------------------------------------------------------------------

@frappe.whitelist(allow_guest=True)
def page(key=None):
	"""Everything the page says. Never a price, a status or the name of a home."""
	found = _open_page(key)
	if not found:
		return {"open": False}
	plate = studio.read_plate(found.project)
	look = (plate or {}).get("look") or {}
	return {
		"open": True, "business": business_name() or found.company, "sample": _is_sample(found.project),
		"project": {"name": found.project_name, "media": _public(key, _shown(found.project)), "profile": studio.read_profile(found.project)},
		"homes": _homes(key, found.project),
		# the same picture can stand for two sides of the building
		"views": list({s["src"]: {k: s.get(k) for k in ("src", "title", "ai")} for s in reversed(look.get("sights") or [])}.values())[::-1],
		"contact": {"phone": found.phone or "", "whatsapp": cstr(found.whatsapp).lstrip("+")},
		# by the business's own calendar, not the visitor's
		"visit_days": {"first": add_days(nowdate(), 1), "last": add_days(nowdate(), buyer_link.VISIT_DAYS)},
	}


@frappe.whitelist(allow_guest=True)
def home_type(key=None, name=None):
	"""One kind of home from the inside: its rooms, its plan and its film."""
	found = _open_page(key)
	kind = next((k for k in _kinds(found.project) if k.name == name), None) if found else None
	if not kind:
		return {"open": False}
	media = [m for m in studio._media_rows("Unit Type", [kind.name])[kind.name] if m["view_type"] in buyer_link.TYPE_VIEWS]
	rows = {m["row"] for m in media}
	for m in media:
		if m["view_type"] == "Cutaway":
			m["hotspots"] = [p for p in m.get("hotspots") or [] if isinstance(p, dict) and p.get("target") in rows]
	return {
		"open": True, "name": kind.name, "type_name": kind.type_name, "bedrooms": cint(kind.bedrooms) or None, "bathrooms": cint(kind.bathrooms) or None,
		"size_sqft": flt(kind.size_sqft) or None, "storeys": studio.storeys_of(kind), "features": studio.features_of(kind),
		"penthouse": _group_of(kind) == PENTHOUSE, "media": _public(key, media, kind.name),
	}


@frappe.whitelist(allow_guest=True, methods=["GET"])
def picture(key=None, row=None, kind=None, night=None):
	"""One private picture or film, only if it is one this page shows."""
	found = _open_page(key)
	if found and kind:
		if any(k.name == kind for k in _kinds(found.project)):
			media = studio._media_rows("Unit Type", [kind])[kind]
			if any(m["row"] == row and m["view_type"] in buyer_link.TYPE_VIEWS for m in media):
				return studio.send_media("Unit Type", kind, row, night)
	elif found and any(m["row"] == row for m in _shown(found.project)):
		return studio.send_media("Project", found.project, row, night)
	frappe.throw(_("This file is not available."), frappe.PermissionError)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=120, seconds=60 * 60)
def opened(key=None, code=None):
	"""The page says it was opened; it says so once a day for each visitor. A colleague is not counted."""
	found = _open_page(key)
	link = _link_of(found, code) if found and frappe.session.user == "Guest" else None
	if link:
		frappe.db.sql("update `tabMarketing Link` set opens = ifnull(opens, 0) + 1, last_opened = %s where name = %s", (now_datetime(), link.name))
	return {"ok": True}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def enquire(key=None, name=None, phone=None, email=None, wants=None, kind=None, day=None, time=None, note=None, code=None, website=None):
	"""A visitor asks for a viewing, or to be called. `code` is the first advert they came through;
	`website` is a box people do not see and machines fill in."""
	found = _open_page(key)
	if not found:
		return {"open": False}
	name = " ".join(cstr(name)[:100].split())
	if not name:
		frappe.throw(_("Give your name."))
	number = buyer_link.read_number(cstr(phone)[:30], found.company)
	if not number:
		frappe.throw(_("Give a phone number we can call, like 077 123 4567."))
	email = cstr(email).strip()[:140]
	if email and not frappe.utils.validate_email_address(email):
		frappe.throw(_("That email address is not complete."))
	on = _day(day, time)
	if cstr(website).strip():
		return {"open": True, "visit": {"scheduled_on": f"{on} {time}:00", "status": "Requested"} if on else None}

	_not_too_many(found, number)
	wanted = next((k for k in _kinds(found.project) if k.name == kind), None) if isinstance(kind, str) else None
	link = _link_of(found, code)
	words = _words(wants, wanted, note)
	sample = _is_sample(found.project)
	owner = _owner(found, link)
	unit = frappe._dict(company=found.company, project=found.project, unit_type=wanted.name if wanted else None)
	# by the phone alone: an email address anybody can type must not open somebody else's record
	lead = buyer_link.known_lead(number, None, found.company)
	new = not lead
	if new:
		lead = buyer_link.new_lead(name, number, email, unit, owner, sample, prime_marketing_link=link.name if link else None)
	visit = _visit(lead, found, on, time, words, sample, link) if on else None
	_note(lead, found, ", ".join(filter(None, [name, f"+{number}", email])), words, on, time, visit)
	if new and found.project in demo_names("Project"):
		demo_registry.add("Lead", lead)
	_tell(found, lead, name, link, owner, new, bool(visit))
	return {"open": True, "full": bool(on and not visit), "visit": {"scheduled_on": visit.scheduled_on, "status": visit.status} if visit else None}


def _count(what, seconds):
	"""How often this happened in the time given, with this once."""
	key = frappe.cache.make_key(f"see:{what}")
	frappe.cache.set(key, 0, ex=seconds, nx=True)  # nosemgrep: frappe-cache-breaks-multitenancy
	return frappe.cache.incrby(key, 1)


def _not_too_many(found, number):
	place, day = getattr(frappe.local, "request_ip", None), 24 * 60 * 60
	if (
		(place and _count(f"place:{place}", 60 * 60) > FROM_ONE_PLACE)
		or _count(f"phone:{found.project}:{number}", day) > FROM_ONE_PHONE
		or _count(f"project:{found.project}", day) > FOR_ONE_PROJECT
	):
		frappe.throw(_("We cannot take more requests here just now. Please call us and we will help you."), frappe.RateLimitExceededError)


def _day(day, time):
	"""The day they chose, None where they want to be called; anything else is refused."""
	if not day and not time:
		return None
	try:
		on = getdate(day) if isinstance(day, str) and day else None
	except Exception:
		on = None
	if not on or not getdate(add_days(nowdate(), 1)) <= on <= getdate(add_days(nowdate(), buyer_link.VISIT_DAYS)) or time not in buyer_link.VISIT_TIMES:
		frappe.throw(_("Choose a day from tomorrow on, and a time."))
	return on


def _words(wants, wanted, note):
	"""What they look for and what they wrote, as the sales team reads it."""
	if wants == PENTHOUSE:
		looks_for = _("A penthouse")
	elif cint(wants) in BEDROOMS:
		looks_for = _("{0} bedrooms").format(cint(wants)) if cint(wants) > 1 else _("1 bedroom")
	else:
		looks_for = ""
	if wanted:
		looks_for = ", ".join(filter(None, [looks_for, wanted.type_name]))
	return "\n".join(filter(None, [looks_for, cstr(note).strip()[:500]]))


def _note(lead, found, who, words, on, time, visit):
	"""Kept with the lead, the latest first: also what somebody we knew already asked this time, and under
	which name. The visitor's own words go in without the signs a page is written with."""
	head = _("{0}, on the project's page").format(getdate(nowdate()).strftime("%d %b %Y"))
	if on:
		asks = _("Asks to see it on {0} at {1}.").format(on.strftime("%d %b %Y"), time)
		if not visit:
			asks += " " + _("Too many visits wait already, so none was made: call them to agree a day.")
	else:
		asks = _("Asks to be called.")
		stands = frappe.db.get_value("Site Visit", {**_waiting(found), "lead": lead}, "scheduled_on")
		if stands:
			asks += " " + _("Their request to come on {0} still waits.").format(stands.strftime("%d %b %Y, %H:%M"))
	said = "\n".join(filter(None, [f"{head}: {asks}", who, words])).replace("<", "‹").replace(">", "›")
	before = cstr(frappe.db.get_value("Lead", lead, "prime_enquiry"))
	frappe.db.set_value("Lead", lead, "prime_enquiry", "\n\n".join(filter(None, [said, before]))[:MAX_WORDS])


def _waiting(found):
	"""The visits asked for on this page, for a day that is still to come."""
	return {
		"project": found.project, "status": "Requested", "buyer_link": ["is", "not set"], "property_unit": ["is", "not set"],
		"scheduled_on": [">=", nowdate()],
	}


def _visit(lead, found, on, time, words, sample, link):
	"""Asking again moves the visit that still waits; it does not make another. None when too many wait:
	the visitor is then somebody to call."""
	before = frappe.db.get_value("Site Visit", {**_waiting(found), "lead": lead})
	if not before and frappe.db.count("Site Visit", _waiting(found)) >= MAX_WAITING:
		return None
	visit = frappe.get_doc("Site Visit", before) if before else frappe.new_doc("Site Visit", lead=lead, project=found.project)
	visit.update({"scheduled_on": f"{on} {time}:00", "status": "Requested", "request_note": words, "is_sample_data": 1 if sample else 0})
	if not before and link and link.sales_agent:
		visit.conducted_by = link.sales_agent
	visit.save(ignore_permissions=True)
	if not before and found.project in demo_names("Project"):
		demo_registry.add("Site Visit", visit.name)
	return visit


def _owner(found, link):
	"""Who looks after a new lead: the agent who brought them, else whoever the page names."""
	agent = frappe.db.get_value("Sales Agent", link.sales_agent, "user") if link and link.sales_agent else None
	return _at_work(agent, found.enquiries_to)


def _at_work(*users):
	"""The first of these who still signs in here."""
	return next((u for u in users if u and u not in ("Administrator", "Guest") and frappe.db.get_value("User", u, "enabled")), None)


def _tell(found, lead, name, link, owner, new, visit):
	"""A word in the bell at once: to whoever looks after them, else to every sales manager of the company."""
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
	from frappe.utils.user import get_users_with_role

	owner = owner if new else _at_work(frappe.db.get_value("Lead", lead, "lead_owner"), owner)
	people = [owner] if owner else [
		u for u in get_users_with_role("Sales Manager")
		if u not in ("Administrator", "Guest") and (allowed_companies(u) is None or found.company in allowed_companies(u))
	]
	if people:
		what = _("{0} asks to see {1}.") if visit else _("{0} asks to be called about {1}.")
		subject = what.format(frappe.utils.escape_html(name), frappe.utils.escape_html(found.project_name))
		if link and link.title != PLAIN:
			subject += " " + _("From: {0}.").format(frappe.utils.escape_html(link.title))
		enqueue_create_notification(people, {"type": "Alert", "document_type": "Lead", "document_name": lead, "subject": subject})


def preview(path):
	"""What a chat or a search engine shows of the page; None where the address is not of an open one."""
	if not path.startswith(PAGE):
		return None
	found = _open_page(path[len(PAGE):].strip("/"))
	if not found:
		return {"share_title": "PRIME OS", "share_text": "", "share_image": "", "robots": "noindex"}
	cover = next((m["url"] for m in _shown(found.project) if m["view_type"] == "Photo"), "")
	return {
		"share_title": f"{found.project_name}: {found.tagline}" if found.tagline else found.project_name,
		"share_text": _("See the film, the homes and the views, and book a private viewing."),
		"share_image": frappe.utils.get_url(cover) if cover.startswith("/files/") else "",
		"robots": "index, follow" if found.public_search and not _is_sample(found.project) else "noindex",
	}


# ---- the sales team's side -------------------------------------------------------------------------

def _slug(project_name, project):
	"""An address people can read, "prime-marina"; with the project's number where another page has it."""
	base = re.sub(r"[^a-z0-9]+", "-", cstr(project_name).lower()).strip("-")[:60] or "project"
	taken = frappe.db.get_value("Project Profile", {"public_key": base, "project": ["!=", project]})
	return f"{base}-{re.sub(r'[^a-z0-9]+', '', project.lower())}" if taken else base


def _settings(project, profile):
	profile = profile or frappe._dict()
	key = profile.public_key
	return {
		"project": project, "on": bool(profile.public_on), "path": PAGE + key if key else None,
		"address": frappe.utils.get_url(PAGE + key) if key else None,
		"search": bool(profile.public_search), "phone": profile.phone or "", "whatsapp": cstr(profile.whatsapp).lstrip("+"),
		"enquiries_to": profile.enquiries_to or None,
		"enquiries_name": frappe.db.get_value("User", profile.enquiries_to, "full_name") if profile.enquiries_to else "",
		"hidden": project in hidden.names(), "sample": _is_sample(project),
		"may_change": bool(frappe.has_permission("Project Profile", "write")),
	}


@frappe.whitelist()
def settings(project):
	proj = studio._studio_project(project)
	return _settings(proj.name, frappe.db.get_value("Project Profile", {"project": proj.name}, "*", as_dict=True))


@frappe.whitelist(methods=["POST"])
def save_settings(project, on=None, search=None, phone=None, whatsapp=None, enquiries_to=None):
	"""Open or close the page, and say where its visitors turn. For whoever may edit the project's profile."""
	proj = studio._studio_project(project)
	name = frappe.db.get_value("Project Profile", {"project": proj.name})
	doc = frappe.get_doc("Project Profile", name) if name else frappe.new_doc("Project Profile", project=proj.name)
	doc.check_permission("write" if name else "create")
	if on is not None:
		doc.public_on = 1 if cint(on) else 0
		if doc.public_on and proj.name in hidden.names():
			frappe.throw(_("{0} is hidden. Show the project again first.").format(proj.project_name))
	if search is not None:
		doc.public_search = 1 if cint(search) else 0
	if phone is not None:
		doc.phone = cstr(phone).strip()[:60]
	if whatsapp is not None:
		number = buyer_link.whatsapp_number(whatsapp, proj.company)
		doc.whatsapp = f"+{number}" if number else ""
	if enquiries_to is not None:
		doc.enquiries_to = _colleague(enquiries_to, proj.company)
	if doc.public_on and not doc.public_key:
		doc.public_key = _slug(proj.project_name, proj.name)
	doc.save()
	if doc.public_on:
		plain_link(proj.name, make=True)
	return _settings(proj.name, doc)


def _colleague(user, company):
	user = cstr(user).strip()
	if not user:
		return None
	found = frappe.db.get_value("User", user, ["name", "enabled", "user_type"], as_dict=True)
	if not found or not found.enabled or found.user_type != "System User" or found.name == "Administrator":
		frappe.throw(_("Choose a colleague who signs in here."))
	allowed = allowed_companies(found.name)
	if allowed is not None and company not in allowed:
		frappe.throw(_("They do not work for {0}.").format(company))
	return found.name
