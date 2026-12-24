# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""A project loaded from its book (property/project_book.py): what comes in, what is left alone the
second time, what refuses; and what is shown of its outline and its texts."""

import json
import os
import shutil
import tempfile

import frappe
from frappe.tests.utils import FrappeTestCase

from primeos.property import buyer_link, project_book, studio
from primeos.property.test_studio import NO_ROLE, SALES_A, SALES_B, _user

MANAGER = "project-book-manager@primeerp.test"
# the smallest picture there is
DOT = bytes.fromhex(
	"89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360606060000000050001a5f645400000000049454e44ae426082"
)
REAL = os.path.join(frappe.get_app_path("primeos"), "..", "..", "..", "projects", "prime-marina", "project.json")


class TestProjectBook(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		self.company = companies[0]
		_user(SALES_A, ["Sales Executive"], companies[0])
		_user(SALES_B, ["Sales Executive"], companies[1])
		_user(MANAGER, ["Sales Manager"], companies[0])
		_user(NO_ROLE, [])
		tag = self.tag = frappe.generate_hash(length=6).upper()
		self.folder = tempfile.mkdtemp()
		for file in ("a.png", "b.png", "c.png"):
			with open(os.path.join(self.folder, file), "wb") as handle:
				handle.write(DOT)
		square = [[0, 0], [8, 0], [8, 9], [0, 9]]
		self.book = {
			"project": f"Test Book {tag}", "company": self.company, "prefix": f"B{tag}-",
			"profile": {"tagline": "By the water", "about": "One.\n\nTwo.", "website": "www.example.com"},
			"lines": [
				{"part": "Amenities", "section": "Water", "title": "Pool", "detail": ""},
				{"part": "Specification", "section": "Finishes", "title": "Floors", "detail": "Timber"},
			],
			"sun": {"latitude": 6.9, "longitude": 79.8, "time_zone": "Asia/Colombo", "faces": {"Sea": 255}},
			"plate": {
				"up": 255,
				"homes": {
					"T1": {"at": square, "plan": square, "faces": 255},
					"PH1": {"at": square, "faces": 100}, "PH1@4": {"at": square, "faces": 100},
				},
				"structure": [{"kind": "corridor", "floors": [0, 3], "at": square}, {"kind": "lifts", "floors": [4, 4], "at": square}],
			},
			"types": [
				{"name": f"One {tag}", "key": "1", "bedrooms": 1, "bathrooms": 1, "size": 500, "residence_class": "Standard",
					"storeys": 1, "features": ["Living", "Pantry"], "plans": [{"file": "a.png", "title": "Plan"}], "photos": [{"file": "b.png", "title": "Room"}]},
				{"name": f"House {tag}", "key": "P", "bedrooms": 4, "bathrooms": 3, "size": 3000, "residence_class": "Penthouse",
					"storeys": 2, "features": [], "plans": [], "photos": [{"file": "b.png", "title": "Room"}]},
			],
			"homes": [
				{"position": "T1", "tower": "Tower A", "type": "1", "floors": [0, 2], "view": "Sea"},
				{"position": "PH1", "tower": "Tower A", "type": "P", "floors": [3, 3], "view": "Town"},
			],
			"media": [
				{"file": "c.png", "title": "The building", "view_type": "Photo", "chapter": "Outside"},
				{"file": "a.png", "title": "From above", "view_type": "Site Map",
					"hotspots": [{"x": 10, "y": 20, "number": 1, "label": "Pool", "group": "Garden"}]},
			],
		}

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()
		shutil.rmtree(self.folder)

	def write(self):
		with open(os.path.join(self.folder, "project.json"), "w", encoding="utf-8") as handle:
			json.dump(self.book, handle)

	def load(self):
		self.write()
		return project_book.load(self.folder, commit=0)

	def home(self, code):
		return frappe.get_doc("Property Unit", {"unit_code": f"B{self.tag}-{code}"})

	def test_a_project_comes_in_whole(self):
		done = self.load()
		self.assertEqual((done["types"], done["homes"], done["pictures"]), (2, 4, 2))
		codes = frappe.get_all("Property Unit", filters={"project": done["project"]}, pluck="unit_code")
		self.assertEqual({c.split("-", 1)[1] for c in codes}, {"T1-G", "T1-01", "T1-02", "PH1"})
		home = self.home("T1-G")
		self.assertEqual((home.floor_no, home.position, home.view, home.size_sqft), ("0", "T1", "Sea", 500))
		# a brochure says neither the price nor what is sold, and none of it is a sample
		self.assertEqual((home.status, home.list_price or 0, home.is_sample_data), ("Available", 0, 0))
		data = studio.building(done["project"])
		kind = data["unit_types"][self.home("PH1").unit_type]
		self.assertEqual((kind["bathrooms"], kind["storeys"], kind["features"]), (3, 2, []))
		self.assertEqual(data["project"]["plate"]["up"], 255)
		self.assertEqual(data["project"]["profile"]["tagline"], "By the water")
		self.assertEqual([line["title"] for line in data["project"]["profile"]["lines"]], ["Pool", "Floors"])
		above = next(m for m in data["media"] if m["view_type"] == "Site Map")
		self.assertEqual(above["hotspots"][0]["label"], "Pool")

	def test_a_second_time_leaves_what_people_changed(self):
		self.load()
		home = self.home("T1-01")
		home.list_price = 45_000_000
		home.view = "Garden"
		home.save()
		done = self.load()
		self.assertEqual((done["types"], done["homes"], done["pictures"]), (0, 0, 0))
		home.reload()
		self.assertEqual((home.list_price, home.view), (45_000_000, "Garden"))
		# a picture taken down and a type renamed stay that way
		project = frappe.get_doc("Project", done["project"])
		project.plan_documents = project.plan_documents[1:]
		project.save()
		kind = frappe.get_doc("Unit Type", home.unit_type)
		kind.type_name = f"Renamed {self.tag}"
		kind.save()
		done = self.load()
		self.assertEqual((done["types"], done["homes"], done["pictures"]), (0, 0, 0))

	def test_sample_homes_go_but_not_one_with_real_work_on_it(self):
		project = self.load()["project"]
		kind = frappe.get_doc({
			"doctype": "Unit Type", "type_name": f"Sample {self.tag}", "project": project, "kind": "Apartment",
			"size_sqft": 700, "bedrooms": 2, "unit_count": 1, "is_sample_data": 1,
		}).insert()
		sample = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"S{self.tag}", "project": project, "company": self.company,
			"unit_type": kind.name, "floor_no": "1", "is_sample_data": 1,
		}).insert()
		frappe.db.set_value("Property Unit", sample.name, "is_sample_data", 1)
		visit = frappe.get_doc({
			"doctype": "Site Visit", "property_unit": sample.name, "project": project, "visitor_name": "A visitor",
			"scheduled_on": frappe.utils.add_days(frappe.utils.now_datetime(), 1),
		})
		visit.flags.ignore_mandatory = True
		visit.insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			project_book._sample_goes(project)
		frappe.delete_doc("Site Visit", visit.name, force=1)
		# a picture staff put on the project stays, marked AI or not; the sample's own goes
		frappe.db.delete("Plan Document", {"parent": project})
		doc = frappe.get_doc("Project", project)
		for title, url in (("Ours", "/files/ours.jpg"), ("Sample", "/files/prime-marina-pm-401.jpg")):
			doc.append("plan_documents", {"title": title, "view_type": "Photo", "attachment": url, "ai_generated": 1})
		doc.save()
		# a home somebody made their own, and a picture they put on a sample type, stop it
		sample.reload()
		own = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"OWN{self.tag}", "project": project, "company": self.company,
			"unit_type": kind.name, "floor_no": "1",
		}).insert()
		with self.assertRaises(frappe.ValidationError) as refused:
			project_book._sample_goes(project)
		self.assertIn(own.unit_code, str(refused.exception))
		own.delete()
		kind.append("plan_documents", {"title": "Our photo", "view_type": "Photo", "attachment": "/files/our-room.jpg"})
		kind.save()
		with self.assertRaises(frappe.ValidationError) as refused:
			project_book._sample_goes(project)
		self.assertIn("Our photo", str(refused.exception))
		kind.plan_documents = []
		kind.save()
		photo = frappe.get_doc({
			"doctype": "File", "file_name": f"prime-marina-pm-1-{self.tag}.png", "is_private": 0, "content": DOT + self.tag.encode(),
			"attached_to_doctype": "Unit Type", "attached_to_name": kind.name,
		}).insert()
		report, files = project_book._sample_goes(project)
		self.assertEqual((report["sample_homes_removed"], report["sample_pictures_removed"]), (1, 1))
		self.assertEqual([r.title for r in frappe.get_doc("Project", project).plan_documents], ["Ours"])
		# its file is still on the disk: it goes only once everything is kept
		self.assertIn(photo.name, files)
		self.assertTrue(os.path.exists(photo.get_full_path()))
		project_book._delete_files(files)
		self.assertFalse(os.path.exists(photo.get_full_path()))
		self.assertFalse(frappe.db.exists("Unit Type", kind.name))
		self.assertTrue(self.home("T1-01").name)

	def test_a_book_that_does_not_hold_together_changes_nothing(self):
		for spoil, says in (
			(lambda b: b["media"].append({"file": "missing.png", "title": "x", "view_type": "Photo"}), "missing.png"),
			(lambda b: b["media"].append({"file": "../a.png", "title": "x", "view_type": "Photo"}), "../a.png"),
			(lambda b: b["homes"][0].update(type="9"), "no type 9"),
			(lambda b: b["plate"]["homes"].pop("PH1@4"), "PH1@4"),
			(lambda b: b["homes"].append(dict(b["homes"][0])), "same number"),
		):
			whole = json.loads(json.dumps(self.book))
			spoil(self.book)
			with self.assertRaises(frappe.ValidationError) as refused:
				self.load()
			self.assertIn(says, str(refused.exception))
			self.book = whole
		self.assertFalse(frappe.db.exists("Project", {"project_name": self.book["project"]}))

	def test_a_buyer_sees_where_the_home_is_and_nothing_of_the_others(self):
		self.load()
		home = self.home("PH1")
		frappe.set_user(SALES_A)
		token = buyer_link.create(property_unit=home.name, buyer_name="A Buyer")["path"].rsplit("/", 1)[1]
		frappe.set_user("Guest")
		answer = buyer_link.home(token)
		at = answer["home"]["on_plate"]
		self.assertEqual((at["position"], at["up"], list(at["homes"])), ("PH1", 255, ["PH1"]))
		self.assertEqual([s["kind"] for s in at["structure"]], ["corridor"])
		# the way it looks comes from its own outline: its view has no direction
		self.assertEqual(answer["home"]["sun"]["faces"], 100)
		self.assertEqual((answer["home"]["storeys"], answer["home"]["bathrooms"]), (2, 3))
		self.assertEqual(answer["project"]["storeys"], 4)
		self.assertEqual(answer["project"]["profile"]["tagline"], "By the water")
		self.assertNotIn("T1", json.dumps(answer["home"]))

	def test_who_may_write_the_texts(self):
		project = self.load()["project"]
		lines = [{"part": "Facts", "section": "Here", "title": " 12 ", "detail": "floors"}, {"part": "Facts", "title": ""}]
		frappe.set_user(MANAGER)
		saved = studio.save_profile(project, json.dumps({"tagline": "New", "owner": "x"}), json.dumps(lines))
		self.assertEqual((saved["tagline"], saved["about"]), ("New", "One.\n\nTwo."))
		self.assertEqual(saved["lines"], [{"part": "Facts", "section": "Here", "title": "12", "detail": "floors"}])
		with self.assertRaises(frappe.ValidationError):
			studio.save_profile(project, "{}", json.dumps([{"part": "Other", "title": "x"}]))
		with self.assertRaises(frappe.ValidationError) as refused:
			studio.save_profile(project, "{}", json.dumps([{"part": "Team", "section": "Architect", "title": "", "detail": "Somebody"}]))
		self.assertIn("Somebody", str(refused.exception))
		for user in (SALES_A, SALES_B, NO_ROLE):
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError, msg=user):
				studio.save_profile(project, json.dumps({"tagline": "Mine"}), "[]")

	def test_prime_marinas_own_book(self):
		if not os.path.exists(REAL):
			self.skipTest("the book is kept beside the app, not in it")
		with open(REAL, encoding="utf-8") as handle:
			book = json.load(handle)
		homes = project_book.homes_of(book)
		self.assertEqual((len(homes), len({code for code, *_ in homes})), (653, 653))
		kinds = {t["key"]: t for t in book["types"]}
		at = {}
		for code, floor, home in homes:
			for level, key in studio.plate_levels(home["position"], floor, kinds[home["type"]]["storeys"]):
				self.assertIn(key, book["plate"]["homes"], code)
				at.setdefault((home["tower"], level), []).append(home["position"])
		# no place is two homes on one floor
		for level, places in at.items():
			self.assertEqual(len(places), len(set(places)), level)
		self.assertTrue({h["view"] for h in book["homes"]} <= set(book["sun"]["faces"]) | {"Courtyard and pools", "Courtyard and waterfront"})
