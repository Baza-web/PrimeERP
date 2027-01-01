# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""A private page of one home, or of the few a buyer likes, sent to them and opened without signing in.

`create`, `links` and `switch_off` are the salesperson's, under the ordinary permissions of the
Buyer Link record. `home`, `opened`, `picture` and `code` are the buyer's: the only calls here that take a
guest, and each starts from the link's token. The token is the record's name with a signature made
from the site's own secret key, so it cannot be guessed or made from the record, and it is not
stored. It opens the homes on that link and nothing else: no other home, no other buyer, no customer
record, and no price unless the salesperson chose to show it. A link that has ended, was switched
off or never existed gives the same answer: that it does not open.

Every home also has a page of its own behind a QR code, for a door, a model or a screen: the same page
without a buyer's name and never with a price. Its token is signed the same way from the home's name, so
it exists only once a colleague has shown or printed the code, and it can be switched off on the home.

The buyer can open a third kind, for their family (property/family.py): the same homes, without a price,
where the others say what they think. It has a token of its own, and none of the buyer's own doings.

A guest can write a few things. `ask_visit`: a Site Visit marked Requested, for the sales team to confirm.
`favourite`: which of the homes on their own link they love, which the salesperson who sent it then sees.
An opinion on a family page, and that they ask for a home to be held (sales_pipeline/hold.py), which holds
nothing until somebody here agrees.

WhatsApp reads a page to draw the preview of a link. The opens are therefore counted by a call the
page itself makes, which a preview does not."""

import hashlib
import hmac
import re
from io import BytesIO

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, add_to_date, cint, cstr, flt, getdate, now_datetime, nowdate, quote

from primeos import plans
from primeos.demo import names as demo_names
from primeos.demo import registry as demo_registry
from primeos.prime_os.access import company_filters, company_scope
from primeos.prime_os.branding import business_name
from primeos.property import studio

PAGE = "/prime-os/home/"
DEFAULT_DAYS = 30
MAX_HOMES = 6
MAX_PICTURES = 48
VISIT_TIMES = tuple(f"{hour:02d}:00" for hour in range(9, 18))
VISIT_DAYS = 60
MAX_CODES = 300
NO_LEVEL = "none"  # the homes whose level is not known, printed together
MAX_WAITING = 20  # requests from one home's printed code that wait to be confirmed
QR = "q."
FAMILY = "f."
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


def qr_key(property_unit, known=None):
	"""What a home's printed code holds: its own key, not its name, so a renamed home keeps its code."""
	key = known or frappe.db.get_value("Property Unit", property_unit, "qr_key")
	if not key:
		key = frappe.generate_hash(length=16)
		# two people may print the same home for the first time at once: the first key stays
		frappe.db.sql("update `tabProperty Unit` set qr_key = %s where name = %s and ifnull(qr_key, '') = ''", (key, property_unit))
		frappe.clear_document_cache("Property Unit", property_unit)
		key = frappe.db.sql("select qr_key from `tabProperty Unit` where name = %s for update", property_unit)[0][0]
	return key


def qr_token(property_unit, known=None):
	key = QR + qr_key(property_unit, known)
	return f"{key}-{_signature(key)}"


def _link(token):
	"""The record a token opens, or None. For a home's QR code it is made up on the spot."""
	name, _dash, signature = cstr(token if isinstance(token, str) else "").rpartition("-")
	if not name or not hmac.compare_digest(signature.encode(), _signature(name).encode()):
		return None
	if name.startswith(QR):
		unit = frappe.db.get_value("Property Unit", {"qr_key": name[len(QR):]}, ["name", "qr_off", "company"], as_dict=True)
		if not unit or unit.qr_off:
			return None
		return frappe._dict(
			name=None, qr=True, homes=[unit.name], buyer_name="", expires_on=None, show_price=0, payment_plan=None,
			contact_name="", contact_phone=read_number(frappe.db.get_value("Company", unit.company, "phone_no"), unit.company) or "",
		)
	family = name.startswith(FAMILY)
	link = frappe.db.get_value(
		"Buyer Link", name[len(FAMILY):] if family else name,
		["name", "buyer_name", "property_unit", "expires_on", "switched_off", "show_price", "contact_name", "contact_phone", "payment_plan",
			"mobile", "email", "owner", "favourites", "family_on"],
		as_dict=True,
	)
	if not link or link.switched_off or getdate(link.expires_on) < getdate(nowdate()):
		return None
	link.homes = [link.property_unit, *_more(link.name)]
	if family:
		# without a name, so that nothing kept for the buyer can be read or changed with it, and no price
		return frappe._dict(
			name=None, family=link.name, homes=link.homes, buyer_name=link.buyer_name, expires_on=link.expires_on, show_price=0, payment_plan=None,
			contact_name=link.contact_name, contact_phone=link.contact_phone,
		) if link.family_on else None
	return link


