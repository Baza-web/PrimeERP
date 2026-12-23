# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""A private page of one home for one buyer, sent on WhatsApp and opened without signing in.

`create`, `links` and `switch_off` are the salesperson's, under the ordinary permissions of the
Buyer Link record. `home`, `opened`, `picture` and `code` are the buyer's: the only calls here that take a
guest, and each starts from the link's token. The token is the record's name with a signature made
from the site's own secret key, so it cannot be guessed or made from the record, and it is not
stored. It opens that one home and nothing else: no other home, no other buyer, no customer
record, and no price unless the salesperson chose to show it. A link that has ended, was switched
off or never existed gives the same answer: that it does not open.

WhatsApp reads a page to draw the preview of a link. The opens are therefore counted by a call the
page itself makes, which a preview does not."""

import hashlib
import hmac
import re
from io import BytesIO

import frappe
from frappe import _
from frappe.utils import add_days, add_to_date, cint, cstr, flt, getdate, now_datetime, nowdate, quote

from primeos import plans
from primeos.prime_os.branding import business_name
from primeos.property import studio

PAGE = "/prime-os/home/"
DEFAULT_DAYS = 30
# coming back within this time is the same visit
SAME_VISIT_MINUTES = 30
GONE = ("Sold", "Handed Over")
# numbers there keep their first 0 after the country code: Italy, San Marino, Ivory Coast, Congo
KEEPS_ZERO = ("39", "378", "225", "242")
TYPE_VIEWS = ("Photo", "Panorama", "Video", "Cutaway", "Fly-in", "Plan")


# ---- the token --------------------------------------------------------------------------------

def _signature(name):
	from frappe.utils.password import get_encryption_key

	return hmac.new(get_encryption_key().encode(), f"buyer-link:{name}".encode(), hashlib.sha256).hexdigest()[:32]


def token_of(name):
	return f"{name}-{_signature(name)}"


def _link(token):
	"""The record a token opens, or None."""
	name, _dash, signature = cstr(token if isinstance(token, str) else "").partition("-")
	if not name or not hmac.compare_digest(signature.encode(), _signature(name).encode()):
		return None
	link = frappe.db.get_value(
		"Buyer Link", name,
		["name", "buyer_name", "property_unit", "expires_on", "switched_off", "show_price", "contact_name", "contact_phone", "payment_plan"],
		as_dict=True,
	)
	if not link or link.switched_off or getdate(link.expires_on) < getdate(nowdate()):
		return None
	return link


# ---- the salesperson's side ---------------------------------------------------------------------

def _dial_code(company):
	from frappe.geo.country_info import get_country_info

	country = frappe.db.get_value("Company", company, "country")
	return re.sub(r"\D", "", cstr((get_country_info(country) or {}).get("isd"))) if country else ""


def whatsapp_number(value, company):
	"""The number the way WhatsApp takes it: country code first, digits only. A number written the
	local way (077 …) gets the code of the company's country."""
	text = cstr(value).strip()
	# "+94 (0)77 …": the 0 in brackets is only for calls inside the country
	digits = re.sub(r"\D", "", text.replace("(0)", ""))
	if not digits:
		return ""
	code = _dial_code(company)
	# a number of ten digits can itself begin with 91 in India, or 1 in North America
	whole = len(code) + (10 if code in ("91", "1") else 8)
	if text.startswith("+"):
		pass
	elif digits.startswith("00"):
		digits = digits[2:]
	elif digits.startswith("0") or not code or not (digits.startswith(code) and len(digits) >= whole):
		local = digits if code in KEEPS_ZERO else digits.lstrip("0")
		digits = code + local if code and len(local) <= 10 else ""
	# the same 0 without its brackets, "+94 077 …"
	if code and code not in KEEPS_ZERO and digits.startswith(f"{code}0"):
		digits = code + digits[len(code) + 1:]
	if not 8 <= len(digits) <= 15:
		frappe.throw(_("{0} is not a full phone number. Write it with its country code, like +94 77 123 4567.").format(text))
	return digits


