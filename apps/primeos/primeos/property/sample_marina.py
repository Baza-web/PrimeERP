"""Prime Marina, Port City Colombo: the first Studio project, loaded with SAMPLE inventory.

The client asked for the building to be set up with placeholder details now ("put mock details ...
I will update the real one"), so every unit and unit type made here carries `is_sample_data = 1`
and the Studio shows "Sample data" on them. Sizes and prices below are a design for presentation,
not Prime Melwa's figures. All homes start Available.

The building (sample design, DECISIONS.md):
	Ground      arrival lobby, residents' club, gym (no homes)
	L1-L16      12 homes a floor, 6 a wing: 1, 2 and 3 bedrooms
	L17-L18     4-bedroom sky residences, 6 a floor
	L19-L26     duplexes, 4 for each pair of floors (the unit sits on the lower floor of its pair)
	L27         penthouses, 4
	L28         roof: infinity pool and sky deck (no homes)
	= 224 homes in two wings.

Prices are designed in US dollars a square foot and stored in the company's own currency at the
latest US dollar rate recorded in Currency Exchange; nothing is fetched from outside.

Run inside the bench:
	bench --site <site> execute primeos.property.sample_marina.create --kwargs "{'media_dir': '/path'}"
	bench --site <site> execute primeos.property.sample_marina.remove
`media_dir` (optional) holds the AI concept visuals named as in MEDIA below; they are attached as
public files and flagged `ai_generated`, so the Studio labels each one "AI concept visual".
"""

import json
import os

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
WING_PREMIUM = {"A": 1.0, "B": 1.02}  # Wing B, the taller sea-facing wing, carries 2% more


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
		for wing in ("A", "B"):
			for position, key in enumerate(per_wing, start=1):
				homes.append((f"{CODE_PREFIX}{wing}{floor:02d}{position:02d}", wing, floor, key))
	return homes


def price(key, floor, wing, rate):
	_name, _cls, _beds, size, base, step, first = TYPES[key]
	usd = size * (base + step * (floor - first)) * WING_PREMIUM[wing]
	return round(usd * rate, -4)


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


def create(media_dir=None):
	"""Make the project and its sample inventory, or top it up. Safe to run again."""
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
			"size_sqft": TYPES[key][3], "status": "Available",
			"list_price": price(key, floor, wing, rate), "is_sample_data": 1,
		}).insert(ignore_permissions=True)
		made += 1

	attached = attach_media(project, type_names, media_dir) if media_dir else 0
	stages = milestones(project)
	frappe.db.commit()
	return {
		"project": project, "homes": len(homes), "new_homes": made, "media": attached, "milestones": stages,
		"usd_rate": rate,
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


def remove():
	"""Delete the sample homes, unit types and construction stages once the real ones are ready.

	Refuses while any sample home is reserved or sold, so no sale is ever left pointing at a
	deleted unit. Sample stages a payment plan relies on stay. The project itself and its media stay."""
	project = _project()
	if not project:
		return {"removed": 0}
	units = frappe.get_all(
		"Property Unit", filters={"project": project, "is_sample_data": 1}, fields=["name", "status"]
	)
	taken = {u.name for u in units if u.status != "Available"}
	# A home with any sales paperwork, even cancelled, keeps its history: Frappe refuses to delete
	# a record other records point at, so check them all first and report every one.
	names = [u.name for u in units]
	for doctype in ("Reservation", "Property Quotation", "Sales Agreement", "Site Visit", "Issue", "Property Handover"):
		if names:
			taken.update(frappe.get_all(
				doctype, filters={"property_unit": ["in", names]}, pluck="property_unit", distinct=True
			))
	if taken:
		taken = sorted(taken)
		frappe.throw(
			f"{len(taken)} sample homes have sales records, so nothing was removed: "
			f"{', '.join(taken[:20])}{' …' if len(taken) > 20 else ''}"
		)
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
		if doc.plan_documents:
			# Keep the type with its visuals; only the sample flag and figures are the placeholder.
			continue
		frappe.delete_doc("Unit Type", name, ignore_permissions=True)
	frappe.db.commit()
	return {"removed": len(units)}
