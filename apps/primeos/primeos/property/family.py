# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""The family page (DECISIONS D59): the buyer opens it from their own private page and passes it on, and
the people they ask say what they think of each home.

It is the buyer's to open and to close. It shows the same homes without a price, and a person there can
do one thing: give an opinion. They cannot put the buyer's hearts, move the buyer's visit or ask to hold a
home: `buyer_link._link` gives a family token no name to act on. What is written is read by the buyer, by
the others with the page and by the salesperson, and the page says so before anything is sent."""

import hashlib

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, cstr, now_datetime, nowdate

from primeos.property import buyer_link

DOCTYPE, LOOK = "Family Opinion", "Home Look"
OPINIONS = ("Love it", "Maybe", "Not for me")
MAX_PEOPLE = 12
MAX_NOTE = 240


def token(name):
	return buyer_link.token_of(buyer_link.FAMILY + name)


def _key(key):
	"""Whose opinion it is: a random word the visitor's own browser keeps, never stored as it came."""
	key = cstr(key if isinstance(key, str) else "")
	return hashlib.sha256(key.encode()).hexdigest()[:32] if 16 <= len(key) <= 80 else None


def rows(names):
	"""The opinions on some links, by link, the newest last, each with the code of its home."""
	out = {}
	found = frappe.get_all(
		DOCTYPE, filters={"buyer_link": ["in", names]}, fields=["name", "buyer_link", "property_unit", "person", "person_key", "opinion", "note", "given_on"],
		order_by="given_on asc", limit_page_length=0,
	) if names else []
	codes = dict(frappe.get_all(
		"Property Unit", filters={"name": ["in", list({r.property_unit for r in found})]}, fields=["name", "unit_code"], as_list=True,
	)) if found else {}
	for r in found:
		r.code = codes.get(r.property_unit) or r.property_unit
		out.setdefault(r.buyer_link, []).append(r)
	return out


def told(name):
	"""What the salesperson sees of a family's opinions."""
	return [{k: r[k] for k in ("person", "code", "opinion", "note", "given_on")} for r in rows([name]).get(name, [])]


def _page(link, key=None):
	name, mine = link.name or link.family, _key(key)
	on = bool(link.family) or bool(frappe.db.get_value("Buyer Link", name, "family_on"))
	return {
		"open": True, "on": on, "path": buyer_link.PAGE + token(name) if on and link.name else None,
		"opinions": [
			{"id": r.name, "person": r.person, "code": r.code, "opinion": r.opinion, "note": r.note or "", "mine": bool(mine and r.person_key == mine)}
			for r in rows([name]).get(name, [])
		],
	}


@frappe.whitelist(allow_guest=True)
def opinions(token=None, key=None):
	"""For the buyer's page and the family's: what has been said so far."""
	link = buyer_link._link(token)
	if not link or link.qr:
		return {"open": False}
	return _page(link, key)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=60, seconds=60 * 60)
def share(token=None, on=1):
	"""The buyer opens the family page, or closes it. What was said stays with their own page."""
	link = buyer_link._link(token)
	if not link or not link.name:
		return {"open": False}
	if frappe.session.user != "Guest":
		return {**_page(link), "kept": False}
	frappe.db.set_value("Buyer Link", link.name, "family_on", 1 if cint(on) else 0, update_modified=False)
	return {**_page(link), "kept": True}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=60, seconds=60 * 60)