def plan_of(name, project):
	"""The payment plan template by that name, if it is this project's own or everybody's."""
	settings = studio._templates_for(project)
	return next(iter(frappe.get_all(
		"Payment Plan Template", filters={**settings["filters"], "name": name}, fields=settings["fields"],
	)), None) if name and isinstance(name, str) else None


def _row(link):
	live = not link.switched_off and getdate(link.expires_on) >= getdate(nowdate())
	return {
		"name": link.name, "buyer_name": link.buyer_name, "property_unit": link.property_unit,
		"unit_code": frappe.db.get_value("Property Unit", link.property_unit, "unit_code"),
		"expires_on": link.expires_on, "switched_off": bool(link.switched_off), "live": live,
		"show_price": bool(link.show_price), "contact_name": link.contact_name, "mobile": cstr(link.mobile).lstrip("+"),
		"opens": cint(link.opens), "last_opened": link.last_opened, "creation": link.creation,
		"path": PAGE + token_of(link.name) if live else None,
	}


@frappe.whitelist()
def my_contact(property_unit):
	"""Who the buyer should answer to: the salesperson's own name and number, to check and change."""
	studio._home_for_sale(property_unit)
	user = frappe.db.get_value("User", frappe.session.user, ["full_name", "mobile_no", "phone"], as_dict=True)
	agent = frappe.db.get_value("Sales Agent", {"user": frappe.session.user}, "contact_phone")
	return {"name": user.full_name, "phone": agent or user.mobile_no or user.phone or ""}


@frappe.whitelist(methods=["POST"])
def create(property_unit, buyer_name, mobile=None, days=DEFAULT_DAYS, show_price=0, contact_name=None, contact_phone=None, payment_plan=None):
	unit = studio._home_for_sale(property_unit)
	doc = frappe.get_doc({
		"doctype": "Buyer Link", "property_unit": unit.name, "company": unit.company,
		"buyer_name": cstr(buyer_name).strip()[:100],
		"mobile": cstr(mobile),
		"expires_on": add_days(nowdate(), cint(days)), "show_price": 1 if cint(show_price) else 0,
		"contact_name": cstr(contact_name).strip()[:100], "contact_phone": cstr(contact_phone),
		"payment_plan": cstr(payment_plan),
	}).insert()
	return _row(doc)


@frappe.whitelist()
def links(project=None, property_unit=None):
	"""The links sent for a home, or for a whole project, newest first."""
	if not project and not property_unit:
		frappe.throw(_("Choose a project or a home."))
	filters = {"property_unit": property_unit} if property_unit else {"project": project}
	return [_row(row) for row in frappe.get_list(
		"Buyer Link", filters=filters, fields=["*"], order_by="creation desc", limit_page_length=100,
	)]


@frappe.whitelist(methods=["POST"])
def switch_off(name):
	doc = frappe.get_doc("Buyer Link", name)
	doc.check_permission("write")
	doc.switched_off = 1
	# the payment plan it showed may have been deleted since
	doc.flags.ignore_links = True
	doc.save()
	return _row(doc)


# ---- the buyer's side ---------------------------------------------------------------------------

