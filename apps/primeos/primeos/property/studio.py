"""Studio: the presentation view a salesperson shows a client.

Project -> building -> floor -> apartment -> a walk through its rooms. Every number is read from
the live inventory (Property Unit, Unit Type) and every picture, plan, panorama, 360° view, film and
3D model is a file somebody uploaded against the Project or the Unit Type (their `plan_documents`
rows marked "include in client view"). Nothing is estimated here. Two things are flagged so the
screen can say so: inventory entered as placeholder figures (`is_sample_data`, shown as "Sample
data") and AI-generated impressions (`ai_generated`, shown as "Concept").

Who may see it: anyone who may read the property inventory (Property Unit), within the companies
they are allowed. Sales staff cannot read ERPNext's Project doctype, and private files attached to
a Project follow that rule, so Studio media is served by `media_file` below, which applies the
Studio rule instead and only ever serves a file that is attached to the record the row sits on.

Who may change it: whoever may edit the Project (project-level media) or the Unit Type
(apartment media and the tour's hotspots). Frappe's own write check decides; nothing is relaxed.
"""

import json
import math
import re

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, nowdate

from primeos.construction.timeline import timeline, timelines
from primeos.prime_os.access import company_scope, company_sql
from primeos.prime_os.payment_plan_utils import resolve_installment_due_date, split_total
from primeos.property import hidden

VIEW_TYPES = ("Plan", "Photo", "Panorama", "360 Tour", "Video", "3D Model", "Cutaway", "Fly-in", "Floor Cutaway", "Site Map")
# What each kind of parent may carry. A walk-through (360° rooms), the cutaway of the home (the
# roof lifted off, with a pin on each room) and the fly-in film that lands on it belong to an
# apartment type; a floor cutaway (a whole floor from above, a pin on each home) and a site map (the
# grounds from above, a numbered mark on each amenity) to the project.
PARENT_VIEW_TYPES = {
	"Project": ("Plan", "Photo", "Panorama", "Video", "3D Model", "Floor Cutaway", "Site Map"),
	"Unit Type": tuple(v for v in VIEW_TYPES if v not in ("Floor Cutaway", "Site Map")),
}
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")
EXTENSIONS = {
	"Plan": IMAGE_EXTENSIONS + (".pdf",),
	"Photo": IMAGE_EXTENSIONS,
	"Panorama": IMAGE_EXTENSIONS,  # a wide still (a 180° view), panned left and right on screen
	"360 Tour": IMAGE_EXTENSIONS,
	"Video": (".mp4", ".webm"),
	"3D Model": (".glb",),
	"Cutaway": IMAGE_EXTENSIONS,
	"Fly-in": (".mp4", ".webm"),
	"Floor Cutaway": IMAGE_EXTENSIONS,
	"Site Map": IMAGE_EXTENSIONS,
}
# Pictures that may carry the same view at night, for the day and night slider.
NIGHT_VIEW_TYPES = ("Cutaway", "Floor Cutaway")
# Floor layouts and floor cutaways say which floors they show.
FLOOR_VIEW_TYPES = ("Plan", "Floor Cutaway")
# The most homes one floor cutaway can pin.
MAX_HOME_PINS = 50
MAX_HOTSPOTS = 20
# A cutaway pin opens one of these views of the same apartment type.
PIN_TARGET_TYPES = ("Photo", "Panorama", "360 Tour", "Video")
FLOOR_PATTERN = re.compile(r"^-?\d{1,3}$")


# ---- floors -----------------------------------------------------------------------------------
# Frappe's Int columns cannot be empty, and 0 is a real floor (ground), so a unit's floor is kept
# as text: "" means "not placed in the building" (a house, a plot, or simply not entered yet).

def parse_floor(value):
	"""'21' -> 21, '0' -> 0, '' / None / anything that is not a whole number -> None."""
	text = str(value).strip() if value is not None else ""
	return int(text) if FLOOR_PATTERN.match(text) else None


def clean_floor(value, label=None):
	"""Normalise a floor entered by a person, or refuse it. Returns '' when left empty."""
	text = str(value).strip() if value is not None else ""
	if not text:
		return ""
	if not FLOOR_PATTERN.match(text):
		frappe.throw(_(
			"{0} must be a whole number: 21 for the 21st floor, 0 for the ground floor, -1 for a basement."
		).format(label or _("Floor")))
	return str(int(text))


def parse_floors(value):
	"""A plan row's floors: '21' -> (21, 21), '5-20' -> (5, 20), anything else -> (None, None)."""
	text = (value or "").strip()
	match = re.match(r"^(-?\d{1,3})(?:\s*(?:-|to)\s*(-?\d{1,3}))?$", text)
	if not match:
		return None, None
	low = int(match.group(1))
	high = int(match.group(2)) if match.group(2) is not None else low
	return (low, high) if low <= high else (None, None)


# ---- access -----------------------------------------------------------------------------------

def _require_inventory_access():
	if not frappe.has_permission("Property Unit", "read"):
		frappe.throw(_("You do not have access to the property inventory."), frappe.PermissionError)


def _studio_project(project):
	"""The project's basic fields, after checking the caller may see its inventory."""
	_require_inventory_access()
	row = frappe.db.get_value(
		"Project", project, ["name", "project_name", "company", "status"], as_dict=True
	) if project else None
	if not row:
		frappe.throw(_("Project {0} was not found.").format(project), frappe.DoesNotExistError)
	company_scope(row.company)  # PermissionError when the company is not one of the caller's
	return row


def _parent_project(parent_doctype, parent):
	if parent_doctype == "Project":
		return parent
	if parent_doctype == "Unit Type":
		return frappe.db.get_value("Unit Type", parent, "project")
	frappe.throw(_("Studio media belongs to a Project or a Unit Type."))