def same_home(unit, code):
	"""The page says which home was on the screen: another one may have been chosen while it loaded."""
	if code and code != unit.unit_code:
		frappe.throw(_("The page was still loading. Please try once more."))


def _more(name):
	return frappe.get_all(
		"Buyer Link Home", filters={"parent": name, "parenttype": "Buyer Link"}, order_by="idx asc", pluck="property_unit",
	)


# ---- the salesperson's side ---------------------------------------------------------------------

def _dial_code(company):
	from frappe.geo.country_info import get_country_info

	country = frappe.db.get_value("Company", company, "country")
	return re.sub(r"\D", "", cstr((get_country_info(country) or {}).get("isd"))) if country else ""


def read_number(value, company):
	"""The number the way WhatsApp takes it: country code first, digits only. A number written the
	local way (077 …) gets the code of the company's country. None when it is not a whole number."""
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
	return digits if 8 <= len(digits) <= 15 else None


def whatsapp_number(value, company):
	digits = read_number(value, company)
	if digits is None:
		frappe.throw(_("{0} is not a full phone number. Write it with its country code, like +94 77 123 4567.").format(cstr(value).strip()))
	return digits


def plan_of(name, project):
	"""The payment plan template by that name, if it is this project's own or everybody's."""
	settings = studio._templates_for(project)
	return next(iter(frappe.get_all(
		"Payment Plan Template", filters={**settings["filters"], "name": name}, fields=settings["fields"],
	)), None) if name and isinstance(name, str) else None


def _loved(link, homes):
	"""The homes on the link that the buyer marked with a heart, in the order of the page."""
	marked = set(cstr(link.get("favourites")).split("\n"))
	return [home for home in homes if home in marked]