def give(token=None, key=None, name=None, opinion=None, note=None, n=0, code=None):
	"""Somebody of the family says what they think of the n-th home. Said again, it replaces what they said."""
	link, n = buyer_link._link(token), cint(n)
	if not link or not link.family or not 0 <= n < len(link.homes):
		return {"open": False}
	if frappe.session.user != "Guest":
		return {**_page(link, key), "kept": False}
	mine, person = _key(key), " ".join(cstr(name).split())[:40]
	if not mine or opinion not in OPINIONS:
		frappe.throw(_("Choose what you think of this home."))
	if not person:
		frappe.throw(_("Write your name, so they know who it is from."))
	unit = buyer_link._unit(link, n)
	if unit:
		buyer_link.same_home(unit, code)
	if not unit or unit.status in buyer_link.GONE:
		frappe.throw(_("This home is no longer available."))
	# one after the other, so that the count below holds
	frappe.db.sql("select name from `tabBuyer Link` where name = %s for update", link.family)
	given = frappe.db.sql(f"select name, person_key, property_unit from `tab{DOCTYPE}` where buyer_link = %s for update", link.family, as_dict=True)
	people = {r.person_key for r in given}
	if mine not in people and len(people) >= MAX_PEOPLE:
		frappe.throw(_("Many people have given their opinion here already. Please tell them yourself."))
	before = next((r.name for r in given if r.person_key == mine and r.property_unit == unit.name), None)
	doc = frappe.get_doc(DOCTYPE, before, for_update=True) if before else frappe.new_doc(DOCTYPE)
	doc.update({
		"buyer_link": link.family, "property_unit": unit.name, "project": unit.project, "company": unit.company, "person": person, "person_key": mine,
		"opinion": opinion, "note": cstr(note).strip()[:MAX_NOTE], "given_on": now_datetime(),
	})
	doc.save(ignore_permissions=True)
	# one person has one name on the page
	frappe.db.sql(f"update `tab{DOCTYPE}` set person = %s where buyer_link = %s and person_key = %s", (person, link.family, mine))
	return {**_page(link, key), "kept": True}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=60, seconds=60 * 60)
def take_away(token=None, id=None, key=None):
	"""The buyer takes an opinion off their page; whoever gave one takes their own back."""
	link = buyer_link._link(token)
	if not link or link.qr:
		return {"open": False}
	if frappe.session.user != "Guest":
		return {**_page(link, key), "kept": False}
	which = {"name": cstr(id), "buyer_link": link.name or link.family}
	if not link.name:
		which["person_key"] = _key(key) or "-"
	frappe.db.delete(DOCTYPE, which)
	return {**_page(link, key), "kept": True}


# ---- which homes are looked at --------------------------------------------------------------------

@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=300, seconds=60 * 60)
def looked(token=None, n=0):
	"""The page says which home is on show: one line for each home, page and day, for the interest map
	(property/interest.py). A colleague signed in is not counted, and nothing about the visitor is kept."""
	link, n = buyer_link._link(token), cint(n)
	if not link or frappe.session.user != "Guest" or not 0 <= n < len(link.homes):
		return {"ok": True}
	unit = frappe.db.get_value("Property Unit", link.homes[n], ["name", "project", "company"], as_dict=True)
	if unit:
		source, sent = ("Page", link.name) if link.name else ("Family", link.family) if link.family else ("Code", None)
		# the name is made from what the line is about, so two at once are one line
		name = hashlib.sha256(f"{unit.name}|{source}|{sent}|{nowdate()}".encode()).hexdigest()[:20]
		frappe.db.sql(
			f"""insert into `tab{LOOK}` (name, creation, modified, modified_by, owner, property_unit, project, company, buyer_link, source, looked_on, times)
			values (%(name)s, %(now)s, %(now)s, 'Guest', 'Guest', %(unit)s, %(project)s, %(company)s, %(link)s, %(source)s, %(day)s, 1)
			on duplicate key update times = times + 1, modified = %(now)s""",
			{"name": name, "now": now_datetime(), "unit": unit.name, "project": unit.project, "company": unit.company, "link": sent, "source": source, "day": nowdate()},
		)
	return {"ok": True}


def forget_link(doc, method=None):
	"""A private page that is deleted takes the family's words with it. A hold that was asked for stays."""
	forget([doc.name])


def forget(links):
	from primeos.property import offer

	if links:
		frappe.db.delete(DOCTYPE, {"buyer_link": ["in", links]})
		frappe.db.delete(LOOK, {"buyer_link": ["in", links]})
		offer.forget({"buyer_link": ["in", links]})
		frappe.db.set_value("Hold Request", {"buyer_link": ["in", links]}, "buyer_link", None, update_modified=False)