def _media_url(parent_doctype, parent, row, night=False):
	"""Public files and links are used as they are; private files go through media_file."""
	attachment = (row.night_attachment if night else row.attachment) or ""
	if not attachment.startswith("/private/"):
		return attachment
	params = [("parent_doctype", parent_doctype), ("parent", parent), ("row", row.name)]
	if night:
		params.append(("night", "1"))
	return "/api/method/primeos.property.studio.media_file?" + frappe.utils.cstr(
		"&".join(f"{key}={frappe.utils.quote(value)}" for key, value in params)
	)


def _media_rows(parent_doctype, parents):
	"""Client-view media rows for the given parents, as {parent: [row, ...]} in the order set."""
	out = {parent: [] for parent in parents}
	if not parents:
		return out
	rows = frappe.get_all(
		"Plan Document",
		filters={
			"parenttype": parent_doctype, "parentfield": "plan_documents",
			"parent": ["in", list(parents)], "include_in_client_view": 1,
		},
		fields=[
			"name", "parent", "title", "attachment", "night_attachment", "chapter", "view_type", "floors",
			"hotspots", "ai_generated", "idx",
		],
		order_by="parent asc, idx asc",
	)
	for row in rows:
		view_type = row.view_type if row.view_type in VIEW_TYPES else "Plan"
		floor_from, floor_to = parse_floors(row.floors)
		entry = {
			"row": row.name,
			"title": row.title,
			"url": _media_url(parent_doctype, row.parent, row),
			"view_type": view_type,
			"floor_from": floor_from,
			"floor_to": floor_to,
			"ai_generated": bool(row.ai_generated),
		}
		if view_type in ("360 Tour", "Cutaway", "Floor Cutaway", "Site Map"):
			entry["hotspots"] = _read_hotspots(row.hotspots)
		# a project's wide picture is what is around the building: its marks name the sides
		if parent_doctype == "Project" and view_type == "Panorama":
			entry["hotspots"] = _read_hotspots(row.hotspots)
		if view_type in NIGHT_VIEW_TYPES and row.night_attachment:
			entry["night_url"] = _media_url(parent_doctype, row.parent, row, night=True)
		if parent_doctype == "Project" and view_type == "Photo" and (row.chapter or "").strip():
			entry["chapter"] = row.chapter.strip()
		if parent_doctype == "Project" and view_type == "Photo":
			areas = [a for a in _read_hotspots(row.hotspots) if isinstance(a, dict) and a.get("points")]
			if areas:
				entry["floor_areas"] = areas
		out[row.parent].append(entry)
	return out


def _read_hotspots(raw):
	try:
		spots = json.loads(raw) if raw else []
	except ValueError:
		return []
	return spots if isinstance(spots, list) else []


# ---- reading ----------------------------------------------------------------------------------

@frappe.whitelist()
def projects(company=None):
	"""Projects that have inventory in the caller's companies, with live unit counts.

	A project with no units yet is listed too for people who may read projects, so whoever is
	setting it up can see it is there and what is missing."""
	_require_inventory_access()
	scope = company_scope(company)
	clause, params = company_sql(scope, "company")

	counts = {}
	samples = {}
	demo_sales = set()
	for row in frappe.db.sql(
		f"""select project, status, count(*) as n, sum(is_sample_data) as sample, sum(status_is_demo) as demo from `tabProperty Unit`
			where company not like '_Test%%' {clause} group by project, status""",
		params, as_dict=True,
	):
		counts.setdefault(row.project, {})[row.status] = row.n
		samples[row.project] = samples.get(row.project, 0) + cint(row.sample)
		if cint(row.demo):
			demo_sales.add(row.project)
	# two towers of 23 floors are a building of 23 floors: the tallest tower counts
	floors = {}
	for name, count in frappe.db.sql(
		f"""select project, count(distinct floor_no) from `tabProperty Unit`
			where company not like '_Test%%' and ifnull(floor_no, '') != '' {clause} group by project, ifnull(tower, '')""",
		params,
	):
		floors[name] = max(floors.get(name, 0), count)

	names = set(counts) - set(hidden.names())
	# one without homes yet, for those who follow projects and those who enter its homes
	if frappe.has_permission("Project", "read") or frappe.has_permission("Property Unit", "create"):
		filters = [["status", "!=", "Cancelled"], ["company", "not like", "_Test%"]]
		if scope is not None:
			filters.append(["company", "in", scope])
		names.update(frappe.get_list("Project", filters=filters, pluck="name", limit_page_length=500))
	if not names:
		return []

	covers = {}
	for parent, rows in _media_rows("Project", sorted(names)).items():
		photo = next((row for row in rows if row["view_type"] == "Photo"), None)
		if photo:
			covers[parent] = photo

	progress = timelines(sorted(names))
	out = []
	for row in frappe.get_all(
		"Project", filters={"name": ["in", sorted(names)]},
		fields=["name", "project_name", "company", "status"], order_by="project_name asc",
	):
		if row.status == "Cancelled":
			continue
		by_status = counts.get(row.name, {})
		out.append({
			"name": row.name,
			"project_name": row.project_name,
			"company": row.company,
			"status": row.status,
			"cover": (covers.get(row.name) or {}).get("url"),
			"cover_ai": bool((covers.get(row.name) or {}).get("ai_generated")),
			# every unit in the project is sample data, so its numbers are not real inventory
			"sample": bool(by_status) and samples.get(row.name, 0) == sum(by_status.values()),
			"demo_sales": row.name in demo_sales,
			"total": sum(by_status.values()),
			"available": by_status.get("Available", 0),
			"reserved": by_status.get("Reserved", 0),
			"sold": by_status.get("Sold", 0) + by_status.get("Handed Over", 0),
			"floors": cint(floors.get(row.name)),
			"built": progress[row.name]["percent_complete"],
			"built_is_sample": progress[row.name]["is_sample_data"],
		})
	return out


