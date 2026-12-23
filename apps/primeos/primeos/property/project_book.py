"""Load a whole project from its book: a folder with project.json and the pictures it names.

The book is what a developer's brochure says about a project, in one place: the types of home with
their plans and rooms, every home and where it stands, the outline of the building, the pictures, and
the texts buyers read. Prime Marina's is kept in projects/prime-marina (the pictures travel beside it,
they are not in git).

	bench --site <site> execute primeos.property.project_book.load --kwargs "{'folder': '/path'}"

What it does:
- Finds the project by its name, or makes it.
- Takes the sample homes, types, stages and the sample's own pictures away first. It refuses, and
  changes nothing, when real sales work has touched a sample home, when a home somebody made their own
  is still of a sample type, or when somebody added a picture of theirs to a sample type. A wide
  picture of the surroundings stays, with its label.
- Adds the homes, types, pictures and texts. Run again, it adds only homes that are not there, and
  leaves homes, types, pictures and texts as people have made them since.
- Prices and what is sold are not in a brochure: homes come in Available with no price.

All of it happens, or none of it: nothing is kept if a step fails, and the sample's picture files are
deleted only once everything else is safely in.
"""

import json
import os
import re

import frappe
from frappe.utils import cint

from primeos.property import sample_marina, studio

MAX_HOMES = 5000


def read(folder):
	"""The book, after checking that it holds together: every type, picture and place it names is there."""
	with open(os.path.join(folder, "project.json"), encoding="utf-8") as handle:
		book = json.load(handle)
	kinds = {t["key"] for t in book["types"]}
	wrong = [f"{h['position']}: no type {h['type']}" for h in book["homes"] if h["type"] not in kinds]
	files = [m["file"] for m in book["media"]] + [p["file"] for t in book["types"] for p in t["plans"] + t["photos"]]
	wrong += [f"no picture {f}" for f in sorted(set(files)) if os.path.basename(f) != f or not os.path.isfile(os.path.join(folder, f))]
	places = (book.get("plate") or {}).get("homes")
	storeys = {t["key"]: cint(t.get("storeys")) or 1 for t in book["types"]}
	if places:
		for home in book["homes"]:
			for _floor, key in studio.plate_levels(home["position"], home["floors"][0], storeys.get(home["type"], 1)):
				if key not in places:
					wrong.append(f"no outline for {key}")
	codes = [code for code, *_rest in homes_of(book)]
	if len(codes) != len(set(codes)):
		wrong.append("two homes have the same number")
	if len(codes) > MAX_HOMES:
		wrong.append(f"more than {MAX_HOMES} homes")
	if wrong:
		frappe.throw("The book does not hold together: " + "; ".join(wrong[:10]))
	return book


def homes_of(book):
	"""Every home as (number, floor, what the book says of its place). A place that is a home on one
	floor only is its number; elsewhere the floor follows, G for the ground floor."""
	out = []
	for home in book["homes"]:
		low, high = home["floors"]
		for floor in range(low, high + 1):
			end = "" if low == high else "-G" if floor == 0 else f"-{floor:02d}"
			out.append((f"{book.get('prefix', '')}{home['position']}{end}", floor, home))
	return out


def load(folder, commit=1):
	book = read(folder)
	project = _project(book)
	try:
		gone, files = _sample_goes(project)
		done = {"project": project} | gone | _load(folder, book, project)
	except Exception:
		frappe.db.rollback()
		raise
	if cint(commit):
		frappe.db.commit()
		_delete_files(files)
		frappe.db.commit()
	return done


def _project(book):
	company = book["company"]
	if not frappe.db.exists("Company", company):
		frappe.throw(f"There is no company {company} here.")
	found = frappe.get_all("Project", filters={"project_name": book["project"]}, fields=["name", "company"])
	if found and found[0].company != company:
		frappe.throw(f"{book['project']} belongs to {found[0].company} here, not to {company}.")
	if found:
		return found[0].name
	return frappe.get_doc({
		"doctype": "Project", "project_name": book["project"], "company": company, "status": "Open",
	}).insert(ignore_permissions=True).name


