# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""The computer pictures of a project (property/project_look.py): what comes in, what is left alone when
it is loaded again, and which view each home gets."""

import json
import os

import frappe

from primeos.property import buyer_link, project_book, project_look, studio
from primeos.property.test_project_book import DOT, TestProjectBook as Book


class TestProjectLook(Book):
	def setUp(self):
		super().setUp()
		self.book["plate"]["homes"]["T2"] = {"at": [[20, 0], [28, 0], [28, 9], [20, 9]], "faces": 100}
		self.book["homes"].append({"position": "T2", "tower": "Tower A", "type": "1", "floors": [1, 1], "view": "Town"})
		self.look = {
			"note": "Made on a computer.",
			"types": {
				"1": {"above": ["above.png"], "homes": [{"title": "Furnished home", "day": "day.png", "night": "night.png", "rooms": [
					{"x": 40, "y": 50, "label": "Living room", "shows": ["living room", "room"]},
					{"x": 20, "y": 60, "label": "Balcony", "shows": ["outlook"]},
					{"x": 60, "y": 60, "label": "Cellar", "shows": ["cellar"]},
				]}]},
			},
			"around": {"title": "All round", "day": "around.png", "sides": [{"x": 50, "label": "Sea", "views": ["Sea"]}]},
			"setting": "place.glb", "sky": "sky.png",
			"views": [
				{"position": "T1", "floor": 0, "faces": 255, "span": 170, "at": [4, 1], "day": "low.png", "night": "low-e.png"},
				{"position": "T1", "floor": 9, "faces": 255, "span": 170, "at": [4, 1], "day": "high.png", "night": "high-e.png"},
				{"position": "T2", "floor": 1, "faces": 100, "span": 170, "at": [24, 1], "day": "town.png", "night": "town-e.png",
					"opens": 60, "marks": [{"label": "Lotus Tower", "bearing": 60, "top": 8}]},
			],
		}
		self.files = ["above.png", "day.png", "night.png", "around.png", "sky.png", "low.png", "low-e.png", "high.png", "high-e.png", "town.png", "town-e.png"]
		for n, file in enumerate(self.files):
			self.put(file, DOT + bytes([n]))
		self.put("place.glb", b"glTF-test")

	def put(self, file, content):
		with open(os.path.join(self.folder, file), "wb") as handle:
			handle.write(content)

	def dress(self):
		self.write()
		with open(os.path.join(self.folder, "look.json"), "w", encoding="utf-8") as handle:
			json.dump(self.look, handle)
		return project_look.load(self.folder, commit=0)

	def kind(self):
		return frappe.get_doc("Unit Type", self.home("T1-G").unit_type)

	def test_the_pictures_come_in(self):
		project = self.load()["project"]
		done = self.dress()
		self.assertEqual((done["types"], done["views"], done["left_as_they_are"]), (1, 3, []))
		first = self.kind().plan_documents[0]
		self.assertEqual((first.view_type, first.title, first.ai_generated, first.include_in_client_view), ("Cutaway", "Furnished home", 0, 1))
		self.assertTrue(first.night_attachment)
		data = studio.building(project)
		kind = self.home("T1-G").unit_type
		look = data["project"]["plate"]["look"]
		self.assertTrue(look["setting"].endswith(".glb"))
		self.assertEqual(len(look["above"][kind]), 1)
		# the marks lead to the picture of such a room, or to the view; one with no picture is not there
		marks = next(m for m in data["unit_types"][kind]["media"] if m["view_type"] == "Cutaway")["hotspots"]
		photo = next(r.name for r in self.kind().plan_documents if r.view_type == "Photo")
		self.assertEqual([(m["label"], m["target"]) for m in marks], [("Living room", photo), ("Balcony", "outlook")])
		wide = next(m for m in data["media"] if m["view_type"] == "Panorama")
		self.assertEqual((wide["ai_generated"], wide["hotspots"][0]["views"]), (False, ["Sea"]))

	def test_each_home_sees_its_own_side_from_near_its_own_floor(self):
		project = self.load()["project"]
		self.dress()
		data = studio.building(project)
		views = data["project"]["plate"]["look"]["views"]
		seen = {u["unit_code"].split("-", 1)[1]: u["outlook"] for u in data["units"]}
		self.assertEqual((seen["T1-G"], seen["T1-02"], seen["T2"]), (0, 0, 2))
		plate = studio.read_plate(project)
		self.assertEqual(studio.outlook_of(plate, "T1", 8), 1)
		self.assertIsNone(studio.outlook_of(plate, "T9", 1))
		self.assertIsNone(studio.outlook_of(plate, "T1", None))
		self.assertIsNone(studio.outlook_of(None, "T1", 1))
		self.assertEqual(views[seen["T2"]]["position"], "T2")

	def test_the_buyers_page_has_the_view_of_that_home_only(self):
		self.load()
		self.dress()
		frappe.set_user("Administrator")
		path = buyer_link.create(self.home("T2").name, "Test Buyer")["path"]
		frappe.set_user("Guest")
		page = buyer_link.home(path.rsplit("/", 1)[-1])
		self.assertIn("-town-", page["home"]["outlook"]["day"])
		self.assertEqual(page["home"]["outlook"]["note"], "Made on a computer.")
		# a buyer's view opens towards the skyline too, with its known buildings named
		self.assertEqual(page["home"]["outlook"]["opens"], 60)
		self.assertEqual([m["label"] for m in page["home"]["outlook"]["marks"]], ["Lotus Tower"])
		self.assertNotIn("-low-", json.dumps(page, default=str))
		marks = next(m for m in page["home"]["media"] if m["view_type"] == "Cutaway")["hotspots"]
		self.assertIn("outlook", [m["target"] for m in marks])

	def test_the_photographic_pictures_go_by_side_and_height(self):
		self.look["sights"] = [
			{"file": "low.png", "title": "The garden", "faces": [255], "floors": [0, 1]},
			{"file": "high.png", "title": "The sea", "faces": [255, 100], "floors": [2, 40], "concept": True},
			{"file": "town.png", "title": "The town", "faces": [100], "floors": [0, 40]},
		]
		project = self.load()["project"]
		self.assertEqual(self.dress()["sights"], 3)
		seen = {u["unit_code"].split("-", 1)[1]: u["sights"] for u in studio.building(project)["units"]}
		self.assertEqual((seen["T1-G"], seen["T1-02"], seen["T2"]), ([0], [1], [2]))
		plate = studio.read_plate(project)
		self.assertEqual(studio.sights_of(plate, "T2", 5), [1, 2])
		self.assertEqual([studio.sights_of(*a) for a in ((plate, "T9", 1), (plate, "T1", None), (None, "T1", 1))], [[], [], []])
		link = buyer_link.create(self.home("T1-02").name, "Test Buyer")["path"]
		frappe.set_user("Guest")
		shown = buyer_link.home(link.rsplit("/", 1)[-1])["home"]["sights"]
		frappe.set_user("Administrator")
		self.assertEqual([(s["title"], s["ai"]) for s in shown], [("The sea", True)])
		self.assertEqual(set(shown[0]), {"src", "title", "ai"})

	def test_again_it_changes_what_changed_and_keeps_what_people_did(self):
		project = self.load()["project"]
		self.dress()
		row = self.kind().plan_documents[0]
		studio.save_room_pins(self.kind().name, row.name, [{"x": 5, "y": 5, "label": "Out there", "target": "outlook"}])
		before = {r.title: r.attachment for r in self.kind().plan_documents}
		night = row.night_attachment
		self.put("day.png", DOT + b"new")
		self.dress()
		after = self.kind().plan_documents[0]
		self.assertNotEqual(after.attachment, before["Furnished home"])
		self.assertEqual(after.night_attachment, night)
		self.assertEqual([m["label"] for m in json.loads(after.hotspots)], ["Out there"])
		self.assertEqual(len([r for r in self.kind().plan_documents if r.view_type == "Cutaway"]), 1)
		# the book loaded again does not lose them either
		project_book.load(self.folder, commit=0)
		self.assertEqual(len(studio.read_plate(project)["look"]["views"]), 3)

	def test_asked_to_it_puts_the_marks_again(self):
		self.load()
		self.dress()
		row = self.kind().plan_documents[0]
		studio.save_room_pins(self.kind().name, row.name, [{"x": 5, "y": 5, "label": "Out there", "target": "outlook"}])
		self.look["types"]["1"]["homes"][0]["rooms"][0]["label"] = "Sitting room"
		self.dress()
		self.assertEqual([m["label"] for m in json.loads(self.kind().plan_documents[0].hotspots)], ["Out there"])
		project_look.load(self.folder, commit=0, marks=1)
		self.assertEqual([m["label"] for m in json.loads(self.kind().plan_documents[0].hotspots)], ["Sitting room", "Balcony"])

	def test_a_home_on_several_floors_is_shown_whole_first(self):
		self.load()
		self.dress()
		homes = self.look["types"]["1"]["homes"]
		homes[0]["title"] = "Furnished home, level 1"
		homes.append({"title": "Furnished home, level 2", "day": "day.png", "night": "night.png", "rooms": [{"x": 30, "y": 30, "label": "Bedroom 2", "shows": ["room"]}]})
		homes.insert(0, {"title": "The whole home", "whole": 1, "day": "day.png", "night": "night.png", "rooms": [
			{"x": 50, "y": 80, "label": "First floor", "floor": 0}, {"x": 50, "y": 30, "label": "Second floor", "floor": 1}, {"x": 50, "y": 5, "label": "Roof", "floor": 2}]})
		self.dress()
		rows = [r for r in self.kind().plan_documents if r.view_type == "Cutaway"]
		self.assertEqual([r.title for r in rows], ["The whole home", "Furnished home, level 1", "Furnished home, level 2"])
		self.assertEqual([r.idx for r in rows], [1, 2, 3])
		# each floor's mark leads to that floor's own picture; a floor that is not there has no mark
		self.assertEqual([(m["label"], m["target"]) for m in json.loads(rows[0].hotspots)], [("First floor", rows[1].name), ("Second floor", rows[2].name)])
		# and nobody can lose them by moving a room mark: the room marks are of a floor's picture
		self.assertEqual([m["label"] for m in json.loads(rows[2].hotspots)], ["Bedroom 2"])

	def test_photographs_of_rooms_and_of_the_building_come_in_beside_their_own(self):
		project = self.load()["project"]
		self.put("room.png", DOT + b"room"); self.put("pool.png", DOT + b"pool")
		theirs = [r.title for r in self.kind().plan_documents if r.view_type == "Photo"]
		self.look["types"]["1"]["rooms"] = [
			{"file": "room.png", "title": "Bathroom with a view", "concept": 1},
			{"file": "room.png", "title": theirs[0], "concept": 1},
		]
		self.look["gallery"] = [{"file": "pool.png", "title": "The pool at night", "chapter": "Pool", "concept": 1}]
		self.dress()
		photos = [r for r in self.kind().plan_documents if r.view_type == "Photo"]
		# theirs first and untouched; ours after, said to be a concept; one of ours with their name is left out
		self.assertEqual([r.title for r in photos], [*theirs, "Bathroom with a view"])
		self.assertEqual([r.ai_generated for r in photos], [*[0] * len(theirs), 1])
		pool = next(r for r in frappe.get_doc("Project", project).plan_documents if r.title == "The pool at night")
		self.assertEqual((pool.view_type, pool.chapter, pool.ai_generated), ("Photo", "Pool", 1))
		# again: no second copy; taken out of the look, ours go and theirs stay
		self.dress()
		self.assertEqual(len([r for r in self.kind().plan_documents if r.view_type == "Photo"]), len(theirs) + 1)
		self.look["types"]["1"].pop("rooms"); self.look.pop("gallery")
		self.dress()
		self.assertEqual([r.title for r in self.kind().plan_documents if r.view_type == "Photo"], theirs)
		self.assertFalse([r for r in frappe.get_doc("Project", project).plan_documents if r.title == "The pool at night"])

	def test_a_room_has_the_homes_own_side_behind_the_glass(self):
		project = self.load()["project"]
		for file in ("room.png", "room-low.png", "room-town.png", "other.png"):
			self.put(file, DOT + file.encode())
		self.look["types"]["1"]["rooms"] = [
			{"file": "room.png", "title": "Bathroom with a view", "concept": 1}, {"file": "other.png", "title": "The hall", "concept": 1},
		]
		self.look["rooms"] = {"room.png": {"T1-0": "room-low.png", "T2-1": "room-town.png"}}
		self.dress()
		plate = studio.read_plate(project)
		here = next(r.attachment for r in self.kind().plan_documents if r.title == "Bathroom with a view")
		# the nearest view on its own side that the room has: from the ninth floor there is none, so the low one
		self.assertEqual(studio.looks_of(plate, "T1", 9), [1, 0])
		self.assertIn("-room-low-", studio.room_as_seen(plate, here, [1, 0]))
		self.assertIn("-room-town-", studio.room_as_seen(plate, here, studio.looks_of(plate, "T2", 1)))
		self.assertEqual(studio.room_as_seen(plate, here, []), here)
		self.assertEqual(studio.room_as_seen(plate, "/files/theirs.png", [0]), "/files/theirs.png")
		units = {u["unit_code"].split("-", 1)[1]: u["looks"] for u in studio.building(project)["units"]}
		self.assertEqual((units["T1-G"], units["T2"]), ([0, 1], [2]))
		# the buyer gets the room as their own home has it, and not the other side's; a room without another is as it is
		path = buyer_link.create(self.home("T2").name, "Test Buyer")["path"]
		frappe.set_user("Guest")
		media = {m["title"]: m for m in buyer_link.home(path.rsplit("/", 1)[-1])["home"]["media"]}
		frappe.set_user("Administrator")
		self.assertIn("-room-town-", media["Bathroom with a view"]["url"])
		self.assertTrue(media["Bathroom with a view"]["ai_generated"])
		self.assertIn("-other-", media["The hall"]["url"])
		# loaded again, the pictures behind the glass stay on the site; a side that is no view stops it
		self.dress()
		self.assertTrue(frappe.db.exists("File", {"file_url": studio.room_as_seen(studio.read_plate(project), here, [0])}))
		self.look["rooms"]["room.png"]["T5-3"] = "room-low.png"
		self.assertRaisesRegex(frappe.ValidationError, "T5-3", self.dress)

	def test_a_picture_somebody_put_there_stays(self):
		self.load()
		doc = self.kind()
		doc.append("plan_documents", {"title": "Ours", "view_type": "Cutaway", "attachment": "/files/ours.png"})
		doc.save()
		done = self.dress()
		self.assertEqual((done["types"], done["left_as_they_are"]), (0, [doc.type_name]))
		self.assertEqual([r.title for r in self.kind().plan_documents if r.view_type == "Cutaway"], ["Ours"])

	def test_the_films_come_in_and_one_of_theirs_stays(self):
		project = self.load()["project"]
		spec = self.look["types"]["1"]
		spec["fly_in"], spec["walk"] = "down.mp4", {"file": "walk.mp4", "title": "From the living room"}
		self.look["opening"] = {"file": "opening.mp4", "title": "Arriving"}
		for file in ("down.mp4", "walk.mp4", "opening.mp4"):
			self.put(file, b"film " + file.encode())
		self.dress()
		def films(doc):
			return {r.view_type: (r.title, r.ai_generated) for r in doc.plan_documents if r.view_type in ("Video", "Fly-in")}
		self.assertEqual(films(self.kind()), {"Fly-in": ("Coming down to the home", 0), "Video": ("From the living room", 1)})
		self.assertEqual(films(frappe.get_doc("Project", project)), {"Video": ("Arriving", 1)})
		self.assertEqual(self.kind().plan_documents[0].view_type, "Cutaway")
		# one somebody uploaded is not touched, and none of ours is put beside it
		doc = self.kind()
		row = next(r for r in doc.plan_documents if r.view_type == "Video")
		row.update({"title": "Ours", "attachment": "/files/ours.mp4", "ai_generated": 0})
		doc.save()
		del spec["fly_in"]
		self.dress()
		self.assertEqual(films(self.kind()), {"Video": ("Ours", 0)})
		# the arrival comes first, beside a film of theirs, and only once however often it is loaded
		doc = frappe.get_doc("Project", project)
		doc.append("plan_documents", {"title": "Their film", "view_type": "Video", "attachment": "/files/theirs.mp4"})
		doc.plan_documents.sort(key=lambda r: r.title != "Their film")
		for n, r in enumerate(doc.plan_documents, 1):
			r.idx = n
		doc.save()
		self.dress()
		self.dress()
		theirs = [r.title for r in frappe.get_doc("Project", project).plan_documents if r.view_type == "Video"]
		self.assertEqual(theirs, ["Arriving", "Their film"])

	def test_a_missing_picture_stops_it_before_anything_is_touched(self):
		self.load()
		os.remove(os.path.join(self.folder, "town.png"))
		self.assertRaisesRegex(frappe.ValidationError, "town.png", self.dress)
		self.assertFalse([r for r in self.kind().plan_documents if r.view_type == "Cutaway"])

	def test_a_mark_for_the_view_needs_a_view(self):
		self.load()
		doc = self.kind()
		doc.append("plan_documents", {"title": "Ours", "view_type": "Cutaway", "attachment": "/files/ours.png"})
		doc.save()
		self.assertRaises(frappe.ValidationError, studio.save_room_pins, doc.name, doc.plan_documents[-1].name, [{"x": 5, "y": 5, "target": "outlook"}])


# the book's own tests are run in their own module
for name in [n for n in dir(Book) if n.startswith("test_")]:
	setattr(TestProjectLook, name, None)
del Book