@frappe.whitelist()
def building(project):
	"""Everything the Studio shows for one project: its units, their types and the uploaded media."""
	proj = _studio_project(project)

	units = frappe.get_all(
		"Property Unit",
		filters={"project": proj.name, "company": proj.company},
		fields=[
			"name", "unit_code", "tower", "floor_no", "unit_type", "size_sqft", "status", "list_price",
			"view", "position", "is_sample_data", "price_is_demo", "status_is_demo",
		],
		order_by="unit_code asc",
		limit_page_length=0,
	)
	plate = read_plate(proj.name)
	for unit in units:
		unit.floor_no = parse_floor(unit.floor_no)
		unit.tower = (unit.tower or "").strip()
		unit.view = (unit.view or "").strip() or None
		unit.position = (unit.position or "").strip() or None
		unit.size_sqft = flt(unit.size_sqft) or None
		unit.list_price = flt(unit.list_price) or None
		unit.is_sample_data = bool(unit.is_sample_data)
		unit.price_is_demo = bool(unit.price_is_demo)
		unit.status_is_demo = bool(unit.status_is_demo)
		unit.looks = looks_of(plate, unit.position, unit.floor_no)
		unit.outlook = unit.looks[0] if unit.looks else None
		unit.sights = sights_of(plate, unit.position, unit.floor_no)

	types = frappe.get_all(
		"Unit Type", filters={"project": proj.name},
		fields=[
			"name", "type_name", "kind", "bedrooms", "bathrooms", "storeys", "features", "size_sqft",
			"residence_class", "customisable", "is_sample_data",
		],
		order_by="type_name asc",
	)
	type_media = _media_rows("Unit Type", [t.name for t in types])
	unit_types = {
		t.name: {
			"name": t.name, "type_name": t.type_name, "kind": t.kind,
			"bedrooms": cint(t.bedrooms) or None, "size_sqft": flt(t.size_sqft) or None,
			"bathrooms": cint(t.bathrooms) or None, "storeys": storeys_of(t), "features": features_of(t),
			"residence_class": t.residence_class or None,
			"customisable": bool(t.customisable),
			"is_sample_data": bool(t.is_sample_data),
			"media": type_media[t.name],
		}
		for t in types
	}

	currency = frappe.db.get_value("Company", proj.company, "default_currency")
	return {
		"project": {
			"name": proj.name,
			"project_name": proj.project_name,
			"company": proj.company,
			"status": proj.status,
			"currency": currency,
			"usd_rate": _usd_rate(currency),
			"rates": display_rates(currency),
			"sun": read_sun(proj.name),
			"plate": plate,
			"profile": read_profile(proj.name),
		},
		"can_manage": {
			"project": bool(frappe.has_permission("Project", "write", doc=proj.name)),
			"unit_type": bool(frappe.has_permission("Unit Type", "write")),
			"unit": bool(frappe.has_permission("Property Unit", "write")),
			"profile": bool(frappe.has_permission("Project Profile", "write")),
		},
		"media": _media_rows("Project", [proj.name])[proj.name],
		# how far the building has got, so a buyer sees the progress without Construction access
		"timeline": timeline(proj.name),
		"unit_types": unit_types,
		"units": units,
	}


# ---- what a home and its building are ------------------------------------------------------------

def storeys_of(kind):
	"""How many levels a home of this type rises through."""
	return cint(kind.get("storeys")) or (2 if kind.get("residence_class") == "Duplex" else 1)


def features_of(kind):
	return [line.strip() for line in (kind.get("features") or "").splitlines() if line.strip()]


def read_plate(project):
	"""The outline of every home and of the building round them, as project_book keeps it; None for a
	project whose building is drawn from its inventory alone."""
	try:
		plate = json.loads(frappe.db.get_value("Project", project, "prime_plate") or "null")
	except ValueError:
		return None
	return plate if isinstance(plate, dict) and isinstance(plate.get("homes"), dict) and plate["homes"] else None


# where a mark on a picture of a home leads when it is not another picture: the view from this home
OUTLOOK = "outlook"
OUTLOOK_PIN = frappe._dict(name=OUTLOOK, title="The view", view_type="Panorama")


def looks_of(plate, position, floor):
	"""The pictures taken on this home's side of the building, the nearest to it first: their numbers in the
	plate's list. A floor counts for more than its height: what is seen changes more by going up than by
	going along."""
	views = ((plate or {}).get("look") or {}).get("views") or []
	home = plate["homes"].get(position or "") if views else None
	if not home or floor is None:
		return []
	x, y = (sum(p[i] for p in home["at"]) / len(home["at"]) for i in (0, 1))
	return [n for _far, n in sorted(
		(math.hypot(v["at"][0] - x, v["at"][1] - y) + abs(v["floor"] - floor) * 6, n)
		for n, v in enumerate(views) if v["faces"] == home.get("faces")
	)]


def outlook_of(plate, position, floor):
	"""Which picture shows what this home sees: its number in the plate's list, or None."""
	return next(iter(looks_of(plate, position, floor)), None)


def room_as_seen(plate, address, looks):
	"""A photograph of a room with this home's own side of the building behind the glass, where there is
	one: `looks` is what the home looks at, nearest first. Else the photograph as it is."""
	sides = (((plate or {}).get("look") or {}).get("rooms") or {}).get(address) or {}
	return next((sides[str(n)] for n in looks if str(n) in sides), address)


def sights_of(plate, position, floor):
	"""The photographic pictures of what is seen from this home's side of the building at its height, best
	first: their numbers in the plate's list. Unlike the views they are not taken from an exact spot."""
	sights = ((plate or {}).get("look") or {}).get("sights") or []
	home = plate["homes"].get(position or "") if sights else None
	if not home or floor is None:
		return []
	return [
		n for n, s in enumerate(sights)
		if home.get("faces") in s["faces"] and s["floors"][0] <= floor <= s["floors"][1]
	]