def _shown(link, unit, token):
	"""What the page may show, as (project rows, type rows); private files go through `picture`."""
	floor, tower = studio.parse_floor(unit.floor_no), (unit.tower or "").strip()
	project = studio._media_rows("Project", [unit.project])[unit.project] if unit.project else []
	home = studio._media_rows("Unit Type", [unit.unit_type])[unit.unit_type] if unit.unit_type else []

	def covers(area):
		return floor is not None and area.get("tower") == tower and area.get("floor_from", 0) <= floor <= area.get("floor_to", -1)

	photos = [m for m in project if m["view_type"] == "Photo"]
	building = next((m for m in photos if any(covers(a) for a in m.get("floor_areas") or [])), None)
	kept = [building or (photos[0] if photos else None)]
	kept.append(next((m for m in project if m["view_type"] == "Panorama"), None))
	kept.append(next((m for m in project if m["view_type"] == "Video"), None))
	kept.append(next((
		m for m in project if m["view_type"] == "Floor Cutaway" and floor is not None and m["floor_from"] is not None
		and m["floor_from"] <= floor <= (m["floor_to"] if m["floor_to"] is not None else m["floor_from"])
	), None))
	project = [m for m in kept if m]
	for m in project:
		if m.get("floor_areas"):
			m["floor_areas"] = [a for a in m["floor_areas"] if covers(a)]
	home = [m for m in home if m["view_type"] in TYPE_VIEWS]
	rows = {m["row"] for m in home}
	for m in home:
		if m["view_type"] == "Cutaway":
			# a pin leads to a picture this page has
			m["hotspots"] = [p for p in m.get("hotspots") or [] if isinstance(p, dict) and p.get("target") in rows]
	for m in project + home:
		for key, night in (("url", ""), ("night_url", "&night=1")):
			if (m.get(key) or "").startswith("/api/method/"):
				m[key] = (
					"/api/method/primeos.property.buyer_link.picture"
					f"?token={quote(token)}&row={quote(m['row'])}{night}"
				)
	return project, home


def _unit(link):
	return frappe.db.get_value(
		"Property Unit", link.property_unit,
		["name", "unit_code", "project", "company", "tower", "floor_no", "unit_type", "size_sqft", "status", "list_price",
			"view", "is_sample_data"],
		as_dict=True,
	)


def _storeys(inventory):
	"""How high the homes go. A level whose homes are all duplexes rises through two storeys."""
	duplex = set(frappe.get_all(
		"Unit Type", filters={"name": ["in", list({u.unit_type or "" for u in inventory})], "residence_class": "Duplex"}, pluck="name",
	)) if inventory else set()
	levels = {}
	for u in inventory:
		floor = studio.parse_floor(u.floor_no)
		if floor is not None:
			levels.setdefault(((u.tower or "").strip(), floor), []).append(u.unit_type in duplex)
	return max([floor + (1 if all(kinds) else 0) for (_tower, floor), kinds in levels.items()] or [0])