def _is_sample_picture(url):
	return bool(re.match(r"/(private/)?files/prime-marina-pm-\d", url or ""))


def _refuse_if_made_their_own(project, kinds):
	"""Stop before anything is touched when a person's own work hangs on a sample type."""
	homes = frappe.get_all(
		"Property Unit", filters={"unit_type": ["in", list(kinds)], "is_sample_data": 0}, pluck="unit_code", order_by="unit_code"
	) if kinds else []
	if homes:
		frappe.throw(
			f"{len(homes)} homes that somebody edited are still of a sample type, so nothing was changed. "
			f"Give them their real type, or delete them: {', '.join(homes[:20])}{' …' if len(homes) > 20 else ''}"
		)
	added = [
		f"{kinds[row.parent]}: {row.title}" for row in frappe.get_all(
			"Plan Document", filters={"parenttype": "Unit Type", "parent": ["in", list(kinds)]}, fields=["parent", "title", "attachment"],
		) if not _is_sample_picture(row.attachment)
	] if kinds else []
	if added:
		frappe.throw(f"Somebody added pictures to sample types, so nothing was changed: {', '.join(added[:20])}")


def _sample_goes(project):
	"""Take the sample away. Returns what went, and the picture files to delete once all is kept: a file
	deleted here would stay deleted if a later step failed."""
	# somebody may have said which kind of sample home they like: their words are kept on the lead
	kinds = dict(frappe.get_all("Unit Type", filters={"project": project, "is_sample_data": 1}, fields=["name", "type_name"], as_list=True))
	_refuse_if_made_their_own(project, kinds)
	files = set(frappe.get_all("File", filters={"attached_to_doctype": "Unit Type", "attached_to_name": ["in", list(kinds)]}, pluck="name")) if kinds else set()
	for name in files:
		# or they would be deleted with their type
		frappe.db.set_value("File", name, {"attached_to_doctype": None, "attached_to_name": None}, update_modified=False)
	leads = frappe.get_all("Lead", filters={"prime_unit_interest": ["in", list(kinds)]}, fields=["name", "prime_unit_interest"]) if kinds else []
	for lead in leads:
		doc = frappe.get_doc("Lead", lead.name)
		doc.db_set("prime_unit_interest", None, update_modified=False)
		doc.add_comment("Comment", f"Was interested in: {kinds[lead.prime_unit_interest]} (a sample type, replaced by the project's real ones).")
	removed = sample_marina.remove(project, everything=True)["removed"]
	doc = frappe.get_doc("Project", project)
	going = [r for r in doc.plan_documents if _is_sample_picture(r.attachment) and r.view_type != "Panorama"]
	if going:
		urls = {u for r in going for u in (r.attachment, r.night_attachment) if u}
		doc.plan_documents = [r for r in doc.plan_documents if r not in going]
		_save(doc)
		files.update(frappe.get_all("File", filters={
			"file_url": ["in", list(urls)], "attached_to_doctype": "Project", "attached_to_name": project,
		}, pluck="name"))
	return {"sample_homes_removed": removed, "sample_pictures_removed": len(going), "leads_to_ask_again": len(leads)}, files


def _delete_files(names):
	"""The sample's pictures, except one that something still shows."""
	for name in names:
		url = frappe.db.get_value("File", name, "file_url")
		if url and not any(frappe.db.exists("Plan Document", {field: url}) for field in ("attachment", "night_attachment")):
			frappe.delete_doc("File", name, ignore_permissions=True, force=True)


def _save(doc):
	doc.flags.ignore_permissions = True
	doc.save()


