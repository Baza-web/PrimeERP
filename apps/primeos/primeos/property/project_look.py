"""Give a project the computer pictures made from its own floor plans and its place in the town.

Beside project.json (property/project_book.py) a project may have a look.json, which says:

- types: for each type of home, by its key in the book, `homes`: a picture of the furnished home from
  (a home on several floors may begin with one marked `whole`: all its floors standing over each other,
  whose marks have `floor`, the floor they lead to, counted from the lowest, in place of `shows`)
  one side, by day and by night, with its rooms marked, one for each of its storeys; and `above`: the
  same home from straight above, in the exact frame of its floor plan, one for each storey. It may have
  `fly_in`, a short film that comes down to the first picture and ends on it, and `walk` (file, title), an
  AI film walking through a room of its style, and `rooms`: photographs of rooms of its style (file, title,
  `concept`: whether it is an AI concept visual), shown after the photographs the type already has.
- gallery: photographs of the building and its grounds (file, title, chapter, `concept`), beside the project's own.
- opening: (file, title), the AI film the walkthroughs of the project begin with.
- around: the wide picture of what is round the building, and what its sides are called.
- setting: a drawing of the ground, water and town round the building, for the Studio's 3D building, and
  sky: the sky over it, with the front of the building in the middle.
- views: what is seen from the homes, one picture for each side at some of its floors, day and evening.
  `opens` is the compass direction it opens towards, `marks` the known buildings in it (label, bearing, top:
  degrees above level), `concept` that it was finished by AI to look like a photograph (an AI concept visual),
  `night_floor` the floor the evening picture was made for, when that is another one.
- rooms: photographs of rooms with another side of the building behind the glass: for a photograph's file, by
  view ("TA20-11": the home and floor of one of the views), the file to show the homes that look that way.
- sights: photographic pictures of what is seen, best first: (file, title, `faces`: the sides of the building
  they fit, `floors`: from and to, `concept`: whether it is an AI concept visual and not the brochure's).
- note: what these pictures are, in words a buyer reads.

	bench --site <site> execute primeos.property.project_look.load --kwargs "{'folder': '/path'}"

Run again, it changes the pictures that changed and leaves the rest. A home picture, a photograph or a film
somebody uploaded, a room mark somebody moved and a wide picture of the town that is not an AI one are left as they are.
All of it happens, or none of it.
"""

import hashlib
import json
import os

import frappe
from frappe.utils import cint

from primeos.property import project_book, studio


def read(folder):
	with open(os.path.join(folder, "look.json"), encoding="utf-8") as handle:
		look = json.load(handle)
	files = [f for t in look["types"].values() for f in t["above"] + [h[k] for h in t["homes"] for k in ("day", "night")]]
	files += [t["fly_in"] for t in look["types"].values() if t.get("fly_in")]
	files += [f["file"] for f in [look.get("opening"), *(t.get("walk") for t in look["types"].values())] if f]
	files += [v[k] for v in look["views"] for k in ("day", "night")]
	files += [s["file"] for s in look.get("sights") or []]
	files += [r["file"] for r in [*(look.get("gallery") or []), *(r for t in look["types"].values() for r in t.get("rooms") or [])]]
	seen = {_view_name(v) for v in look["views"]}
	for sides in (look.get("rooms") or {}).values():
		files += sides.values()
		if set(sides) - seen:
			frappe.throw("The look does not hold together: no view " + ", ".join(sorted(set(sides) - seen)[:10]))
	files += [look["around"]["day"]] if look.get("around") else []
	files += [look[k] for k in ("setting", "sky") if look.get(k)]
	gone = [f for f in sorted(set(files)) if os.path.basename(f) != f or not os.path.isfile(os.path.join(folder, f))]
	if gone:
		frappe.throw("The look does not hold together: no file " + ", ".join(gone[:10]))
	return look


def _view_name(view):
	return f"{view['position']}-{view['floor']}"