@frappe.whitelist(allow_guest=True)
def home(token=None):
	link = _link(token)
	unit = _unit(link) if link else None
	if not unit:
		return {"open": False}
	kind = frappe.db.get_value(
		"Unit Type", unit.unit_type, ["type_name", "bedrooms", "size_sqft", "residence_class"], as_dict=True,
	) if unit.unit_type else None
	kind = kind or frappe._dict()
	project_media, home_media = _shown(link, unit, token)

	# where the home stands, for the way up the building in the walkthrough
	inventory = frappe.get_all(
		"Property Unit", filters={"project": unit.project, "company": unit.company},
		fields=["name", "unit_code", "tower", "floor_no", "unit_type"], limit_page_length=0,
	) if unit.project else []
	floor = studio.parse_floor(unit.floor_no)
	tower = (unit.tower or "").strip()
	# "Home 2" before "Home 10", the order the Studio puts a level in
	inventory.sort(key=lambda u: [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", cstr(u.unit_code))])
	level = [
		u.name for u in inventory
		if floor is not None and studio.parse_floor(u.floor_no) == floor and (u.tower or "").strip() == tower
	]
	price = flt(unit.list_price) if link.show_price and unit.status not in GONE else 0
	template = plan_of(link.payment_plan, unit.project) if price else None
	payment = next(iter(studio.plans_at(price, [template])), None) if template else None
	sun = studio.read_sun(unit.project) if unit.project else None
	view = (unit.view or "").strip() or None
	return {
		"open": True,
		"business": business_name() or unit.company,
		"buyer": link.buyer_name,
		"expires_on": link.expires_on,
		"contact": {"name": link.contact_name or "", "phone": cstr(link.contact_phone).lstrip("+")},
		"project": {
			"name": frappe.db.get_value("Project", unit.project, "project_name") if unit.project else "",
			"homes": len(inventory),
			"storeys": _storeys(inventory),
			"media": project_media,
		},
		"home": {
			"code": unit.unit_code, "tower": tower, "floor": floor, "view": view,
			"sun": {k: sun[k] for k in ("latitude", "longitude", "time_zone")} | {"faces": sun["faces"][view]}
			if sun and view in sun["faces"] else None,
			"status": unit.status, "sample": bool(unit.is_sample_data),
			"size_sqft": flt(unit.size_sqft) or flt(kind.size_sqft) or None,
			"type_name": kind.type_name, "bedrooms": cint(kind.bedrooms) or None,
			"residence_class": kind.residence_class or None,
			"place": level.index(unit.name) + 1 if unit.name in level else 0, "homes_on_level": len(level),
			"media": home_media,
		},
		"price": {
			"currency": frappe.db.get_value("Company", unit.company, "default_currency"), "amount": price,
			"plan": {"rows": payment["rows"]} if payment else None,
		} if price else None,
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def opened(token=None):
	"""The page says it has been opened. A colleague looking at it, signed in, is not the buyer."""
	link = _link(token)
	if link and frappe.session.user == "Guest":
		now = now_datetime()
		frappe.db.sql(
			"""update `tabBuyer Link` set opens = opens + 1, first_opened = ifnull(first_opened, %(now)s), last_opened = %(now)s
			where name = %(name)s and (last_opened is null or last_opened < %(before)s)""",
			{"now": now, "name": link.name, "before": add_to_date(now, minutes=-SAME_VISIT_MINUTES)},
		)
	return {"ok": True}


@frappe.whitelist(allow_guest=True, methods=["GET"])
def picture(token=None, row=None, night=None):
	"""One private picture or film, only if it is one this buyer's page shows."""
	link = _link(token)
	unit = _unit(link) if link else None
	if unit:
		project_media, home_media = _shown(link, unit, token)
		if any(m["row"] == row for m in project_media):
			return studio.send_media("Project", unit.project, row, night)
		if any(m["row"] == row for m in home_media):
			return studio.send_media("Unit Type", unit.unit_type, row, night)
	frappe.throw(_("This file is not available."), frappe.PermissionError)


@frappe.whitelist(allow_guest=True)
def code(token=None):
	"""The square code on the printed brochure: a phone's camera opens the same private page."""
	link = _link(token)
	if not link:
		return {"open": False}
	import pyqrcode

	out = BytesIO()
	pyqrcode.create(frappe.utils.get_url(PAGE + token_of(link.name))).svg(out, scale=4, quiet_zone=2, xmldecl=False)
	return {"open": True, "svg": out.getvalue().decode()}


def preview(path):
	"""What WhatsApp shows of the link: the project and its picture. Never the buyer's name."""
	out = {"share_title": "PRIME OS", "share_text": "", "share_image": ""}
	if not path.startswith(PAGE):
		return out
	out["share_title"] = "A home for you"
	link = _link(path[len(PAGE):].strip("/").removesuffix("/brochure")) if plans.has("studio") else None
	unit = _unit(link) if link else None
	if unit:
		project = frappe.db.get_value("Project", unit.project, "project_name") if unit.project else ""
		out["share_title"] = f"{unit.unit_code}, {project}" if project else unit.unit_code
		out["share_text"] = _("Walk through this home, prepared for you by {0}.").format(business_name() or unit.company)
		cover = next((m["url"] for m in _shown(link, unit, "")[0] if m["view_type"] == "Photo"), "")
		if cover.startswith("/files/"):
			out["share_image"] = frappe.utils.get_url(cover)
	return out