def plate_levels(position, floor, storeys):
	"""Where a home is on the outline, as [(floor, key)]: a home of several storeys may have another
	shape higher up, kept as "PH3@21"."""
	return [(floor + n, position if not n else f"{position}@{floor + n}") for n in range(max(1, storeys))]


PROFILE_TEXTS = ("tagline", "developer", "address", "phone", "website", "about", "location", "picture_note")
PROFILE_PARTS = ("Facts", "Team", "Amenities", "Specification")
MAX_PROFILE_LINES = 200


def read_profile(project):
	"""What is said about the project to its buyers; None until somebody has written it."""
	row = frappe.db.get_value("Project Profile", {"project": project}, ["name", *PROFILE_TEXTS], as_dict=True) if project else None
	if not row:
		return None
	lines = frappe.get_all(
		"Project Profile Line", filters={"parenttype": "Project Profile", "parent": row.name},
		fields=["part", "section", "title", "detail"], order_by="idx asc", limit_page_length=0,
	)
	return {field: row[field] or "" for field in PROFILE_TEXTS} | {
		"lines": [{k: line[k] or "" for k in ("part", "section", "title", "detail")} for line in lines]
	}


@frappe.whitelist(methods=["POST"])
def save_profile(project, texts, lines):
	"""Write what buyers read about the project. For whoever may edit its profile."""
	proj = _studio_project(project)
	texts, lines = frappe.parse_json(texts), frappe.parse_json(lines)
	if not isinstance(texts, dict) or not isinstance(lines, list):
		frappe.throw(_("The project's details could not be read. Reload the page and try again."))
	if len(lines) > MAX_PROFILE_LINES:
		frappe.throw(_("There is room for {0} lines, and these are {1}.").format(MAX_PROFILE_LINES, len(lines)))
	name = frappe.db.get_value("Project Profile", {"project": proj.name})
	doc = frappe.get_doc("Project Profile", name) if name else frappe.new_doc("Project Profile", project=proj.name)
	doc.check_permission("write" if name else "create")
	for field in PROFILE_TEXTS:
		if field in texts:
			doc.set(field, frappe.utils.cstr(texts[field]).strip())
	doc.set("lines", [])
	for line in lines:
		if not isinstance(line, dict) or line.get("part") not in PROFILE_PARTS:
			frappe.throw(_("Each line belongs to one of: {0}.").format(", ".join(PROFILE_PARTS)))
		title = frappe.utils.cstr(line.get("title")).strip()
		rest = {k: frappe.utils.cstr(line.get(k)).strip() for k in ("section", "detail")}
		if title:
			doc.append("lines", {"part": line["part"], "title": title} | rest)
		elif rest["detail"]:
			frappe.throw(_("{0}: the line \"{1}\" needs its middle box filled in.").format(_(line["part"]), rest["detail"][:80]))
	doc.save()
	return read_profile(proj.name)


# Currencies a buyer can switch Studio prices into, besides the project's own.
DISPLAY_CURRENCIES = ("USD", "INR", "CAD", "NZD", "AUD")


def _latest(from_currency, to_currency, on=None):
	return frappe.db.get_value(
		"Currency Exchange",
		{"from_currency": from_currency, "to_currency": to_currency, "date": ["<=", on or nowdate()]},
		["exchange_rate", "date"], order_by="date desc, modified desc", as_dict=True,
	)


def _rate_into(currency, base, on=None):
	"""What one unit of `currency` is worth in `base`, from the latest rate recorded by a day (today), with its date.

	Only a rate somebody (or the daily sync) recorded in Currency Exchange is used, dated today or
	earlier: the direct pair first, else the reverse pair turned over. Nothing is looked up or
	guessed; with neither recorded the answer is None."""
	if not currency or not base or currency == base:
		return None
	direct, reverse = _latest(currency, base, on), _latest(base, currency, on)
	candidates = []
	if direct and flt(direct.exchange_rate) > 0:
		candidates.append((direct.date, 1, flt(direct.exchange_rate)))
	if reverse and flt(reverse.exchange_rate) > 0:
		candidates.append((reverse.date, 0, 1 / flt(reverse.exchange_rate)))
	if not candidates:
		return None
	date, _, rate = max(candidates, key=lambda c: (str(c[0]), c[1]))  # newest; direct wins a tie
	return {"rate": rate, "date": str(date)}


def _usd_rate(currency):
	"""The latest recorded rate for one US dollar in this currency, with its date, or None."""
	return _rate_into("USD", currency)


def display_rates(base):
	"""For each currency a buyer may view prices in: its recorded rate into `base`, or None."""
	return [
		{"currency": c, **(_rate_into(c, base) or {"rate": None, "date": None})}
		for c in DISPLAY_CURRENCIES if c != base
	]


@frappe.whitelist(methods=["GET"])
def media_file(parent_doctype, parent, row, night=None):
	"""Send one private Studio file to someone who may see that project's inventory.

	Only a client-view row of that record, and only a file that is attached to that same record:
	a row pointed at some other private file serves nothing."""
	_studio_project(_parent_project(parent_doctype, parent))
	return send_media(parent_doctype, parent, row, night)


def send_media(parent_doctype, parent, row, night=None):
	"""The file itself. Whoever calls this has already settled that it may be seen."""
	attachment = frappe.db.get_value(
		"Plan Document",
		{"name": row, "parenttype": parent_doctype, "parent": parent, "include_in_client_view": 1},
		"night_attachment" if cint(night) else "attachment",
	)
	if (
		not attachment or not attachment.startswith("/private/files/") or ".." in attachment
		or not frappe.db.exists("File", {
			"file_url": attachment, "attached_to_doctype": parent_doctype, "attached_to_name": parent,
		})
	):
		frappe.throw(_("This file is not available."), frappe.PermissionError)

	from frappe.utils.response import send_private_file

	return send_private_file(attachment.split("/private", 1)[1])