def load(folder, commit=1, marks=0):
	"""`marks`: put the room marks of the pictures as the look has them now, also on pictures that were
	there before. Without it a mark somebody moved is left where they put it."""
	with open(os.path.join(folder, "project.json"), encoding="utf-8") as handle:
		book = json.load(handle)
	look = read(folder)
	project = frappe.db.get_value("Project", {"project_name": book["project"], "company": book["company"]})
	if not project:
		frappe.throw(f"There is no project {book['project']} here. Load its book first.")
	plate = studio.read_plate(project)
	if not plate:
		frappe.throw(f"{book['project']} has no outline here. Load its book first.")
	try:
		done, old = _load(folder, book, look, project, plate, cint(marks))
	except Exception:
		frappe.db.rollback()
		raise
	if cint(commit):
		frappe.db.commit()
		_delete_unused(project, old)
		frappe.db.commit()
	return done


def _load(folder, book, look, project, plate, marks=0):
	slug = f"{frappe.scrub(book['project']).replace('_', '-')}-look-"
	mine = {f.file_url: f.name for f in frappe.get_all(
		"File", filters={"attached_to_doctype": "Project", "attached_to_name": project, "file_name": ["like", f"{slug}%"]}, fields=["name", "file_url"],
	)}
	named = {frappe.db.get_value("File", name, "file_name"): address for address, name in mine.items()}
	used = {}

	def url(file):
		"""The file on this site. Its name says what is in it, so a picture that changed gets a new address
		and a browser that kept the old one asks again."""
		if file not in used:
			with open(os.path.join(folder, file), "rb") as handle:
				content = handle.read()
			stem, end = os.path.splitext(file)
			name = f"{slug}{stem}-{hashlib.sha1(content).hexdigest()[:8]}{end}"
			used[file] = named.get(name) or next((u for u in mine if u.endswith("/" + name)), None) or frappe.get_doc({
				"doctype": "File", "file_name": name, "attached_to_doctype": "Project", "attached_to_name": project,
				"is_private": 0, "content": content,
			}).insert(ignore_permissions=True).file_url
		return used[file]

	def is_mine(address):
		# a file this site already had under another name keeps that address
		return bool(address) and (f"/{slug}" in address or address in mine)

	def put_film(doc, kind, film, ai, first=False):
		"""Our own film of this kind, put in, changed or taken away; not beside one somebody uploaded, unless
		it is to be the first of several."""
		rows = [r for r in doc.plan_documents if r.view_type == kind and (is_mine(r.attachment) or not first)]
		if any(not is_mine(r.attachment) for r in rows):
			return
		for row in rows[1:] if film else rows:
			doc.remove(row)
		if film:
			row = rows[0] if rows else doc.append("plan_documents", {"view_type": kind, "include_in_client_view": 1})
			row.update({"title": film["title"], "attachment": url(film["file"]), "ai_generated": ai})
			if first:
				doc.plan_documents.sort(key=lambda r: r is not row)
				for n, r in enumerate(doc.plan_documents, 1):
					r.idx = n

	def put_photos(doc, items):
		"""Our own photographs beside those already there: put in, changed or taken away. One of theirs with
		the same name stays, and ours is left out."""
		ours = {r.title: r for r in doc.plan_documents if r.view_type == "Photo" and is_mine(r.attachment)}
		theirs = {r.title for r in doc.plan_documents if r.view_type == "Photo" and not is_mine(r.attachment)}
		for item in items or []:
			if item["title"] in theirs:
				continue
			row = ours.pop(item["title"], None) or doc.append("plan_documents", {"view_type": "Photo", "include_in_client_view": 1})
			row.update({
				"title": item["title"], "chapter": item.get("chapter") or "", "attachment": url(item["file"]),
				"ai_generated": cint(item.get("concept")),
			})
		doc.plan_documents = [r for r in doc.plan_documents if r not in ours.values()]

	names = {t["key"]: t["name"] for t in book["types"]}
	above, changed, left = {}, 0, []
	for key, spec in look["types"].items():
		kind = frappe.db.get_value("Unit Type", {"project": project, "type_name": names[key]})
		if not kind:
			left.append(names[key])
			continue
		above[kind] = [url(f) for f in spec["above"]]
		doc = frappe.get_doc("Unit Type", kind)
		if any(r.view_type == "Cutaway" and not is_mine(r.attachment) for r in doc.plan_documents):
			left.append(names[key])
			continue
		rows = {r.title: r for r in doc.plan_documents if r.view_type == "Cutaway"}
		new, placed = [], []
		for home in spec["homes"]:
			row = rows.pop(home["title"], None)
			if not row:
				row = doc.append("plan_documents", {"title": home["title"], "view_type": "Cutaway", "include_in_client_view": 1})
				new.append((row, home))
			row.attachment, row.night_attachment = url(home["day"]), url(home["night"])
			placed.append((row, home))
		doc.plan_documents = [r for r in doc.plan_documents if r not in rows.values()]
		put_film(doc, "Fly-in", spec.get("fly_in") and {"file": spec["fly_in"], "title": "Coming down to the home"}, 0)
		put_film(doc, "Video", spec.get("walk"), 1)
		put_photos(doc, spec.get("rooms"))
		# a home's own shape says more about it than a room of the show home: it comes first
		order = {id(row): n for n, (row, home) in enumerate(placed)}
		doc.plan_documents.sort(key=lambda r: (r.view_type != "Cutaway", order.get(id(r), 0)))
		for n, row in enumerate(doc.plan_documents, 1):
			row.idx = n
		project_book._save(doc)
		# a picture of the whole of a home on several floors has a mark on each floor, which leads to that floor's own picture
		floors = [row.name for row, home in placed if not home.get("whole")]
		for row, home in (placed if marks else new):
			row.db_set("hotspots", json.dumps(_marks(doc, home["rooms"], floors)), update_modified=False)
		changed += 1

	doc = frappe.get_doc("Project", project)
	if look.get("around"):
		wide = next((r for r in doc.plan_documents if r.view_type == "Panorama"), None)
		if not wide or is_mine(wide.attachment) or wide.ai_generated:
			wide = wide or doc.append("plan_documents", {"view_type": "Panorama", "include_in_client_view": 1})
			wide.update({
				"title": look["around"]["title"], "attachment": url(look["around"]["day"]), "ai_generated": 0,
				"hotspots": json.dumps(look["around"]["sides"]),
			})
	put_film(doc, "Video", look.get("opening"), 1, first=True)
	put_photos(doc, look.get("gallery"))
	for n, row in enumerate(doc.plan_documents, 1):
		row.idx = n
	plate["look"] = {
		"note": look.get("note") or "",
		"setting": url(look["setting"]) if look.get("setting") else None,
		"sky": url(look["sky"]) if look.get("sky") else None,
		"above": above,
		"views": [v | {"day": url(v["day"]), "night": url(v["night"])} for v in look["views"]],
		# by the address of a photograph: the same room as homes that look another way have it, by number of the view
		"rooms": {
			url(file): {n: url(sides[_view_name(v)]) for n, v in enumerate(look["views"]) if _view_name(v) in sides}
			for file, sides in (look.get("rooms") or {}).items() if file in used
		},
		"sights": [
			{"src": url(s["file"]), "title": s["title"], "ai": bool(s.get("concept")), "faces": s["faces"], "floors": s["floors"]}
			for s in look.get("sights") or []
		],
	}
	doc.prime_plate = json.dumps(plate, separators=(",", ":"))
	project_book._save(doc)
	return {"project": project, "types": changed, "left_as_they_are": left, "views": len(look["views"]), "sights": len(look.get("sights") or []), "files": len(used)}, [
		name for address, name in mine.items() if address not in used.values()
	]


def _marks(doc, rooms, floors=()):
	"""The rooms on a picture of the home, each leading to the picture of such a room: the first one with
	the words asked for, the most fitting words first. A mark with `floor` leads to the picture of that
	floor of the home, counted from its lowest."""
	pictures = [(r.title.lower(), r.name) for r in doc.plan_documents if r.view_type == "Photo"]
	out = []
	for room in rooms:
		if "floor" in room:
			target = floors[room["floor"]] if 0 <= room["floor"] < len(floors) else None
		else:
			target = studio.OUTLOOK if studio.OUTLOOK in room["shows"] else next(
				(name for words in room["shows"] for title, name in pictures if words in title), None)
		if target:
			out.append({"x": room["x"], "y": room["y"], "label": room["label"], "target": target})
	return out


def _delete_unused(project, names):
	for name in names:
		address = frappe.db.get_value("File", name, "file_url")
		if address and not any(frappe.db.exists("Plan Document", {field: address}) for field in ("attachment", "night_attachment")):
			frappe.delete_doc("File", name, ignore_permissions=True, force=True)
