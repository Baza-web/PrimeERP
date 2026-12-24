"""Prime Marina, Port City Colombo: the first Studio project, loaded with SAMPLE inventory.

The client asked for the building to be set up with placeholder details now ("put mock details ...
I will update the real one"), so every unit and unit type made here carries `is_sample_data = 1`
and the Studio shows "Sample data" on them. Sizes and prices below are a design for presentation,
not Prime Melwa's figures.

The client also asked for "some sold, some reserved and available" as a mock, so the Studio can be
seen working: `mock_sales` marks a fixed set of the sample homes Sold or Reserved. It sets the
status only. No customer, reservation, agreement or payment is invented, so Sales, Collections
and Finance stay empty until real sales are entered. `clear_mock_sales` puts them back.

The building (sample design, DECISIONS.md):
	Ground      arrival lobby, residents' club, gym (no homes)
	L1-L16      24 homes a floor, 6 a wing: 1, 2 and 3 bedrooms
	L17-L18     4-bedroom sky residences, 3 a wing
	L19-L26     duplexes, 2 a wing for each pair of floors (the unit sits on the lower floor of its pair)
	L27         penthouses, 2 a wing
	L28         roof: infinity pool and sky deck (no homes)
	= 448 homes in four wings, A to D, round a court open to the marina (the client: "it's a U
	shape building", "4 wings"). Every wing has the same floor plates, so one floor picture serves
	all four. The sample began with Wings A and B; running `create` again adds C and D.

Prices are designed in US dollars a square foot and stored in the company's own currency at the
latest US dollar rate recorded in Currency Exchange; nothing is fetched from outside.

Run inside the bench:
	bench --site <site> execute primeos.property.sample_marina.create --kwargs "{'media_dir': '/path', 'mock': 1}"
	bench --site <site> execute primeos.property.sample_marina.clear_mock_sales
	bench --site <site> execute primeos.property.sample_marina.remove
`media_dir` (optional) holds the AI concept visuals named as in MEDIA below; they are attached as
public files and flagged `ai_generated`, so the Studio labels each one "AI concept visual".
"""

import json
import os
import zlib

import frappe
from frappe.utils import flt, nowdate

PROJECT_NAME = "Prime Marina"
COMPANY = "Prime Melwa (Pvt) Ltd"
CODE_PREFIX = "PM-"

# key: (type name, residence class, bedrooms, size sqft, US$ a sqft at the lowest floor,
#       US$ added a floor, lowest floor of the band)
TYPES = {
	"1BR": ("One Bedroom Marina Residence", "Standard", 1, 780, 480, 6, 1),
	"2BR": ("Two Bedroom Marina Residence", "Standard", 2, 1200, 480, 6, 1),
	"3BR": ("Three Bedroom Ocean Residence", "Standard", 3, 1700, 480, 6, 1),
	"4BR": ("Four Bedroom Sky Residence", "Sky Residence", 4, 2750, 650, 6, 17),
	"DUP": ("Sky Duplex", "Duplex", 4, 4200, 780, 8, 19),
	"PH": ("Penthouse", "Penthouse", 5, 5800, 900, 0, 27),
}
WINGS = ("A", "B", "C", "D")

# The four wings are the same (the client: "All 4 wings have same apartment structures. And sizes
# and inventory"): the same homes at the same places on every level, the same size, the same view
# from the same side and the same price. Only what is sold differs from wing to wing.
#
# What a home looks out on. A wing has homes on both sides of its corridor: the first half of a
# floor's homes are on the side of the court, which is open to the marina; the rest look outwards,
# over the city.
MARINA, CITY = "Marina view", "City view"
# views an earlier version of this sample gave some wings; `same_in_every_wing` replaces them
EARLIER_VIEWS = ("Sea view", "Partial sea view")