# ---- changing media ---------------------------------------------------------------------------

def _editable_parent(parent_doctype, parent):
	if parent_doctype not in PARENT_VIEW_TYPES:
		frappe.throw(_("Studio media belongs to a Project or a Unit Type."))
	doc = frappe.get_doc(parent_doctype, parent)
	doc.check_permission("write")
	return doc


@frappe.whitelist(methods=["POST"])
def add_media(
	parent_doctype, parent, title, view_type, attachment, floor_from=None, floor_to=None, ai_generated=0,
	chapter=None,
):
	"""Add an uploaded plan, photo, panorama, 360° view, film or 3D model to a Project or Unit Type.

	`ai_generated` marks an AI-made impression, which the Studio labels "Concept"."""
	doc = _editable_parent(parent_doctype, parent)
	title = (title or "").strip()
	if not title:
		frappe.throw(_("Give this a title, such as Living room or Level 21 plan."))
	if view_type not in PARENT_VIEW_TYPES[parent_doctype]:
		frappe.throw(_("{0} cannot be added to a {1}.").format(view_type, _(parent_doctype)))

	attachment = _own_file(parent_doctype, parent, attachment, view_type)

	floors = ""
	if parent_doctype == "Project" and view_type in FLOOR_VIEW_TYPES:
		low, high = clean_floor(floor_from, _("From floor")), clean_floor(floor_to, _("To floor"))
		if high and not low:
			frappe.throw(_("Enter the first floor this plan covers."))
		if low and high and int(high) < int(low):
			frappe.throw(_("To floor cannot be below From floor."))
		if view_type == "Floor Cutaway" and not low:
			frappe.throw(_("Enter the floors this floor cutaway shows."))
		floors = low if (not high or high == low) else f"{low}-{high}"

	chapter = (chapter or "").strip()[:40] if parent_doctype == "Project" and view_type == "Photo" else ""
	row = doc.append("plan_documents", {
		"title": title, "attachment": attachment, "include_in_client_view": 1,
		"view_type": view_type, "floors": floors, "ai_generated": 1 if cint(ai_generated) else 0,
		"chapter": chapter,
	})
	doc.save()
	return row.name


def _own_file(parent_doctype, parent, attachment, view_type):
	"""The file must be one uploaded against this very record, so a row can never be used to reach
	somebody else's private file through media_file."""
	attachment = (attachment or "").strip()
	if not attachment or not frappe.db.exists("File", {
		"file_url": attachment, "attached_to_doctype": parent_doctype, "attached_to_name": parent,
	}):
		frappe.throw(_("Upload the file here first."))
	if not attachment.lower().endswith(EXTENSIONS[view_type]):
		frappe.throw(_("A {0} must be one of: {1}.").format(
			_(view_type), ", ".join(ext.lstrip(".").upper() for ext in EXTENSIONS[view_type])
		))
	return attachment


@frappe.whitelist(methods=["POST"])
def set_night_view(parent_doctype, parent, row, attachment=None):
	"""Give a cutaway or floor cutaway the same picture at night (or, with no file, take it away)."""
	doc = _editable_parent(parent_doctype, parent)
	target = next((r for r in doc.plan_documents if r.name == row), None)
	if target is None or target.view_type not in NIGHT_VIEW_TYPES:
		frappe.throw(_("Only a cutaway or a floor cutaway has a night view."))
	target.night_attachment = _own_file(parent_doctype, parent, attachment, target.view_type) if attachment else ""
	doc.save()
	return target.night_attachment


def _pin_list(pins):
	"""Pins as sent: a JSON list (or the list itself); anything unreadable is refused plainly."""
	try:
		return frappe.parse_json(pins) or []
	except ValueError:
		frappe.throw(_("Those pins could not be read."))


@frappe.whitelist(methods=["POST"])
def save_home_pins(project, row, pins):
	"""Replace the home pins on one floor cutaway of a Project.

	A pin sits at a point of the picture (x, y as a percentage across and down) and stands for the
	home in that place on the floor: `position` 1 is the first home of the floor in natural unit-code order (A-102 before A-1001),
	2 the next, and so on. The same picture serves every floor and wing it covers, so the pin shows
	whichever home is in that place on the floor being looked at, with its live status."""
	doc = _editable_parent("Project", project)
	target = next((r for r in doc.plan_documents if r.name == row), None)
	if target is None or target.view_type != "Floor Cutaway":
		frappe.throw(_("That floor cutaway is no longer there. Reload and try again."))
	pins = _pin_list(pins)
	if not isinstance(pins, list) or len(pins) > MAX_HOME_PINS:
		frappe.throw(_("A floor cutaway can hold up to {0} home pins.").format(MAX_HOME_PINS))
	clean, seen = [], set()
	for pin in pins:
		if not isinstance(pin, dict):
			frappe.throw(_("That home pin could not be read."))
		raw = pin.get("position")
		try:
			x, y, position = float(pin.get("x")), float(pin.get("y")), float(raw)
		except (TypeError, ValueError):
			frappe.throw(_("That home pin could not be read."))
		if isinstance(raw, bool) or position != int(position):
			frappe.throw(_("That home pin could not be read."))
		position = int(position)
		if not (0 <= x <= 100 and 0 <= y <= 100):
			frappe.throw(_("That home pin is outside the picture."))
		if not 1 <= position <= MAX_HOME_PINS or position in seen:
			frappe.throw(_("Each home on the floor gets one pin."))
		seen.add(position)
		clean.append({"x": round(x, 2), "y": round(y, 2), "position": position})
	clean.sort(key=lambda p: p["position"])
	target.hotspots = json.dumps(clean)
	doc.save()
	return clean


MAX_SIDES = 8