def _row(link):
	from primeos.property import family
	from primeos.sales_pipeline import hold

	live = not link.switched_off and getdate(link.expires_on) >= getdate(nowdate())
	homes = [link.property_unit, *_more(link.name)]
	codes = dict(frappe.get_all("Property Unit", filters={"name": ["in", homes]}, fields=["name", "unit_code"], as_list=True))
	return {
		"name": link.name, "buyer_name": link.buyer_name, "property_unit": link.property_unit,
		"unit_code": ", ".join(codes.get(home, home) for home in homes), "homes": len(homes),
		"expires_on": link.expires_on, "switched_off": bool(link.switched_off), "live": live,
		"show_price": bool(link.show_price), "contact_name": link.contact_name, "mobile": cstr(link.mobile).lstrip("+"), "email": link.email,
		"visit": _visit_of(link.name), "favourites": [codes.get(home, home) for home in _loved(link, homes)],
		"family": family.told(link.name), "holds": hold.of_link(link.name),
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
def create(property_unit, buyer_name, mobile=None, days=DEFAULT_DAYS, show_price=0, contact_name=None, contact_phone=None, payment_plan=None, more_homes=None, email=None):
	unit = studio._home_for_sale(property_unit)
	others = frappe.parse_json(more_homes) if isinstance(more_homes, str) and more_homes else more_homes or []
	if not isinstance(others, list) or not all(isinstance(home, str) for home in others):
		frappe.throw(_("Those homes could not be read."))
	others = [studio._home_for_sale(home).name for home in others[:MAX_HOMES]]
	doc = frappe.get_doc({
		"doctype": "Buyer Link", "property_unit": unit.name, "company": unit.company,
		"buyer_name": cstr(buyer_name).strip()[:100],
		"mobile": cstr(mobile), "email": cstr(email).strip(),
		"more_homes": [{"property_unit": home} for home in others],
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
	either = None
	if property_unit:
		beside = frappe.get_all("Buyer Link Home", filters={"property_unit": property_unit, "parenttype": "Buyer Link"}, pluck="parent")
		either = [["property_unit", "=", property_unit], ["name", "in", beside]]
	return [_row(row) for row in frappe.get_list(
		"Buyer Link", filters=None if property_unit else {"project": project}, or_filters=either, fields=["*"], order_by="creation desc", limit_page_length=100,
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


def _square(address):
	"""A QR code as a drawing. The lighter correction level keeps the squares large enough to scan from paper."""
	import pyqrcode

	out = BytesIO()
	pyqrcode.create(address, error="M").svg(out, scale=4, quiet_zone=2, xmldecl=False)
	# it takes the size of the place it is put in
	return re.sub(r'height="(\d+)" width="(\d+)"', r'viewBox="0 0 \2 \1"', out.getvalue().decode(), count=1)


def _address(token):
	return frappe.utils.get_url(PAGE + quote(token))


@frappe.whitelist()
def qr_codes(project=None, property_unit=None, tower=None, floor_from=None, floor_to=None):
	"""The QR code of one home, or of every home of a project, of one of its wings, or of some of its
	levels, to show or print. Very many homes are printed a part at a time: then only the wings and
	the parts (levels that fit together on one printing) come back."""
	frappe.has_permission("Buyer Link", "create", throw=True)
	towers = []
	if property_unit:
		filters = {"name": studio._home_for_sale(property_unit).name}
	elif project:
		filters = {"project": project, **company_filters(company_scope())}
		towers = sorted({cstr(t).strip() for t in frappe.get_list("Property Unit", filters=filters, pluck="tower", distinct=True, limit_page_length=0)} - {""})
		if tower:
			filters["tower"] = tower
	else:
		frappe.throw(_("Choose a project or a home."))
	rows = frappe.get_list(
		"Property Unit", filters=filters,
		fields=["name", "unit_code", "tower", "floor_no", "status", "status_is_demo", "qr_off", "qr_key", "unit_type"], limit_page_length=0,
	)
	for row in rows:
		_as_it_is(row)
		row.floor = studio.parse_floor(row.pop("floor_no"))
	if floor_from == NO_LEVEL:
		rows = [r for r in rows if r.floor is None]
		whole_level = True
	elif floor_from not in (None, "") and floor_to not in (None, ""):
		low, high = sorted((cint(floor_from), cint(floor_to)))
		rows = [r for r in rows if r.floor is not None and low <= r.floor <= high]
		whole_level = low == high
	else:
		whole_level = False
	if len(rows) > MAX_CODES and not whole_level:
		return {"homes": [], "towers": towers, "too_many": True, "parts": _parts(rows)}
	kinds = {k.name: k for k in frappe.get_all(
		"Unit Type", filters={"name": ["in", list({r.unit_type for r in rows if r.unit_type})]}, fields=["name", "type_name", "bedrooms"],
	)}
	rows.sort(key=lambda u: (cstr(u.tower), u.floor or 0, _natural(u.unit_code)))
	for row in rows:
		kind = kinds.get(row.pop("unit_type")) or frappe._dict()
		token = qr_token(row.name, row.pop("qr_key"))
		row.update({
			"type_name": kind.type_name, "bedrooms": cint(kind.bedrooms) or None,
			"gone": row.status in GONE, "path": PAGE + quote(token), "svg": _square(_address(token)),
		})
	return {"homes": rows, "towers": towers, "too_many": False, "parts": []}


def _parts(rows):
	"""Levels put together so that each part has no more homes than one printing takes."""
	levels = {}
	for row in rows:
		if row.floor is not None:
			levels[row.floor] = levels.get(row.floor, 0) + 1
	parts = []
	for level in sorted(levels):
		if parts and parts[-1]["homes"] + levels[level] <= MAX_CODES:
			parts[-1].update(to=level, homes=parts[-1]["homes"] + levels[level])
		else:
			parts.append({"from": level, "to": level, "homes": levels[level]})
	rest = sum(1 for row in rows if row.floor is None)
	return parts + ([{"from": NO_LEVEL, "to": NO_LEVEL, "homes": rest}] if rest else [])


@frappe.whitelist(methods=["POST"])
def switch_qr(property_unit, on):
	"""Close or open the page behind a home's printed code. For whoever may edit the home."""
	doc = studio._home_for_sale(property_unit)
	doc.check_permission("write")
	doc.db_set("qr_off", 0 if cint(on) else 1)
	return {"qr_off": bool(doc.qr_off)}


# ---- the buyer's side ---------------------------------------------------------------------------

def _natural(code):
	""""Home 2" before "Home 10", the order the Studio puts a level in."""
	return [(0, int(t), "") if t.isdigit() else (1, 0, t.lower()) for t in re.split(r"(\d+)", cstr(code)) if t]


def _shown(link, unit, token):
	"""What the page may show, as (project rows, type rows); private files go through `picture`, or stay as
	they are for a colleague who looks without a token (None). The building's own picture is the first
	photo; the others are of the building and what it offers."""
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
	kept.append(next((m for m in project if m["view_type"] == "Site Map"), None))
	kept.append(next((
		m for m in project if m["view_type"] == "Floor Cutaway" and floor is not None and m["floor_from"] is not None
		and m["floor_from"] <= floor <= (m["floor_to"] if m["floor_to"] is not None else m["floor_from"])
	), None))
	taken = {m["row"] for m in kept if m}
	project = [m for m in kept if m] + [m for m in photos if m["row"] not in taken][:MAX_PICTURES]
	for m in project:
		if m.get("floor_areas"):
			m["floor_areas"] = [a for a in m["floor_areas"] if covers(a)]
	home = [m for m in home if m["view_type"] in TYPE_VIEWS]
	rows = {m["row"] for m in home}
	for m in home:
		if m["view_type"] == "Cutaway":
			# a pin leads to a picture this page has
			m["hotspots"] = [p for p in m.get("hotspots") or [] if isinstance(p, dict) and p.get("target") in rows | {studio.OUTLOOK}]
	for m in project + home if token is not None else []:
		for key, night in (("url", ""), ("night_url", "&night=1")):
			if (m.get(key) or "").startswith("/api/method/"):
				m[key] = (
					"/api/method/primeos.property.buyer_link.picture"
					f"?token={quote(token)}&row={quote(m['row'])}{night}"
				)
	return project, home


def _as_it_is(home):
	"""A home only shown as sold or reserved for a demo is available, and a buyer is told so."""
	if home and home.pop("status_is_demo", 0):
		home.status = "Available"


def _unit(link, n=0):
	"""The n-th home of the link, from 0. A sold home's QR code opens nothing: somebody lives there now,
	or soon will, and its page is closed to passers-by."""
	n = cint(n)
	unit = frappe.db.get_value(
		"Property Unit", link.homes[n if 0 <= n < len(link.homes) else 0],
		["name", "unit_code", "project", "company", "tower", "floor_no", "unit_type", "size_sqft", "status", "list_price",
			"view", "position", "is_sample_data", "price_is_demo", "status_is_demo"],
		as_dict=True,
	)
	_as_it_is(unit)
	return None if unit and link.qr and unit.status in GONE else unit


def _storeys(inventory):
	"""How high the homes go. A level whose homes all rise through two storeys counts both."""
	kinds = {
		k.name: studio.storeys_of(k) for k in frappe.get_all(
			"Unit Type", filters={"name": ["in", list({u.unit_type or "" for u in inventory})]}, fields=["name", "storeys", "residence_class"],
		)
	} if inventory else {}
	levels = {}
	for u in inventory:
		floor = studio.parse_floor(u.floor_no)
		if floor is not None:
			levels.setdefault(((u.tower or "").strip(), floor), []).append(kinds.get(u.unit_type, 1))
	return max([floor + min(spans) - 1 for (_tower, floor), spans in levels.items()] or [0])


def _on_plate(plate, unit, inventory, spans):
	"""The level the home is on, from the building's outline: the outline of each home there (never
	whose it is or what it costs), the corridors and lifts, and which one is this home. None where the
	building has no outline, or the home no place on it."""
	floor = studio.parse_floor(unit.floor_no)
	if not plate or floor is None or not unit.position or unit.position not in plate["homes"]:
		return None
	homes = {}
	for u in inventory:
		at = studio.parse_floor(u.floor_no)
		if at is None or not u.position or (u.tower or "").strip() != (unit.tower or "").strip():
			continue
		for level, key in studio.plate_levels(u.position, at, spans.get(u.unit_type, 1)):
			if level == floor and key in plate["homes"]:
				homes[key] = plate["homes"][key]["at"]
	return {
		"position": unit.position, "up": plate.get("up"), "homes": homes, "home": plate["homes"][unit.position],
		"structure": [s for s in plate.get("structure") or [] if s["floors"][0] <= floor <= s["floors"][1]],
	}


def _card(link, unit, token):
	"""One home of several, for the row the buyer chooses from."""
	kind = frappe.db.get_value("Unit Type", unit.unit_type, ["type_name", "bedrooms", "size_sqft"], as_dict=True) if unit.unit_type else None
	kind = kind or frappe._dict()
	pictures = [m for m in _shown(link, unit, token)[1] if m["view_type"] in ("Photo", "Cutaway")]
	return {
		"code": unit.unit_code, "status": unit.status, "type_name": kind.type_name, "bedrooms": cint(kind.bedrooms) or None,
		"size_sqft": flt(unit.size_sqft) or flt(kind.size_sqft) or None, "floor": studio.parse_floor(unit.floor_no),
		"tower": (unit.tower or "").strip(), "view": (unit.view or "").strip() or None,
		"price": flt(unit.list_price) or None if link.show_price and unit.status not in GONE else None,
		"price_is_demo": bool(link.show_price and unit.price_is_demo),
		"picture": pictures[0]["url"] if pictures else None, "ai": bool(pictures and pictures[0]["ai_generated"]),
	}


@frappe.whitelist(allow_guest=True)
def home(token=None, n=0):
	"""One home of the link: the first, or the n-th from 0."""
	link = _link(token)
	unit = _unit(link, n) if link else None
	if not unit:
		return {"open": False, "sold": True} if link and link.qr else {"open": False}
	return page_of(link, unit, token)


def page_of(link, unit, token):
	"""Everything the page says of one home."""
	from primeos.sales_pipeline import hold

	kind = frappe.db.get_value(
		"Unit Type", unit.unit_type,
		["type_name", "bedrooms", "bathrooms", "storeys", "features", "size_sqft", "residence_class"], as_dict=True,
	) if unit.unit_type else None
	kind = kind or frappe._dict()
	project_media, home_media = _shown(link, unit, token)

	# where the home stands, for the way up the building in the walkthrough
	inventory = frappe.get_all(
		"Property Unit", filters={"project": unit.project, "company": unit.company},
		fields=["name", "unit_code", "tower", "floor_no", "unit_type", "position"], limit_page_length=0,
	) if unit.project else []
	floor = studio.parse_floor(unit.floor_no)
	tower = (unit.tower or "").strip()
	inventory.sort(key=lambda u: _natural(u.unit_code))
	level = [
		u.name for u in inventory
		if floor is not None and studio.parse_floor(u.floor_no) == floor and (u.tower or "").strip() == tower
	]
	price = flt(unit.list_price) if link.show_price and unit.status not in GONE else 0
	template = plan_of(link.payment_plan, unit.project) if price else None
	payment = next(iter(studio.plans_at(price, [template])), None) if template else None
	sun = studio.read_sun(unit.project) if unit.project else None
	view = (unit.view or "").strip() or None
	plate = studio.read_plate(unit.project) if unit.project else None
	spans = {k.name: studio.storeys_of(k) for k in frappe.get_all(
		"Unit Type", filters={"project": unit.project}, fields=["name", "storeys", "residence_class"],
	)} if plate else {}
	level_plan = _on_plate(plate, unit, inventory, spans)
	looks = studio.looks_of(plate, unit.position, floor) if plate else []
	seen = looks[0] if looks else None
	for m in home_media:
		if m["view_type"] == "Photo":
			m["url"] = studio.room_as_seen(plate, m["url"], looks)
	look = (plate or {}).get("look") or {}
	# which way the home looks: its own outline knows, else its view does
	faces = level_plan["home"].get("faces") if level_plan else None
	faces = sun["faces"].get(view) if sun and faces is None else faces
	return {
		"open": True,
		"business": business_name() or unit.company,
		"buyer": link.buyer_name,
		"qr": bool(link.qr),
		# opened by the buyer for their family: they give an opinion, and nothing else
		"family": bool(link.family),
		"homes": [_card(link, _unit(link, i), token) for i in range(len(link.homes))] if len(link.homes) > 1 else [],
		"visit": _visit_of(link.name) if link.name else None,
		# what became of the homes they asked us to hold; None where nobody can ask
		"holds": hold.of_link(link.name) if link.name else None,
		# None where nobody's favourites are kept: behind a printed code
		"favourites": _loved_codes(link) if link.name else None,
		"knows_phone": bool(link.get("mobile")),
		# by the business's own calendar, not the visitor's
		"visit_days": {"first": add_days(nowdate(), 1), "last": add_days(nowdate(), VISIT_DAYS)},
		"expires_on": link.expires_on,
		"contact": {"name": link.contact_name or "", "phone": cstr(link.contact_phone).lstrip("+")},
		"project": {
			"name": frappe.db.get_value("Project", unit.project, "project_name") if unit.project else "",
			"homes": len(inventory),
			"storeys": _storeys(inventory),
			"media": project_media,
			"profile": studio.read_profile(unit.project) if unit.project else None,
		},
		"home": {
			"code": unit.unit_code, "tower": tower, "floor": floor, "view": view,
			"sun": {k: sun[k] for k in ("latitude", "longitude", "time_zone")} | {"faces": faces}
			if sun and faces is not None else None,
			"status": unit.status, "sample": bool(unit.is_sample_data),
			"size_sqft": flt(unit.size_sqft) or flt(kind.size_sqft) or None,
			"type_name": kind.type_name, "bedrooms": cint(kind.bedrooms) or None,
			"bathrooms": cint(kind.bathrooms) or None, "features": studio.features_of(kind),
			"storeys": studio.storeys_of(kind), "on_plate": level_plan,
			"residence_class": kind.residence_class or None,
			"place": level.index(unit.name) + 1 if unit.name in level else 0, "homes_on_level": len(level),
			"media": home_media,
			# what it sees, from its own side and near its own floor
			"outlook": {k: look["views"][seen].get(k) for k in ("day", "night", "faces", "floor", "span", "opens", "marks", "concept", "night_floor")} | {"note": look.get("note") or ""}
			if seen is not None else None,
			"sights": [{k: look["sights"][n][k] for k in ("src", "title", "ai")} for n in studio.sights_of(plate, unit.position, floor)],
		},
		"price": {
			"currency": frappe.db.get_value("Company", unit.company, "default_currency"), "amount": price,
			"demo": bool(unit.price_is_demo), "plan": {"rows": payment["rows"]} if payment else None,
		} if price else None,
	}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def opened(token=None):
	"""The page says it has been opened. A colleague looking at it, signed in, is not the buyer."""
	link = _link(token)
	if link and link.name and frappe.session.user == "Guest":
		now = now_datetime()
		frappe.db.sql(
			"""update `tabBuyer Link` set opens = opens + 1, first_opened = ifnull(first_opened, %(now)s), last_opened = %(now)s
			where name = %(name)s and (last_opened is null or last_opened < %(before)s)""",
			{"now": now, "name": link.name, "before": add_to_date(now, minutes=-SAME_VISIT_MINUTES)},
		)
	return {"ok": True}


def _loved_codes(link):
	loved = _loved(link, link.homes)
	codes = dict(frappe.get_all("Property Unit", filters={"name": ["in", loved]}, fields=["name", "unit_code"], as_list=True)) if loved else {}
	return [codes[home] for home in loved if home in codes]


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=200, seconds=60 * 60)
def favourite(token=None, n=0, on=1):
	"""The buyer puts a heart on the n-th home of their link, or takes it off. A colleague looking at the
	page, signed in, is not the buyer: nothing is kept then, and the page says so."""
	link = _link(token)
	n = cint(n)
	if not link or not link.name or not 0 <= n < len(link.homes):
		return {"open": False}
	if frappe.session.user != "Guest":
		return {"open": True, "kept": False, "favourites": _loved_codes(link)}
	# two hearts pressed one after the other are both kept
	link.favourites = frappe.db.sql("select favourites from `tabBuyer Link` where name = %s for update", link.name)[0][0]
	loved, home = _loved(link, link.homes), link.homes[n]
	if cint(on) and home not in loved:
		unit = _unit(link, n)
		if not unit or unit.status in GONE:
			frappe.throw(_("This home is no longer available."))
		loved.append(home)
	elif not cint(on) and home in loved:
		loved.remove(home)
	link.favourites = "\n".join(loved)
	frappe.db.set_value("Buyer Link", link.name, {"favourites": link.favourites, "favourites_on": now_datetime()}, update_modified=False)
	return {"open": True, "kept": True, "favourites": _loved_codes(link)}


@frappe.whitelist(allow_guest=True, methods=["GET"])
def picture(token=None, row=None, night=None):
	"""One private picture or film, only if it is one this buyer's page shows."""
	link = _link(token)
	for n in range(len(link.homes) if link else 0):
		unit = _unit(link, n)
		if not unit:
			continue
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
	return {"open": True, "svg": _square(_address(token))}


# ---- asking for a visit ----------------------------------------------------------------------------

def _visit_of(name):
	"""The visit asked for on a link, while it is still ahead."""
	return frappe.db.get_value(
		"Site Visit", {"buyer_link": name, "status": ["in", ["Requested", "Scheduled"]], "scheduled_on": [">=", nowdate()]},
		["scheduled_on", "status"], as_dict=True, order_by="creation desc",
	)


def known_lead(phone, email, company, every=False):
	"""The lead of this company with that number (digits, as read_number gives them) or email.
	`every` also finds one marked Do Not Contact."""
	open_ones = "" if every else "and status != 'Do Not Contact'"
	tail = f"%{phone[-9:]}"
	digits = "regexp_replace(ifnull({0}, ''), '[^0-9]', '') like %s"
	known = frappe.db.sql(
		f"""select name from `tabLead` where company = %s {open_ones}
		and ({digits.format('mobile_no')} or {digits.format('phone')} or {digits.format('whatsapp_no')})
		order by modified desc limit 1""",
		(company, tail, tail, tail),
	)
	if not known and email:
		known = frappe.db.sql(
			f"select name from `tabLead` where company = %s {open_ones} and email_id = %s order by modified desc limit 1",
			(company, email),
		)
	return known[0][0] if known else None


def _lead(name, phone, email, unit, owner, sample):
	"""(the lead with that number or email in this company or a new one, whether it is new).
	The guest is never told which."""
	known = known_lead(phone, email, unit.company)
	return (known, False) if known else (new_lead(name, phone, email, unit, owner, sample), True)


def new_lead(name, phone, email, unit, owner, sample, **more):
	# ERPNext keeps an email address to one lead on the whole site: a second lead goes without it
	if email and frappe.db.exists("Lead", {"email_id": email}):
		email = None
	try:
		lead = frappe.get_doc({
			"doctype": "Lead", "first_name": name, "mobile_no": f"+{phone}", "email_id": email or None, "company": unit.company,
			# a sample home's type goes with the sample data, and a lead must not hold it back
			"prime_project": unit.project, "prime_unit_interest": None if sample else unit.unit_type, "lead_owner": owner, **more,
		}).insert(ignore_permissions=True)
		if not owner:  # ERPNext would write down the visitor as the one who looks after it
			lead.db_set("lead_owner", None, update_modified=False)
		return lead.name
	except frappe.ValidationError:
		# what went wrong may name other people's records: it is for the log, not for the guest
		frappe.log_error(title="A visit request could not make its lead")
		frappe.clear_messages()
		frappe.throw(_("We could not take your request here. Please call us and we will arrange your visit."))


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=30, seconds=60 * 60)
def ask_visit(token=None, day=None, time=None, name=None, phone=None, note=None, n=0, all_homes=0):
	"""A buyer asks to come and see. It waits as a Requested visit until the sales team confirms it."""
	link = _link(token)
	unit = _unit(link, n) if link and not link.family else None
	if not unit or not unit.project:
		return {"open": False}
	if unit.status in GONE:
		frappe.throw(_("This home is no longer available."))
	try:
		on = getdate(day) if isinstance(day, str) and day else None
	except Exception:
		on = None
	if not on or not getdate(add_days(nowdate(), 1)) <= on <= getdate(add_days(nowdate(), VISIT_DAYS)) or time not in VISIT_TIMES:
		frappe.throw(_("Choose a day from tomorrow on, and a time."))
	name = link.buyer_name or cstr(name).strip()[:100]
	if not name:
		frappe.throw(_("Give your name."))
	number = cstr(link.mobile).lstrip("+") or read_number(cstr(phone)[:30], unit.company)
	if not number:
		frappe.throw(_("Give a phone number we can call, like 077 123 4567."))
	owner = link.owner if link.owner and frappe.db.get_value("User", link.owner, "enabled") else None
	in_registry = unit.name in demo_names("Property Unit")
	sample = bool(unit.is_sample_data) or in_registry
	words = cstr(note).strip()[:500]
	if cint(all_homes) and len(link.homes) > 1:
		words = "\n".join(filter(None, [_("Wants to see all of these: {0}").format(", ".join(link.homes)), words]))

	# Asking again moves the same request, it does not make another.
	before, lead, new_lead = None, None, False
	if link.name:
		# a private link has one visit ahead of it, whoever's number is typed and whether or not
		# it was confirmed meanwhile: a confirmed one that is moved waits to be confirmed again
		before = frappe.db.get_value(
			"Site Visit", {"buyer_link": link.name, "status": ["in", ["Requested", "Scheduled"]], "scheduled_on": [">=", nowdate()]},
			["name", "lead"], as_dict=True, order_by="creation desc",
		)
		lead = before.lead if before else None
	if not lead:
		lead, new_lead = _lead(name, number, link.email, unit, owner, sample)
	if not link.name:
		# From a printed code anybody can type anybody's number: only a request that also came from
		# the code is moved, never one a buyer made on their own private page.
		waiting = {"status": "Requested", "property_unit": unit.name, "buyer_link": ["is", "not set"]}
		before = frappe.db.get_value("Site Visit", {**waiting, "lead": lead}, ["name", "lead"], as_dict=True)
		if not before and frappe.db.count("Site Visit", waiting) >= MAX_WAITING:
			frappe.throw(_("Many people have asked to see this home. Please call us and we will arrange your visit."))
	if before:
		visit = frappe.get_doc("Site Visit", before.name)
	else:
		visit = frappe.new_doc("Site Visit")
		visit.update({
			"lead": lead, "buyer_link": link.name or None, "is_sample_data": 1 if sample else 0,
			"conducted_by": frappe.db.get_value("Sales Agent", {"user": owner}) if owner else None,
		})
	visit.update({
		"property_unit": unit.name, "project": unit.project, "scheduled_on": f"{on} {time}:00", "status": "Requested", "request_note": words,
	})
	visit.save(ignore_permissions=True)
	if in_registry:
		# asked for on a sample home: it is sample data too, and goes when that goes
		if new_lead:
			demo_registry.add("Lead", lead)
		if not before:
			demo_registry.add("Site Visit", visit.name)
	return {"open": True, "visit": {"scheduled_on": visit.scheduled_on, "status": visit.status}}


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
		what = unit.unit_code if len(link.homes) == 1 else _("{0} homes").format(len(link.homes))
		out["share_title"] = f"{what}, {project}" if project else what
		out["share_text"] = (
			_("Walk through it, and say what you think.") if link.family else _("Walk through it, prepared for you by {0}.").format(business_name() or unit.company)
		)
		cover = next((m["url"] for m in _shown(link, unit, "")[0] if m["view_type"] == "Photo"), "")
		if cover.startswith("/files/"):
			out["share_image"] = frappe.utils.get_url(cover)
	return out