def view_of(position, per_wing):
	"""The view of the home at `position` (from 1) among the `per_wing` homes of a wing on a floor."""
	return MARINA if position <= -(-per_wing // 2) else CITY  # the first half, rounded up


def views():
	"""Unit code → view, for every home of the sample."""
	per_floor = {}
	for _code, wing, floor, _key in layout():
		per_floor[(wing, floor)] = per_floor.get((wing, floor), 0) + 1
	return {code: view_of(int(code[-2:]), per_floor[(wing, floor)]) for code, wing, floor, _key in layout()}


def set_views(project):
	"""Give each sample home its view. A view somebody typed in stays."""
	plan = views()
	rows = frappe.get_all(
		"Property Unit", filters={"project": project, "is_sample_data": 1}, fields=["name", "unit_code", "view"]
	)
	done = 0
	for row in rows:
		view = plan.get(row.unit_code)
		if view and not row.view:
			frappe.db.set_value("Property Unit", row.name, "view", view, update_modified=False)
			done += 1
	return done


def same_in_every_wing(project):
	"""Bring sample homes made by an earlier version in line: one view for each side and one price
	for each place on a level, in every wing. Wing A's price is the one the others take.

	A one-time correction, run by the patch `same_wings_in_sample` when a site is updated; a new
	sample is generated the same in every wing from the start. Only sample homes are touched. A
	price is never changed on a home a reservation holds (it is the base its discount was approved
	on), nor where wing A's home is missing, unpriced or of another type or size."""
	plan = views()
	rows = {
		row.unit_code: row
		for row in frappe.get_all(
			"Property Unit", filters={"project": project, "is_sample_data": 1},
			fields=["name", "unit_code", "view", "list_price", "active_reservation", "unit_type", "size_sqft"],
		)
	}
	# each home's place on its level, and the wing A home that stands at each place
	place, seen, first = {}, {}, {}
	for code, wing, floor, _key in layout():
		seen[(wing, floor)] = seen.get((wing, floor), 0) + 1
		place[code] = (floor, seen[(wing, floor)])
		if wing == WINGS[0]:
			first[place[code]] = rows.get(code)

	changed = {"views": 0, "prices": 0}
	for code, wing, _floor, _key in layout():
		row = rows.get(code)
		if not row:
			continue
		if row.view in EARLIER_VIEWS:
			frappe.db.set_value("Property Unit", row.name, "view", plan[code], update_modified=False)
			changed["views"] += 1
		model = first.get(place[code])
		if wing == WINGS[0] or not model or row.active_reservation:
			continue
		if not frappe.utils.flt(model.list_price) or (model.unit_type, model.size_sqft) != (row.unit_type, row.size_sqft):
			continue
		if frappe.utils.flt(row.list_price) != frappe.utils.flt(model.list_price):
			# written straight to the table: this corrects sample data, it is not a price cut
			frappe.db.set_value(
				"Property Unit", row.name,
				{"list_price": model.list_price, "peak_list_price": model.list_price}, update_modified=False,
			)
			changed["prices"] += 1
	return changed


def layout():
	"""Every home as (unit code, wing, floor, type key), in building order."""
	homes = []
	for floor in range(1, 28):
		if floor <= 16:
			per_wing = ["1BR", "2BR", "3BR", "3BR", "2BR", "1BR"]
		elif floor <= 18:
			per_wing = ["4BR"] * 3
		elif floor <= 26:
			if floor % 2 == 0:  # upper level of the duplexes that start one floor down
				continue
			per_wing = ["DUP"] * 2
		else:
			per_wing = ["PH"] * 2
		for wing in WINGS:
			for position, key in enumerate(per_wing, start=1):
				homes.append((f"{CODE_PREFIX}{wing}{floor:02d}{position:02d}", wing, floor, key))
	return homes


# Where the floors are on the photo "From the marina", so a floor can be chosen by clicking the
# building: each face of a wing as the picture shows it (corners as % across and down: bottom
# left, bottom right, top right, top left). The picture is a concept visual and shows fewer
# storeys than the sample inventory has, so the levels are spread evenly up each face.
FACADE_PHOTO = "From the marina"
FACADE = [
	("Wing A", [(15.7, 72.0), (32.5, 71.8), (32.5, 40.4), (15.7, 37.7)]),
	("Wing B", [(32.5, 71.8), (42.7, 73.0), (42.7, 36.0), (32.5, 40.4)]),
	("Wing C", [(49.9, 74.0), (64.6, 75.0), (64.6, 26.8), (49.9, 32.2)]),
	("Wing D", [(64.6, 75.0), (77.2, 75.5), (77.2, 9.0), (64.6, 13.0)]),
]


def facade(project):
	"""Mark the floors on the sample photo of the building. Areas somebody set stay; the sample's
	own earlier areas (two wings, before C and D were added) are brought up to date."""
	doc = frappe.get_doc("Project", project)
	row = next((r for r in doc.plan_documents if r.view_type == "Photo" and r.title == FACADE_PHOTO), None)
	if row is None or not row.ai_generated:
		return 0
	floors = [floor for _code, _wing, floor, _key in layout()]
	areas = [
		{"tower": tower, "floor_from": min(floors), "floor_to": max(floors), "points": [list(p) for p in points]}
		for tower, points in FACADE
	]
	if row.hotspots:
		try:
			now = json.loads(row.hotspots)
		except ValueError:
			return 0
		face = lambda points: tuple(tuple(p) for p in points or [])  # noqa: E731
		ours = isinstance(now, list) and all(isinstance(a, dict) for a in now) and (
			{face(a.get("points")) for a in now} == {face(points) for _tower, points in FACADE}
		)
		if not ours or now == areas:
			return 0
	row.hotspots = json.dumps(areas)
	doc.flags.ignore_permissions = True
	doc.save()
	return len(FACADE)


# The mock sales: of every 100 homes in a band, how many are Sold and how many Reserved. The
# lower floors have sold furthest, as in a building on sale from the ground up.
MOCK_SALES = (
	# floors, sold %, reserved %
	(range(1, 9), 55, 12),
	(range(9, 17), 35, 14),
	(range(17, 19), 25, 17),
	(range(19, 27), 19, 13),
	(range(27, 28), 0, 0),
)
# The penthouses are too few to leave to the spread: one sold, one on hold, the rest to sell.
MOCK_FIXED = {f"{CODE_PREFIX}A2702": "Sold", f"{CODE_PREFIX}B2701": "Reserved"}
# every record that can name a home, and the field it names it in
SALES_RECORDS = {
	"Reservation": "property_unit", "Property Quotation": "property_unit", "Sales Agreement": "property_unit",
	"Site Visit": "property_unit", "Property Handover": "property_unit", "Issue": "prime_property_unit",
}


def mock_status(code, floor):
	"""The mock status of a home: the same every time, spread by the home's code, not by chance."""
	if code in MOCK_FIXED:
		return MOCK_FIXED[code]
	sold, reserved = next(((s, r) for floors, s, r in MOCK_SALES if floor in floors), (0, 0))
	draw = zlib.crc32(code.encode()) % 100
	return "Sold" if draw < sold else "Reserved" if draw < sold + reserved else "Available"


def _with_records(names):
	"""The homes among `names` that real sales work has touched: they are never given a mock status
	and never lose one, and they are not deleted."""
	touched = set()
	for doctype, field in SALES_RECORDS.items():
		if names:
			# a visit a passer-by asked for on a sample home is sample too (buyer_link.ask_visit)
			real = {"is_sample_data": 0} if doctype == "Site Visit" else {}
			touched.update(frappe.get_all(doctype, filters={field: ["in", names], **real}, pluck=field, distinct=True))
	return touched


def _is_mock(unit):
	"""A sample home marked Sold or Reserved by `mock_sales`: no reservation holds it."""
	return unit.status in ("Sold", "Reserved") and not unit.active_reservation


def mock_sales(project=None):
	"""Mark the planned sample homes Sold or Reserved. Only sample homes that are Available and
	that no sales record mentions are touched, so running it again changes nothing more."""
	project = project or _project()
	units = frappe.get_all(
		"Property Unit", filters={"project": project, "is_sample_data": 1, "status": "Available"},
		fields=["name", "floor_no"],
	)
	touched = _with_records([u.name for u in units])
	marked = {"Sold": 0, "Reserved": 0}
	for unit in units:
		if unit.name in touched or not (unit.floor_no or "").isdigit():
			continue
		floor = int(unit.floor_no)
		if not any(floor in floors for floors, *_ in MOCK_SALES):
			continue
		status = mock_status(unit.name, floor)
		if status != "Available":
			# straight to the database: the unit's own rules move status only through a reservation
			frappe.db.set_value("Property Unit", unit.name, "status", status, update_modified=False)
			marked[status] += 1
	return marked


def clear_mock_sales(project=None):
	"""Put the mock Sold and Reserved homes back to Available (real sales are left alone)."""
	project = project or _project()
	units = frappe.get_all(
		"Property Unit", filters={"project": project, "is_sample_data": 1, "status": ["in", ["Sold", "Reserved"]]},
		fields=["name", "status", "active_reservation"],
	)
	cleared = 0
	for unit in units:
		# a real reservation or sale always holds the home through `active_reservation`; a visit
		# or a service issue on a mock home must not leave it stuck as sold
		if _is_mock(unit):
			frappe.db.set_value("Property Unit", unit.name, {"status": "Available", "status_is_demo": 0}, update_modified=False)
			cleared += 1
	frappe.db.commit()
	return {"cleared": cleared}


def price(key, floor, rate):
	"""The list price of a home of this type on this floor: the same in every wing."""
	_name, _cls, _beds, size, base, step, first = TYPES[key]
	return round(size * (base + step * (floor - first)) * rate, -4)


# AI concept visuals: file name -> (attach to "project" or a type key, view type, title).
ROOMS = ("Living room", "Bedroom", "Kitchen", "Bathroom", "Balcony")
MEDIA = [
	("pm-401.jpg", "project", "Photo", "Prime Marina at dusk"),
	("pm-520.mp4", "project", "Video", "Opening film"),
	("pm-510.mp4", "project", "Video", "Aerial to arrival"),
	("pm-400.jpg", "project", "Photo", "From the marina"),
	("pm-402.jpg", "project", "Photo", "Aerial over Port City"),
	("pm-403.jpg", "project", "Photo", "Arrival"),
	("pm-404.jpg", "project", "Photo", "Infinity pool"),
	("pm-405.jpg", "project", "Photo", "Sky deck, level 28"),
	("pm-406.jpg", "project", "Photo", "Residents' gym"),
	("pm-407.jpg", "project", "Photo", "Residents' club"),
	("pm-302.jpg", "project", "Photo", "The tower at night"),
	("pm-303.jpg", "project", "Photo", "Marina promenade at night"),
]
for offset, key in enumerate(("1BR", "2BR", "3BR", "4BR", "DUP", "PH")):
	MEDIA.append((f"pm-{500 + offset}.mp4", key, "Video", "Walkthrough"))
	for room_no, room in enumerate(ROOMS):
		MEDIA.append((f"pm-{100 + offset * 5 + room_no}.jpg", key, "Photo", room))
	MEDIA.append((f"pm-{200 + offset * 2}.jpg", key, "Panorama", "Living room view"))
	MEDIA.append((f"pm-{201 + offset * 2}.jpg", key, "Panorama", "Balcony view"))
MEDIA.append(("pm-301.jpg", "DUP", "Photo", "Living room at blue hour"))
MEDIA.append(("pm-300.jpg", "PH", "Photo", "Living room at night"))
for offset, key in enumerate(("1BR", "2BR", "3BR", "4BR", "DUP", "PH")):
	MEDIA.append((f"pm-{600 + offset}.jpg", key, "Cutaway", "The home from above"))
MEDIA.append(("pm-610.mp4", "PH", "Fly-in", "Into the penthouse"))
MEDIA.append(("pm-611.mp4", "DUP", "Fly-in", "Into the duplex"))

# Where each room sits on that type's cutaway, as % across and % down the picture, with the room
# photo the pin opens (by its title above).
PINS = {
	"1BR": [(36, 47, "Living room"), (47, 28, "Kitchen"), (56, 67, "Bedroom"), (69, 42, "Bathroom"), (33, 65, "Balcony")],
	"2BR": [(33, 42, "Living room"), (50, 28, "Kitchen"), (45, 57, "Bedroom"), (75, 42, "Bathroom"), (38, 63, "Balcony")],
	"3BR": [(50, 60, "Living room"), (65, 48, "Kitchen"), (27, 37, "Bedroom"), (45, 25, "Bathroom"), (52, 80, "Balcony")],
	"4BR": [(32, 43, "Living room"), (49, 33, "Kitchen"), (76, 38, "Bedroom"), (65, 28, "Bathroom"), (35, 63, "Balcony")],
	"DUP": [(38, 62, "Living room"), (58, 66, "Kitchen"), (40, 30, "Bedroom"), (66, 30, "Bathroom"), (26, 68, "Balcony")],
	"PH": [(40, 57, "Living room"), (55, 66, "Kitchen"), (61, 27, "Bedroom"), (35, 36, "Bathroom"), (30, 66, "Balcony")],
}
PIN_LABELS = {("PH", "Balcony"): "Terrace and pool", ("DUP", "Bedroom"): "Bedrooms, upper level"}

# Each type's cutaway at night, for the day and night slider.
NIGHT = {"1BR": "pm-630.jpg", "2BR": "pm-631.jpg", "3BR": "pm-632.jpg", "4BR": "pm-633.jpg", "DUP": "pm-634.jpg", "PH": "pm-635.jpg"}

# A whole wing floor from above, one picture for each floor layout: file, floors, title, and where
# each home sits on it (% across, % down), in the order of the homes on that floor.
FLOOR_CUTAWAYS = [
	("pm-620.jpg", "1-16", "Residences from above", [(10, 58), (24, 58), (38, 58), (62, 58), (77, 58), (91, 58)]),
	("pm-621.jpg", "17-18", "Sky residences from above", [(20, 58), (48, 55), (77, 37)]),
	("pm-622.jpg", "19-26", "Duplexes from above", [(30, 45), (66, 60)]),
	("pm-623.jpg", "27", "Penthouses from above", [(25, 55), (75, 55)]),
]

# Each floor cutaway at night, for the same slider. These are the day pictures graded to night
# (rooms lit warm, the outside in moonlight), not separate renders.
FLOOR_NIGHT = {
	"Residences from above": "pm-640.jpg",
	"Sky residences from above": "pm-641.jpg",
	"Duplexes from above": "pm-642.jpg",
	"Penthouses from above": "pm-643.jpg",
}

# Project photos grouped into the Studio's chapters, by title.
CHAPTERS = {
	"Sky deck, level 28": "Rooftop",
	"Infinity pool": "Rooftop",
	"Arrival": "Arrival",
	"From the marina": "Arrival",
	"Marina promenade at night": "Arrival",
	"Residents' club": "Amenities",
	"Residents' gym": "Amenities",
}


def _usd_rate(currency):
	if currency == "USD":
		return 1.0
	rate = frappe.db.get_value(
		"Currency Exchange",
		{"from_currency": "USD", "to_currency": currency, "date": ["<=", nowdate()]},
		"exchange_rate", order_by="date desc, modified desc",
	)
	if not flt(rate):
		frappe.throw(f"Record a USD to {currency} rate in Currency Exchange first.")
	return flt(rate)


def _project():
	return frappe.db.get_value("Project", {"project_name": PROJECT_NAME, "company": COMPANY})


# The construction programme, as sample data until the real one is entered (dates as of Dec 2026):
# (stage, share of the project %, status, % done, target date, completed on)
MILESTONES = (
	("Site mobilisation and piling", 8, "Completed", 100, "2025-03-31", "2025-03-20"),
	("Basement and podium structure", 12, "Completed", 100, "2025-09-30", "2025-10-14"),
	("Tower structure, levels 1 to 14", 15, "Completed", 100, "2026-05-31", "2026-06-10"),
	("Tower structure, levels 15 to 28 and roof", 15, "In Progress", 70, "2027-01-31", None),
	("Facade and glazing", 12, "In Progress", 35, "2027-06-30", None),
	("Mechanical, electrical and plumbing", 14, "In Progress", 25, "2027-09-30", None),
	("Interiors and finishes", 12, "Pending", 0, "2028-01-31", None),
	("Marina promenade and landscaping", 6, "Pending", 0, "2028-03-31", None),
	("Testing, commissioning and handover", 6, "Pending", 0, "2028-06-30", None),
)


def milestones(project):
	"""Add the sample construction programme unless the project already has milestones."""
	if frappe.db.exists("Construction Milestone", {"project": project}):
		return 0
	for sequence, (title, weight, status, percent, target, done) in enumerate(MILESTONES, start=1):
		frappe.get_doc({
			"doctype": "Construction Milestone", "project": project, "milestone_name": title,
			"sequence": sequence, "status": status, "percent_complete": percent, "weight": weight,
			"target_date": target, "actual_completion_date": done, "is_sample_data": 1,
			"notes": "Sample data: replace with the real construction programme.",
		}).insert(ignore_permissions=True)
	return len(MILESTONES)


def create(media_dir=None, mock=0):
	"""Make the project and its sample inventory, or top it up. Safe to run again.

	With `mock`, also mark the mock sales (see `mock_sales`). It is asked for each time, so a later
	top-up does not put mock sales back after they were cleared for the real figures."""
	if not frappe.db.exists("Company", COMPANY):
		frappe.throw(f"Company {COMPANY} does not exist.")
	project = _project()
	if not project:
		project = frappe.get_doc({
			"doctype": "Project", "project_name": PROJECT_NAME, "company": COMPANY, "status": "Open",
			"notes": "Port City, Colombo. Inventory loaded as sample data for the Studio; "
			"replace with the real figures.",
		}).insert(ignore_permissions=True).name

	homes = layout()
	counts = {}
	for _code, _wing, _floor, key in homes:
		counts[key] = counts.get(key, 0) + 1

	type_names = {}
	for key, (name, residence_class, bedrooms, size, *_rest) in TYPES.items():
		existing = frappe.db.get_value("Unit Type", {"project": project, "type_name": name})
		doc = frappe.get_doc("Unit Type", existing) if existing else frappe.new_doc("Unit Type")
		if existing and not doc.is_sample_data:
			# staff have entered the real figures: never put the sample ones back
			type_names[key] = doc.name
			continue
		doc.update({
			"type_name": name, "project": project, "kind": "Apartment", "bedrooms": bedrooms,
			"size_sqft": size, "unit_count": counts[key], "residence_class": residence_class,
			"is_sample_data": 1,
		})
		doc.save(ignore_permissions=True)
		type_names[key] = doc.name

	rate = _usd_rate(frappe.db.get_value("Company", COMPANY, "default_currency"))
	view = views()
	made = 0
	for code, wing, floor, key in homes:
		elsewhere = frappe.db.get_value("Property Unit", code, "project")
		if elsewhere and elsewhere != project:
			frappe.throw(f"Unit code {code} is already used in project {elsewhere}. Nothing was added.")
		if elsewhere:
			continue
		frappe.get_doc({
			"doctype": "Property Unit", "unit_code": code, "project": project, "company": COMPANY,
			"unit_type": type_names[key], "tower": f"Wing {wing}", "floor_no": str(floor),
			"size_sqft": TYPES[key][3], "status": "Available", "view": view[code],
			"list_price": price(key, floor, rate), "is_sample_data": 1,
		}).insert(ignore_permissions=True)
		made += 1

	attached = attach_media(project, type_names, media_dir) if media_dir else 0
	stages = milestones(project)
	facade(project)
	set_views(project)
	sales = mock_sales(project) if frappe.utils.cint(mock) else {"Sold": 0, "Reserved": 0}
	frappe.db.commit()
	return {
		"project": project, "homes": len(homes), "new_homes": made, "media": attached, "milestones": stages,
		"mock_sold": sales["Sold"], "mock_reserved": sales["Reserved"], "usd_rate": rate,
	}


def attach_media(project, type_names, media_dir):
	"""Attach the AI concept visuals found in media_dir. A title already on a record is skipped."""
	parents = {"project": ("Project", project)}
	parents.update({key: ("Unit Type", name) for key, name in type_names.items()})
	attached = 0
	for file_name, owner, view_type, title in MEDIA:
		path = os.path.join(media_dir, file_name)
		if not os.path.isfile(path):
			continue
		doctype, name = parents[owner]
		doc = frappe.get_doc(doctype, name)
		if any(r.title == title and r.view_type == view_type for r in doc.plan_documents):
			continue
		with open(path, "rb") as handle:
			saved = frappe.get_doc({
				"doctype": "File", "file_name": f"prime-marina-{file_name}",
				"attached_to_doctype": doctype, "attached_to_name": name,
				"is_private": 0, "content": handle.read(),
			}).insert(ignore_permissions=True)
		doc.append("plan_documents", {
			"title": title, "attachment": saved.file_url, "view_type": view_type,
			"include_in_client_view": 1, "ai_generated": 1,
		})
		doc.flags.ignore_permissions = True
		doc.save()
		attached += 1
	for key, pins in PINS.items():
		if key in type_names:
			_pin_rooms(key, type_names[key], pins)
	for key, file_name in NIGHT.items():
		if key in type_names:
			_night_view("Unit Type", type_names[key], "Cutaway", None, media_dir, file_name)
	attached += _floor_cutaways(project, media_dir)
	_chapters(project)
	return attached


def _attach_file(doctype, name, media_dir, file_name):
	with open(os.path.join(media_dir, file_name), "rb") as handle:
		return frappe.get_doc({
			"doctype": "File", "file_name": f"prime-marina-{file_name}",
			"attached_to_doctype": doctype, "attached_to_name": name,
			"is_private": 0, "content": handle.read(),
		}).insert(ignore_permissions=True).file_url


def _night_view(doctype, name, view_type, title, media_dir, file_name):
	"""Give a cutaway its night picture, unless it has one already."""
	if not os.path.isfile(os.path.join(media_dir, file_name)):
		return
	doc = frappe.get_doc(doctype, name)
	row = next((r for r in doc.plan_documents if r.view_type == view_type and (title is None or r.title == title)), None)
	if row is None or row.night_attachment:
		return
	row.night_attachment = _attach_file(doctype, name, media_dir, file_name)
	doc.flags.ignore_permissions = True
	doc.save()


def _floor_cutaways(project, media_dir):
	"""Add each floor cutaway with its home pins and its night picture. One already there stays."""
	added = 0
	for file_name, floors, title, pins in FLOOR_CUTAWAYS:
		if not os.path.isfile(os.path.join(media_dir, file_name)):
			continue
		doc = frappe.get_doc("Project", project)
		if any(r.view_type == "Floor Cutaway" and r.title == title for r in doc.plan_documents):
			continue
		doc.append("plan_documents", {
			"title": title, "view_type": "Floor Cutaway", "floors": floors,
			"attachment": _attach_file("Project", project, media_dir, file_name),
			"include_in_client_view": 1, "ai_generated": 1,
			"hotspots": json.dumps([{"x": x, "y": y, "position": i} for i, (x, y) in enumerate(pins, start=1)]),
		})
		doc.flags.ignore_permissions = True
		doc.save()
		added += 1
	# the night pictures also reach floor cutaways added before there were any
	for title, file_name in FLOOR_NIGHT.items():
		_night_view("Project", project, "Floor Cutaway", title, media_dir, file_name)
	return added


def _chapters(project):
	"""Put the sample project photos into their chapters. A chapter somebody set stays."""
	doc = frappe.get_doc("Project", project)
	changed = False
	for row in doc.plan_documents:
		if row.view_type == "Photo" and row.ai_generated and not row.chapter and row.title in CHAPTERS:
			row.chapter = CHAPTERS[row.title]
			changed = True
	if changed:
		doc.flags.ignore_permissions = True
		doc.save()


def _pin_rooms(key, unit_type, pins):
	"""Put the room pins on a type's cutaway, each opening that room's photo. Pins already set stay."""
	doc = frappe.get_doc("Unit Type", unit_type)
	cutaway = next((r for r in doc.plan_documents if r.view_type == "Cutaway"), None)
	if cutaway is None or cutaway.hotspots:
		return
	photos = {r.title: r.name for r in doc.plan_documents if r.view_type == "Photo"}
	spots = [
		{"x": x, "y": y, "label": PIN_LABELS.get((key, room), room), "target": photos[room]}
		for x, y, room in pins if room in photos
	]
	if spots:
		cutaway.hotspots = json.dumps(spots)
		doc.flags.ignore_permissions = True
		doc.save()


def remove(project=None, everything=False):
	"""Delete the sample homes, unit types and construction stages once the real ones are ready.

	Refuses while any sample home has a real reservation or any sales record, so no sale is ever
	left pointing at a deleted unit (homes that are only mock Sold or Reserved go with the rest).
	Sample stages a payment plan relies on stay. The project itself and its media stay, and so do the
	sample types that carry pictures, unless `everything` is to go (project_book, when the real ones
	come in the same step and nothing is kept unless all of it works)."""
	project = project or _project()
	if not project:
		return {"removed": 0}
	units = frappe.get_all(
		"Property Unit", filters={"project": project, "is_sample_data": 1},
		fields=["name", "status", "active_reservation"],
	)
	taken = {u.name for u in units if u.status != "Available" and not _is_mock(u)}
	# A home with any sales paperwork, even cancelled, keeps its history: Frappe refuses to delete
	# a record other records point at, so check them all first and report every one.
	taken |= _with_records([u.name for u in units])
	if taken:
		taken = sorted(taken)
		frappe.throw(
			f"{len(taken)} sample homes have sales records, so nothing was removed: "
			f"{', '.join(taken[:20])}{' …' if len(taken) > 20 else ''}"
		)
	for visit in frappe.get_all(
		"Site Visit", filters={"property_unit": ["in", [u.name for u in units]], "is_sample_data": 1}, pluck="name"
	) if units else []:
		frappe.delete_doc("Site Visit", visit, ignore_permissions=True, force=True)
	for unit in units:
		frappe.delete_doc("Property Unit", unit.name, ignore_permissions=True)
	# Sample milestones go too, unless a payment plan already counts on one.
	for name in frappe.get_all(
		"Construction Milestone", filters={"project": project, "is_sample_data": 1}, pluck="name"
	):
		if not frappe.db.exists("Payment Plan Installment Row", {"milestone": name}):
			frappe.delete_doc("Construction Milestone", name, ignore_permissions=True)
	for name in frappe.get_all("Unit Type", filters={"project": project, "is_sample_data": 1}, pluck="name"):
		doc = frappe.get_doc("Unit Type", name)
		if doc.plan_documents and not everything:
			# Keep the type with its visuals; only the sample flag and figures are the placeholder.
			continue
		frappe.delete_doc("Unit Type", name, ignore_permissions=True)
	if not everything:
		frappe.db.commit()
	return {"removed": len(units)}