@frappe.whitelist(methods=["POST"])
def save_sides(project, row, sides):
	"""Name the sides of a project's surroundings: its wide picture of what is around the building,
	whose two ends meet, shown behind the building and behind an open floor.

	A side is a point across the picture (x, as a percentage), its name (the skyline, the marina)
	and, when homes look out that way, their view exactly as the inventory writes it, so choosing
	one of those homes turns the picture to it."""
	doc = _editable_parent("Project", project)
	target = next((r for r in doc.plan_documents if r.name == row), None)
	if target is None or target.view_type != "Panorama":
		frappe.throw(_("That picture is no longer there. Reload and try again."))
	sides = _pin_list(sides)
	if not isinstance(sides, list) or len(sides) > MAX_SIDES:
		frappe.throw(_("The surroundings can have up to {0} named sides.").format(MAX_SIDES))
	clean = []
	for side in sides:
		if not isinstance(side, dict):
			frappe.throw(_("That side could not be read."))
		try:
			x = float(side.get("x"))
		except (TypeError, ValueError):
			frappe.throw(_("That side could not be read."))
		label = str(side.get("label") or "").strip()[:60]
		if not 0 <= x <= 100:
			frappe.throw(_("That side is outside the picture."))
		if not label:
			frappe.throw(_("Give each side a name."))
		clean.append({"x": round(x, 2), "label": label, "view": str(side.get("view") or "").strip()[:60]})
	target.hotspots = json.dumps(clean) if clean else ""
	doc.save()
	return clean


# ---- sunlight ---------------------------------------------------------------------------------

def _between(value, low, high):
	try:
		number = float(value)
	except (TypeError, ValueError):
		return None
	return number if low <= number <= high else None


def _zone(name):
	import pytz

	return name if isinstance(name, str) and name in pytz.all_timezones_set else None


def _fits(zone, longitude):
	"""Whether a place can keep that clock. The sun moves 15 degrees an hour; even the widest zones
	lie within some 50 degrees of their own hour."""
	from datetime import datetime

	import pytz

	hours = pytz.timezone(zone).utcoffset(datetime(2026, 1, 1)).total_seconds() / 3600
	return abs((longitude - hours * 15 + 180) % 360 - 180) <= 52


def read_sun(project):
	"""Where the project stands and which way the homes with each view look, in degrees from north
	through east; None until somebody has set it. Nothing here is guessed from a picture."""
	try:
		kept = json.loads(frappe.db.get_value("Project", project, "prime_sunlight") or "{}")
	except ValueError:
		return None
	if not isinstance(kept, dict):
		return None
	latitude, longitude = _between(kept.get("latitude"), -66, 66), _between(kept.get("longitude"), -180, 180)
	faces = kept.get("faces") if isinstance(kept.get("faces"), dict) else {}
	faces = {view: at for view, at in ((v, _between(a, 0, 359.99)) for v, a in faces.items()) if at is not None}
	if latitude is None or longitude is None or not faces:
		return None
	return {"latitude": latitude, "longitude": longitude, "time_zone": _zone(kept.get("time_zone")) or frappe.utils.get_system_timezone(), "faces": faces}


@frappe.whitelist()
def sun_place(project):
	"""A first suggestion of where the project stands, for whoever sets it: the main city of the
	system's time zone, by name, so it is plain when that is not the project's own city."""
	_editable_parent("Project", project)
	import pytz

	zone = frappe.utils.get_system_timezone()
	with pytz.open_resource("zone.tab") as f:
		for line in f.read().decode().splitlines():
			cells = line.split("\t")
			if not line.startswith("#") and len(cells) > 2 and cells[2] == zone:
				found = re.match(r"([+-])(\d{2})(\d{2})(\d{2})?([+-])(\d{3})(\d{2})(\d{2})?$", cells[1])
				if found:
					a, d, m, s, b, dd, mm, ss = found.groups()
					at = lambda sign, *p: round((1 if sign == "+" else -1) * (cint(p[0]) + cint(p[1]) / 60 + cint(p[2]) / 3600), 3)  # noqa: E731
					return {"city": zone.split("/")[-1].replace("_", " "), "latitude": at(a, d, m, s), "longitude": at(b, dd, mm, ss), "time_zone": zone}
	return {"city": "", "latitude": None, "longitude": None, "time_zone": zone}


@frappe.whitelist(methods=["POST"])
def save_sun(project, latitude, longitude, faces, time_zone=None):
	"""Set where the project stands, whose clock it keeps and, for each view its homes have, the compass direction."""
	doc = _editable_parent("Project", project)
	latitude, longitude = _between(latitude, -66, 66), _between(longitude, -180, 180)
	if latitude is None or longitude is None:
		frappe.throw(_("Give the latitude and longitude of the project, like 6.93 and 79.85."))
	zone = _zone(time_zone or frappe.utils.get_system_timezone())
	if not zone:
		frappe.throw(_("Choose the time zone of the project, like Asia/Colombo."))
	if not _fits(zone, longitude):
		frappe.throw(_("That place does not keep the time of {0}. Check the longitude and the time zone.").format(zone))
	try:
		faces = json.loads(faces) if isinstance(faces, str) else faces
	except ValueError:
		faces = None
	views = {(v or "").strip() for v in frappe.get_all("Property Unit", filters={"project": doc.name}, pluck="view", distinct=True)} - {""}
	if not isinstance(faces, dict) or not faces or not set(faces) <= views or any(_between(a, 0, 359.99) is None for a in faces.values()):
		frappe.throw(_("Choose which way each view looks."))
	doc.prime_sunlight = json.dumps({"latitude": latitude, "longitude": longitude, "time_zone": zone, "faces": {v: float(a) for v, a in faces.items()}})
	doc.save()
	return read_sun(doc.name)


MAX_FLOOR_AREAS = 12