def _load(folder, book, project):
	per_type = {}
	for _code, _floor, home in homes_of(book):
		per_type[home["type"]] = per_type.get(home["type"], 0) + 1

	urls = {}  # a picture several types share is kept once
	def file_url(doctype, name, file):
		if file not in urls:
			with open(os.path.join(folder, file), "rb") as handle:
				urls[file] = frappe.get_doc({
					"doctype": "File", "file_name": f"{frappe.scrub(book['project']).replace('_', '-')}-{file}",
					"attached_to_doctype": doctype, "attached_to_name": name, "is_private": 0, "content": handle.read(),
				}).insert(ignore_permissions=True).file_url
		return urls[file]

	there = set(frappe.get_all("Property Unit", filters={"project": project}, pluck="unit_code"))
	first = not any(code in there for code, *_rest in homes_of(book))
	# later on, a type somebody renamed or a picture they took down does not come back
	needed = {home["type"] for code, _floor, home in homes_of(book) if first or code not in there}
	types, made = {}, 0
	for spec in book["types"]:
		if spec["key"] not in needed:
			continue
		name = frappe.db.get_value("Unit Type", {"project": project, "type_name": spec["name"]})
		if not name:
			name = frappe.get_doc({
				"doctype": "Unit Type", "type_name": spec["name"], "project": project, "kind": "Apartment",
				"size_sqft": spec["size"], "bedrooms": spec["bedrooms"], "bathrooms": spec["bathrooms"],
				"storeys": spec.get("storeys") or 1, "features": "\n".join(spec.get("features") or []),
				"residence_class": spec["residence_class"], "unit_count": per_type.get(spec["key"], 1),
			}).insert(ignore_permissions=True).name
			made += 1
			new = True
		else:
			new = first
		types[spec["key"]] = name
		doc = frappe.get_doc("Unit Type", name)
		if new and not doc.plan_documents:
			for view_type, items in (("Photo", spec["photos"]), ("Plan", spec["plans"])):
				for item in items:
					doc.append("plan_documents", {
						"title": item["title"], "view_type": view_type, "include_in_client_view": 1,
						"attachment": file_url("Project", project, item["file"]),
					})
			_save(doc)

	sizes = {t["key"]: t["size"] for t in book["types"]}
	homes = 0
	for code, floor, home in homes_of(book):
		if code in there:
			continue
		frappe.get_doc({
			"doctype": "Property Unit", "unit_code": code, "project": project, "company": book["company"],
			"unit_type": types[home["type"]], "tower": home["tower"], "floor_no": str(floor), "position": home["position"],
			"view": home.get("view"), "size_sqft": home.get("size") or sizes[home["type"]], "status": "Available",
		}).insert(ignore_permissions=True)
		homes += 1

	doc = frappe.get_doc("Project", project)
	titles = {(r.view_type, r.title) for r in doc.plan_documents}
	pictures = 0
	for item in book["media"] if first else []:
		if (item["view_type"], item["title"]) in titles:
			continue
		doc.append("plan_documents", {
			"title": item["title"], "view_type": item["view_type"], "chapter": item.get("chapter") or "",
			"include_in_client_view": 1, "attachment": file_url("Project", project, item["file"]),
			"hotspots": json.dumps(item.get("areas") or item.get("hotspots") or []) if item.get("areas") or item.get("hotspots") else "",
		})
		pictures += 1
	views = {h.get("view") for h in book["homes"]}
	for row in doc.plan_documents:
		# the sides of the surroundings were named for the sample homes' views
		if row.view_type == "Panorama" and book.get("sides") and not any(s.get("view") in views for s in studio._read_hotspots(row.hotspots)):
			row.hotspots = json.dumps(book["sides"])
	if book.get("plate"):
		# the computer pictures of the project (project_look.py) are kept beside the outline
		look = (studio.read_plate(project) or {}).get("look")
		doc.prime_plate = json.dumps(book["plate"] | ({"look": look} if look else {}), separators=(",", ":"))
	sun = studio.read_sun(project)
	if book.get("sun") and not (sun and set(sun["faces"]) & views):
		doc.prime_sunlight = json.dumps(book["sun"])
	_save(doc)

	if not frappe.db.exists("Project Profile", {"project": project}):
		frappe.get_doc({"doctype": "Project Profile", "project": project, **book["profile"], "lines": book["lines"]}).insert(ignore_permissions=True)
	return {"types": made, "homes": homes, "pictures": pictures}