@frappe.whitelist(methods=["POST"])
def save_floor_areas(project, row, areas):
	"""Mark, on a photo of the building, where its floors are, so a floor can be chosen by
	clicking the picture.

	An area is one face of a tower or wing as the photo shows it: its four corners (bottom left,
	bottom right, top right, top left; x and y as a percentage across and down the picture) and
	the floors that face holds, lowest at the bottom edge. The floors are spaced evenly between
	the bottom and top edges. An empty list takes the areas off the photo."""
	doc = _editable_parent("Project", project)
	target = next((r for r in doc.plan_documents if r.name == row), None)
	if target is None or target.view_type != "Photo":
		frappe.throw(_("That photo is no longer there. Reload and try again."))
	areas = _pin_list(areas)
	if not isinstance(areas, list) or len(areas) > MAX_FLOOR_AREAS:
		frappe.throw(_("A photo can hold up to {0} floor areas.").format(MAX_FLOOR_AREAS))
	clean = []
	for area in areas:
		if not isinstance(area, dict):
			frappe.throw(_("That floor area could not be read."))
		points = area.get("points")
		low, high = area.get("floor_from"), area.get("floor_to")
		try:
			if isinstance(low, bool) or isinstance(high, bool) or len(points) != 4:
				raise ValueError
			points = [[round(float(x), 2), round(float(y), 2)] for x, y in points]
			if float(low) != int(float(low)) or float(high) != int(float(high)):
				raise ValueError
			low, high = int(float(low)), int(float(high))
		except (TypeError, ValueError, OverflowError):
			frappe.throw(_("That floor area could not be read."))
		if not all(0 <= x <= 100 and 0 <= y <= 100 for x, y in points):
			frappe.throw(_("That floor area is outside the picture."))
		if not 0 <= low <= high <= 200:
			frappe.throw(_("Give the lowest and the highest floor the area shows."))
		clean.append({
			"tower": str(area.get("tower") or "").strip()[:60], "floor_from": low, "floor_to": high, "points": points,
		})
	target.hotspots = json.dumps(clean) if clean else ""
	doc.save()
	return clean


@frappe.whitelist(methods=["POST"])
def remove_media(parent_doctype, parent, row):
	"""Take a media row off the record. The uploaded file itself stays attached to the record."""
	doc = _editable_parent(parent_doctype, parent)
	target = next((r for r in doc.plan_documents if r.name == row), None)
	if not target:
		frappe.throw(_("That item is no longer there. Reload and try again."))
	# Hotspots in other views that led here would lead nowhere; drop them with the view.
	for other in doc.plan_documents:
		spots = _read_hotspots(other.get("hotspots"))
		kept = [s for s in spots if s.get("target") != row]
		if len(kept) != len(spots):
			other.hotspots = json.dumps(kept)
	doc.remove(target)
	doc.save()


@frappe.whitelist(methods=["POST"])
def save_hotspots(unit_type, row, hotspots):
	"""Replace the doorways ("go to the balcony") on one 360° view of a Unit Type."""
	doc = _editable_parent("Unit Type", unit_type)
	tours = {r.name: r for r in doc.plan_documents if r.get("view_type") == "360 Tour"}
	if row not in tours:
		frappe.throw(_("That 360° view is no longer there. Reload and try again."))

	spots = frappe.parse_json(hotspots) or []
	if not isinstance(spots, list) or len(spots) > MAX_HOTSPOTS:
		frappe.throw(_("A view can hold up to {0} doorways.").format(MAX_HOTSPOTS))
	clean = []
	for spot in spots:
		if not isinstance(spot, dict):
			frappe.throw(_("That doorway could not be read."))
		target = spot.get("target")
		if target not in tours or target == row:
			frappe.throw(_("A doorway must lead to another 360° view of this apartment type."))
		try:
			yaw, pitch = float(spot.get("yaw")), float(spot.get("pitch"))
		except (TypeError, ValueError):
			frappe.throw(_("That doorway could not be read."))
		if not (-360 <= yaw <= 360 and -90 <= pitch <= 90):
			frappe.throw(_("That doorway is outside the picture."))
		label = str(spot.get("label") or "").strip()[:60] or tours[target].title
		clean.append({"yaw": round(yaw, 2), "pitch": round(pitch, 2), "label": label, "target": target})

	tours[row].hotspots = json.dumps(clean)
	doc.save()
	return clean


@frappe.whitelist(methods=["POST"])
def save_room_pins(unit_type, row, pins):
	"""Replace the room pins on one cutaway of a Unit Type.

	A pin sits at a point of the picture, given as a percentage across (x) and down (y), and opens
	a room photo, view, 360° view or film of the same apartment type."""
	doc = _editable_parent("Unit Type", unit_type)
	rows = {r.name: r for r in doc.plan_documents}
	if rows.get(row) is None or rows[row].get("view_type") != "Cutaway":
		frappe.throw(_("That cutaway is no longer there. Reload and try again."))

	pins = _pin_list(pins)
	if not isinstance(pins, list) or len(pins) > MAX_HOTSPOTS:
		frappe.throw(_("A cutaway can hold up to {0} room pins.").format(MAX_HOTSPOTS))
	look = (read_plate(doc.project) or {}).get("look") or {}
	outlook = look.get("views") or look.get("sights")
	clean = []
	for pin in pins:
		if not isinstance(pin, dict):
			frappe.throw(_("That room pin could not be read."))
		target = OUTLOOK_PIN if pin.get("target") == OUTLOOK and outlook else rows.get(pin.get("target"))
		if target is None or target.get("view_type") not in PIN_TARGET_TYPES:
			frappe.throw(_("A room pin must open a photo, view, 360° view or film of this apartment type."))
		try:
			x, y = float(pin.get("x")), float(pin.get("y"))
		except (TypeError, ValueError):
			frappe.throw(_("That room pin could not be read."))
		if not (0 <= x <= 100 and 0 <= y <= 100):
			frappe.throw(_("That room pin is outside the picture."))
		label = str(pin.get("label") or "").strip()[:60] or target.title
		clean.append({"x": round(x, 2), "y": round(y, 2), "label": label, "target": target.name})

	rows[row].hotspots = json.dumps(clean)
	doc.save()
	return clean


# ---- selling from the picture ------------------------------------------------------------------
MAX_HOLD_DAYS = 60


def _home_for_sale(property_unit):
	unit = frappe.get_doc("Property Unit", property_unit)
	unit.check_permission("read")
	company_scope(unit.company)
	if unit.status_is_demo:
		# only shown as sold or reserved for a demo (demo_sales.py): it is for sale
		unit.status = "Available"
	return unit


@frappe.whitelist()
def sale_terms(property_unit):
	"""What each payment plan template makes of this home's list price: the instalments, with the
	dates they would fall due if the sale were signed today. Shown to a buyer, kept nowhere. The
	figures come from the same code that makes a sale's own plan."""
	unit = _home_for_sale(property_unit)
	price = flt(unit.list_price)
	if price <= 0 or not frappe.has_permission("Payment Plan Template", "read"):
		return {"price": price or None, "plans": []}
	templates = frappe.get_list("Payment Plan Template", **_templates_for(unit.project))
	return {"price": price, "plans": plans_at(price, templates)}


def _templates_for(project):
	return {
		"filters": {"project": ["in", ["", project]]},
		"fields": ["name", "template_name", "is_default", "project"],
		"order_by": "is_default desc, template_name asc", "limit_page_length": 20,
	}


def plans_at(price, templates):
	"""The instalments each of these templates makes of a price, as if signed today."""
	plans = []
	for template in templates:
		installments = frappe.get_all(
			"Payment Plan Installment Row",
			filters={"parent": template.name, "parenttype": "Payment Plan Template"},
			fields=["installment_no", "period_label", "percent_of_price", "due_date_basis", "milestone"],
			order_by="idx asc",
		)
		if not installments:
			continue
		amounts = split_total(price, [row.percent_of_price for row in installments])
		plans.append({
			"name": template.name,
			"title": template.template_name,
			"rows": [
				{
					"label": row.period_label,
					"percent": flt(row.percent_of_price),
					"amount": amount,
					"due": resolve_installment_due_date(nowdate(), row.installment_no, row.due_date_basis, row.milestone),
					"on_stage": row.due_date_basis == "Construction Milestone",
				}
				for row, amount in zip(installments, amounts, strict=True)
			],
		})
	return plans


def _buyer(customer, buyer_name, mobile, company):
	"""The customer picked, or a new one from the name a buyer gives in the showroom. Where the phone is
	that of a lead of this company they are the same buyer, so the sale is counted to what brought them."""
	if customer:
		doc = frappe.get_doc("Customer", customer)
		doc.check_permission("select" if not frappe.has_permission("Customer", "read") else "read")
		return doc.name
	buyer_name = str(buyer_name or "").strip()[:140]
	if not buyer_name:
		frappe.throw(_("Choose the customer, or type the buyer's name."))
	if not frappe.db.exists("Customer Group", {"name": "Individual", "is_group": 0}):
		frappe.throw(_("Add the buyer under CRM first, then choose them here."))
	from primeos.property import buyer_link

	number = buyer_link.read_number(str(mobile or "")[:30], company) if mobile else None
	lead = buyer_link.known_lead(number, None, company) if number else None
	if lead and frappe.db.exists("Customer", {"lead_name": lead}):
		lead = None  # ERPNext makes one customer of a lead
	doc = frappe.get_doc({
		"doctype": "Customer", "customer_name": buyer_name, "customer_type": "Individual",
		"customer_group": "Individual", "mobile_no": str(mobile or "").strip()[:30] or None,
	}).insert()
	if lead:
		# afterwards: with it, ERPNext would first ask that a salesperson may change the lead's contact
		doc.db_set("lead_name", lead)
		frappe.db.set_value("Lead", lead, "status", "Converted")
	return doc.name


@frappe.whitelist(methods=["POST"])
def sell_home(property_unit, customer=None, buyer_name=None, mobile=None, hold_days=None, quote=0):
	"""Hold a home, write its quotation, or both, for a buyer looking at it in the Studio.

	One request, so it either all happens or none of it does: a home somebody else reserved a
	moment earlier leaves no customer and no quotation behind. Each record is made the usual way,
	with its own permission checks and rules; the quotation is at the list price, and a discount is
	asked for on the Sales Pipeline screen, where it waits for approval."""
	unit = _home_for_sale(property_unit)
	hold, quote = cint(hold_days), cint(quote)
	if not hold and not quote:
		frappe.throw(_("Choose to hold the home, to quote it, or both."))
	if hold and not 1 <= hold <= MAX_HOLD_DAYS:
		frappe.throw(_("A home can be held for 1 to {0} days.").format(MAX_HOLD_DAYS))
	if flt(unit.list_price) <= 0 and quote:
		frappe.throw(_("{0} has no list price to quote.").format(unit.unit_code))
	if unit.status != "Available":
		frappe.throw(_("{0} is {1}. Choose another home.").format(unit.unit_code, _(unit.status)))

	buyer = _buyer(customer, buyer_name, mobile, unit.company)
	out = {"customer": buyer, "quotation": None, "reservation": None, "hold_until": None}
	until = add_days(nowdate(), hold or 14)
	if quote:
		out["quotation"] = frappe.get_doc({
			"doctype": "Property Quotation", "customer": buyer, "property_unit": unit.name,
			"company": unit.company, "quoted_price": unit.list_price, "valid_till": until, "status": "Sent",
		}).insert().name
	if hold:
		out["reservation"] = frappe.get_doc({
			"doctype": "Reservation", "customer": buyer, "property_unit": unit.name, "company": unit.company,
			"quotation": out["quotation"], "reserved_on": nowdate(), "expiry_date": until,
		}).insert().name
		out["hold_until"] = until
	return out
