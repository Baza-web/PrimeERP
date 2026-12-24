# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""Studio (property/studio.py): the inventory it shows, who may see it, and who may change it."""

import hashlib
import io
import json

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate
from PIL import Image
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request, Response

from primeos.property import studio

SALES_A = "test_studio_sales_a@primelands.test"
SALES_B = "test_studio_sales_b@primelands.test"
MANAGER = "test_studio_manager@primelands.test"
NO_ROLE = "test_studio_norole@primelands.test"


def _content(name):
	"""A real (tiny) image for image names, since Frappe opens uploaded images; text otherwise."""
	extension = name.rsplit(".", 1)[-1].lower()
	if extension not in ("jpg", "jpeg", "png"):
		return b"studio test " + name.encode()
	out = io.BytesIO()
	# A different picture per name: Frappe stores identical content once, under one URL.
	colour = tuple(hashlib.md5(name.encode()).digest()[:3])
	Image.new("RGB", (4, 2), colour).save(out, "PNG" if extension == "png" else "JPEG")
	return out.getvalue()


def _user(email, roles, company=None):
	if not frappe.db.exists("User", email):
		frappe.get_doc({
			"doctype": "User", "email": email, "first_name": "Studio Test", "send_welcome_email": 0,
		}).insert(ignore_permissions=True)
	user = frappe.get_doc("User", email)
	user.set("roles", [])
	user.save(ignore_permissions=True)
	if roles:
		user.add_roles(*roles)
	for name in frappe.get_all("User Permission", filters={"user": email}, pluck="name"):
		frappe.delete_doc("User Permission", name, force=True, ignore_permissions=True)
	if company:
		frappe.get_doc({
			"doctype": "User Permission", "user": email, "allow": "Company", "for_value": company,
		}).insert(ignore_permissions=True)


class TestStudio(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		cls.company_a, cls.company_b = companies[0], companies[1]

	def setUp(self):
		frappe.set_user("Administrator")
		_user(SALES_A, ["Sales Executive"], self.company_a)
		_user(SALES_B, ["Sales Executive"], self.company_b)
		_user(MANAGER, ["Sales Manager", "Projects Manager"], self.company_a)
		_user(NO_ROLE, [])
		self.made = []
		tag = frappe.generate_hash(length=6)
		self.tag = tag
		self.project = self.make({"doctype": "Project", "project_name": f"Test Studio A {tag}", "company": self.company_a})
		self.project_b = self.make({"doctype": "Project", "project_name": f"Test Studio B {tag}", "company": self.company_b})
		self.one_bed = self.make({
			"doctype": "Unit Type", "type_name": f"Test Studio 1BR {tag}", "project": self.project.name,
			"kind": "Apartment", "size_sqft": 650, "bedrooms": 1, "unit_count": 3,
		})
		self.penthouse = self.make({
			"doctype": "Unit Type", "type_name": f"Test Studio Penthouse {tag}", "project": self.project.name,
			"kind": "Apartment", "size_sqft": 2400, "bedrooms": 4, "unit_count": 1,
		})
		self.u_21a = self.unit("21A", floor_no="21", unit_type=self.one_bed.name, list_price=19_500_000)
		self.u_21b = self.unit("21B", floor_no=" 21 ", unit_type=self.one_bed.name, list_price=20_000_000)
		self.u_g = self.unit("G1", floor_no="0", unit_type=self.one_bed.name, list_price=15_000_000)
		self.u_ph = self.unit("PH", floor_no="30", tower=" East ", unit_type=self.penthouse.name, list_price=96_000_000)
		self.u_loose = self.unit("X1")
		frappe.db.set_value("Property Unit", self.u_21b.name, "status", "Sold")
		self.unit_b = self.make({
			"doctype": "Property Unit", "unit_code": f"TSB-{tag}", "project": self.project_b.name,
			"company": self.company_b, "floor_no": "3", "list_price": 1_000_000,
		})

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.local.request = None
		for doctype, name in [(d.doctype, d.name) for d in reversed(self.made)]:
			if frappe.db.exists(doctype, name):
				frappe.delete_doc(doctype, name, force=True, ignore_permissions=True)

	def make(self, data, **kwargs):
		doc = frappe.get_doc(data).insert(**kwargs)
		self.made.append(doc)
		return doc

	def unit(self, code, **fields):
		return self.make({
			"doctype": "Property Unit", "unit_code": f"TS{self.tag}-{code}", "project": self.project.name,
			"company": self.company_a, **fields,
		})

	def upload(self, name, doctype, docname, private=1):
		return self.make({
			"doctype": "File", "file_name": f"{self.tag}-{name}", "content": _content(name),
			"is_private": private, "attached_to_doctype": doctype, "attached_to_name": docname,
		}, ignore_permissions=True)

	def as_user(self, user, fn, *args, **kwargs):
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def mine(self, rows):
		return next(r for r in rows if r["name"] == self.project.name)

	# ---- reading -------------------------------------------------------------------------

	def test_projects_counts_the_live_inventory(self):
		# A salesperson cannot read ERPNext's Project doctype, and still sees the projects on sale.
		self.assertFalse(frappe.has_permission("Project", "read", user=SALES_A))
		row = self.mine(self.as_user(SALES_A, studio.projects))
		self.assertEqual(
			(row["total"], row["available"], row["reserved"], row["sold"], row["floors"]), (5, 4, 0, 1, 2)
		)
		self.assertEqual(row["project_name"], self.project.project_name)

	def test_handed_over_units_count_as_sold(self):
		frappe.db.set_value("Property Unit", self.u_g.name, "status", "Handed Over")
		row = self.mine(self.as_user(SALES_A, studio.projects))
		self.assertEqual((row["available"], row["sold"]), (3, 2))

	def test_other_companys_projects_are_not_listed_or_opened(self):
		names = [r["name"] for r in self.as_user(SALES_A, studio.projects)]
		self.assertIn(self.project.name, names)
		self.assertNotIn(self.project_b.name, names)
		with self.assertRaises(frappe.PermissionError):
			self.as_user(SALES_A, studio.building, self.project_b.name)
		with self.assertRaises(frappe.PermissionError):
			self.as_user(SALES_A, studio.projects, self.company_b)

	def test_needs_access_to_the_inventory(self):
		for call in (lambda: studio.projects(), lambda: studio.building(self.project.name)):
			with self.assertRaises(frappe.PermissionError):
				self.as_user(NO_ROLE, call)

	def test_building_returns_units_with_their_floor_and_type(self):
		data = self.as_user(SALES_A, studio.building, self.project.name)
		units = {u["name"]: u for u in data["units"]}
		self.assertEqual(len(units), 5)
		self.assertEqual(units[self.u_21a.name]["floor_no"], 21)
		self.assertEqual(units[self.u_21b.name]["floor_no"], 21)  # entered as " 21 "
		self.assertEqual(units[self.u_21b.name]["status"], "Sold")
		self.assertEqual(units[self.u_g.name]["floor_no"], 0)  # the ground floor is a real floor
		self.assertIsNone(units[self.u_loose.name]["floor_no"])  # not placed is not floor 0
		self.assertEqual(units[self.u_ph.name]["tower"], "East")
		self.assertEqual(units[self.u_21a.name]["list_price"], 19_500_000)
		penthouse = data["unit_types"][self.penthouse.name]
		self.assertEqual((penthouse["bedrooms"], penthouse["size_sqft"]), (4, 2400))
		self.assertEqual(data["project"]["currency"], frappe.db.get_value("Company", self.company_a, "default_currency"))
		self.assertEqual(data["can_manage"], {"project": False, "unit_type": False, "unit": False, "profile": False})

	def test_a_home_carries_what_it_looks_out_on(self):
		frappe.db.set_value("Property Unit", self.u_21a.name, "view", " Marina view ")
		units = {u["name"]: u for u in self.as_user(SALES_A, studio.building, self.project.name)["units"]}
		self.assertEqual(units[self.u_21a.name]["view"], "Marina view")
		self.assertIsNone(units[self.u_21b.name]["view"])  # not said is not made up

	def test_floor_must_be_a_whole_number(self):
		for bad in ("21st", "2.5", "top", "1234"):
			with self.subTest(floor=bad), self.assertRaises(frappe.ValidationError):
				self.unit(f"BAD{bad}", floor_no=bad)
		self.assertEqual(frappe.db.get_value("Property Unit", self.u_21b.name, "floor_no"), "21")
		self.assertEqual(frappe.db.get_value("Property Unit", self.u_ph.name, "tower"), "East")

	# ---- media ---------------------------------------------------------------------------

	def test_manager_adds_media_and_everyone_with_the_inventory_sees_it(self):
		plan = self.upload("level.png", "Project", self.project.name)
		tour = self.upload("living.jpg", "Unit Type", self.one_bed.name)
		self.as_user(MANAGER, studio.add_media, "Project", self.project.name, "Levels 5 to 29", "Plan", plan.file_url, 5, 29)
		self.as_user(MANAGER, studio.add_media, "Unit Type", self.one_bed.name, " Living room ", "360 Tour", tour.file_url)

		data = self.as_user(SALES_A, studio.building, self.project.name)
		level = data["media"][0]
		self.assertEqual((level["title"], level["view_type"], level["floor_from"], level["floor_to"]), ("Levels 5 to 29", "Plan", 5, 29))
		self.assertIn("primeos.property.studio.media_file", level["url"])  # private: served by the Studio
		room = data["unit_types"][self.one_bed.name]["media"][0]
		self.assertEqual((room["title"], room["view_type"], room["hotspots"]), ("Living room", "360 Tour", []))
		self.assertTrue(self.as_user(MANAGER, studio.building, self.project.name)["can_manage"]["project"])

	def test_only_someone_who_may_edit_the_record_changes_its_media(self):
		photo = self.upload("front.jpg", "Project", self.project.name)
		with self.assertRaises(frappe.PermissionError):
			self.as_user(SALES_A, studio.add_media, "Project", self.project.name, "Front", "Photo", photo.file_url)
		row = self.as_user(MANAGER, studio.add_media, "Project", self.project.name, "Front", "Photo", photo.file_url)
		with self.assertRaises(frappe.PermissionError):
			self.as_user(SALES_A, studio.remove_media, "Project", self.project.name, row)
		with self.assertRaises(frappe.PermissionError):
			self.as_user(SALES_A, studio.save_hotspots, self.one_bed.name, "x", "[]")
		self.assertEqual(self.mine(self.as_user(SALES_A, studio.projects))["cover"].split("row=")[1], row)
		self.as_user(MANAGER, studio.remove_media, "Project", self.project.name, row)
		self.assertEqual(self.as_user(SALES_A, studio.building, self.project.name)["media"], [])

	def test_add_media_refuses_what_it_cannot_show(self):
		photo = self.upload("front.jpg", "Project", self.project.name)
		elsewhere = self.upload("secret.jpg", "Project", self.project_b.name)
		text = self.upload("notes.txt", "Project", self.project.name)
		add = lambda *args: self.as_user(MANAGER, studio.add_media, "Project", self.project.name, *args)  # noqa: E731
		for args, message in (
			(("", "Photo", photo.file_url), "Give this a title"),
			(("Tour", "360 Tour", photo.file_url), "cannot be added"),
			(("Elsewhere", "Photo", elsewhere.file_url), "Upload the file here first"),
			(("Made up", "Photo", "/private/files/not-a-file.jpg"), "Upload the file here first"),
			(("Notes", "Photo", text.file_url), "must be one of"),
			(("Model", "3D Model", photo.file_url), "must be one of"),
			(("Plan", "Plan", photo.file_url, "5th"), "whole number"),
			(("Plan", "Plan", photo.file_url, 9, 4), "cannot be below"),
			(("Plan", "Plan", photo.file_url, None, 4), "first floor"),
		):
			with self.subTest(args=args):
				with self.assertRaises(frappe.ValidationError) as ctx:
					add(*args)
				self.assertIn(message, str(ctx.exception))
		with self.assertRaises(frappe.ValidationError):
			self.as_user(MANAGER, studio.add_media, "Customer", "x", "T", "Photo", photo.file_url)
		self.assertEqual(self.as_user(SALES_A, studio.building, self.project.name)["media"], [])

	def test_films_panoramas_and_ai_visuals_are_labelled(self):
		film = self.upload("walk.mp4", "Unit Type", self.one_bed.name)
		wide = self.upload("view.jpg", "Unit Type", self.one_bed.name)
		real = self.upload("real.jpg", "Unit Type", self.one_bed.name)
		add = lambda *args, **kw: self.as_user(MANAGER, studio.add_media, "Unit Type", self.one_bed.name, *args, **kw)  # noqa: E731
		add("Walkthrough", "Video", film.file_url, ai_generated=1)
		add("Balcony view", "Panorama", wide.file_url, ai_generated="1")
		add("Site photo", "Photo", real.file_url)
		with self.assertRaises(frappe.ValidationError):
			add("Not a film", "Video", real.file_url)
		media = self.as_user(SALES_A, studio.building, self.project.name)["unit_types"][self.one_bed.name]["media"]
		self.assertEqual(
			[(m["title"], m["view_type"], m["ai_generated"]) for m in media],
			[("Walkthrough", "Video", True), ("Balcony view", "Panorama", True), ("Site photo", "Photo", False)],
		)
		# the project card says when its cover is an AI concept visual
		cover = self.upload("cover.jpg", "Project", self.project.name)
		self.as_user(MANAGER, studio.add_media, "Project", self.project.name, "Cover", "Photo", cover.file_url, ai_generated=1)
		row = self.mine(self.as_user(SALES_A, studio.projects))
		self.assertTrue(row["cover"])  # a private file, so served through media_file
		self.assertTrue(row["cover_ai"])

	def test_sample_data_and_customisation_reach_the_studio(self):
		frappe.db.set_value("Property Unit", self.u_ph.name, "is_sample_data", 1)
		self.penthouse.residence_class = "Penthouse"
		self.penthouse.is_sample_data = 1
		self.penthouse.save()
		data = self.as_user(SALES_A, studio.building, self.project.name)
		units = {u["name"]: u for u in data["units"]}
		self.assertTrue(units[self.u_ph.name]["is_sample_data"])
		self.assertFalse(units[self.u_21a.name]["is_sample_data"])
		ph = data["unit_types"][self.penthouse.name]
		self.assertEqual((ph["residence_class"], ph["customisable"], ph["is_sample_data"]), ("Penthouse", True, True))
		self.assertFalse(data["unit_types"][self.one_bed.name]["customisable"])
		# a project is shown as sample data only when every one of its units is
		self.assertFalse(self.mine(self.as_user(SALES_A, studio.projects))["sample"])
		frappe.db.sql("update `tabProperty Unit` set is_sample_data = 1 where project = %s", self.project.name)
		self.assertTrue(self.mine(self.as_user(SALES_A, studio.projects))["sample"])

	def test_usd_rate_is_the_latest_recorded_one_only(self):
		self.assertIsNone(studio._usd_rate("USD"))
		self.assertIsNone(studio._usd_rate("XTS"))  # no rate recorded: nothing is assumed
		# a test currency with three recorded rates: an old one, the latest, and one dated ahead
		if not frappe.db.exists("Currency", "ZZT"):
			frappe.get_doc({"doctype": "Currency", "currency_name": "ZZT", "enabled": 1}).insert(ignore_permissions=True)
		rows = []
		try:
			for days, rate in ((-60, 10.0), (-5, 12.5), (30, 99.0)):
				rows.append(frappe.get_doc({
					"doctype": "Currency Exchange", "from_currency": "USD", "to_currency": "ZZT",
					"date": add_days(nowdate(), days), "exchange_rate": rate,
				}).insert(ignore_permissions=True))
			self.assertEqual(studio._usd_rate("ZZT"), {"rate": 12.5, "date": str(add_days(nowdate(), -5))})
		finally:
			for row in rows:
				frappe.delete_doc("Currency Exchange", row.name, force=True, ignore_permissions=True)
			frappe.delete_doc("Currency", "ZZT", force=True, ignore_permissions=True)

	def test_display_rates_come_only_from_recorded_rates(self):
		for code in ("ZZA", "ZZB"):
			if not frappe.db.exists("Currency", code):
				frappe.get_doc({"doctype": "Currency", "currency_name": code, "enabled": 1}).insert(ignore_permissions=True)
		rows = []

		def rate(frm, to, days, value):
			rows.append(frappe.get_doc({
				"doctype": "Currency Exchange", "from_currency": frm, "to_currency": to,
				"date": add_days(nowdate(), days), "exchange_rate": value,
			}).insert(ignore_permissions=True))

		try:
			# nothing recorded: no rate is assumed
			self.assertIsNone(studio._rate_into("ZZA", "ZZB"))
			# only the reverse pair recorded: it is turned over
			rate("ZZB", "ZZA", -3, 0.25)
			self.assertEqual(studio._rate_into("ZZA", "ZZB"), {"rate": 4.0, "date": str(add_days(nowdate(), -3))})
			# a newer direct rate wins; a rate dated ahead is ignored
			rate("ZZA", "ZZB", -1, 5.0)
			rate("ZZA", "ZZB", 10, 50.0)
			self.assertEqual(studio._rate_into("ZZA", "ZZB"), {"rate": 5.0, "date": str(add_days(nowdate(), -1))})
			# the project's own currency is never listed, and each entry says if it has no rate
			listed = studio.display_rates("USD")
			self.assertNotIn("USD", [r["currency"] for r in listed])
			self.assertEqual([r["currency"] for r in studio.display_rates("ZZB")], list(studio.DISPLAY_CURRENCIES))
			self.assertTrue(all(r["rate"] is None and r["date"] is None for r in studio.display_rates("ZZB")))
		finally:
			for row in rows:
				frappe.delete_doc("Currency Exchange", row.name, force=True, ignore_permissions=True)
			for code in ("ZZA", "ZZB"):
				frappe.delete_doc("Currency", code, force=True, ignore_permissions=True)

	def test_rows_not_marked_for_clients_stay_out(self):
		internal = self.upload("structural.png", "Project", self.project.name)
		project = frappe.get_doc("Project", self.project.name)
		row = project.append("plan_documents", {
			"title": "Structural drawing", "attachment": internal.file_url, "include_in_client_view": 0,
		})
		project.save()
		self.assertEqual(self.as_user(SALES_A, studio.building, self.project.name)["media"], [])
		self.request()
		with self.assertRaises(frappe.PermissionError):
			self.as_user(SALES_A, studio.media_file, "Project", self.project.name, row.name)

	# ---- files ---------------------------------------------------------------------------

	def request(self):
		frappe.local.request = Request(EnvironBuilder(method="GET").get_environ())

	def test_private_file_reaches_sales_staff_of_that_company_only(self):
		photo = self.upload("front.jpg", "Project", self.project.name)
		row = self.as_user(MANAGER, studio.add_media, "Project", self.project.name, "Front", "Photo", photo.file_url)
		self.request()
		response = self.as_user(SALES_A, studio.media_file, "Project", self.project.name, row)
		self.assertIsInstance(response, Response)
		response.direct_passthrough = False
		self.assertEqual(response.get_data(), _content("front.jpg"))
		for user in (SALES_B, NO_ROLE):
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				self.as_user(user, studio.media_file, "Project", self.project.name, row)

	def test_a_row_cannot_be_pointed_at_another_records_private_file(self):
		# Somebody who can edit the project types another record's private file into a row.
		secret = self.upload("secret.jpg", "Project", self.project_b.name)
		project = frappe.get_doc("Project", self.project.name)
		row = project.append("plan_documents", {
			"title": "Borrowed", "attachment": secret.file_url, "include_in_client_view": 1, "view_type": "Photo",
		})
		project.save()
		self.request()
		for user in (SALES_A, MANAGER):
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				self.as_user(user, studio.media_file, "Project", self.project.name, row.name)

	def test_public_files_and_links_are_used_directly(self):
		public = self.upload("render.jpg", "Unit Type", self.one_bed.name, private=0)
		self.as_user(MANAGER, studio.add_media, "Unit Type", self.one_bed.name, "Render", "Photo", public.file_url)
		media = self.as_user(SALES_A, studio.building, self.project.name)["unit_types"][self.one_bed.name]["media"]
		self.assertEqual(media[0]["url"], public.file_url)
		self.assertTrue(public.file_url.startswith("/files/"))

	# ---- the tour ------------------------------------------------------------------------

	def tour_rows(self):
		rows = []
		for room in ("Living room", "Balcony", "Bedroom"):
			image = self.upload(f"{room}.jpg", "Unit Type", self.one_bed.name)
			rows.append(self.as_user(MANAGER, studio.add_media, "Unit Type", self.one_bed.name, room, "360 Tour", image.file_url))
		return rows

	def test_doorways_link_one_room_to_another(self):
		living, balcony, bedroom = self.tour_rows()
		saved = self.as_user(MANAGER, studio.save_hotspots, self.one_bed.name, living, json.dumps([
			{"yaw": 91.237, "pitch": -4.5, "label": "", "target": balcony},
			{"yaw": -120, "pitch": 0, "label": "Master bedroom", "target": bedroom},
		]))
		self.assertEqual(saved[0], {"yaw": 91.24, "pitch": -4.5, "label": "Balcony", "target": balcony})
		media = self.as_user(SALES_A, studio.building, self.project.name)["unit_types"][self.one_bed.name]["media"]
		self.assertEqual([m["title"] for m in media], ["Living room", "Balcony", "Bedroom"])
		self.assertEqual(media[0]["hotspots"][1]["label"], "Master bedroom")

		# Removing a room takes the doorways that led to it with it.
		self.as_user(MANAGER, studio.remove_media, "Unit Type", self.one_bed.name, balcony)
		media = self.as_user(SALES_A, studio.building, self.project.name)["unit_types"][self.one_bed.name]["media"]
		self.assertEqual([h["target"] for h in media[0]["hotspots"]], [bedroom])

	def test_doorways_must_lead_somewhere_real(self):
		living, balcony, _bedroom = self.tour_rows()
		plan = self.upload("plan.png", "Unit Type", self.one_bed.name)
		plan_row = self.as_user(MANAGER, studio.add_media, "Unit Type", self.one_bed.name, "Plan", "Plan", plan.file_url)
		save = lambda row, spots: self.as_user(MANAGER, studio.save_hotspots, self.one_bed.name, row, json.dumps(spots))  # noqa: E731
		for row, spots in (
			(living, [{"yaw": 0, "pitch": 0, "target": living}]),      # to itself
			(living, [{"yaw": 0, "pitch": 0, "target": plan_row}]),    # to something that is not a 360° view
			(living, [{"yaw": 0, "pitch": 0, "target": "nope"}]),
			(living, [{"yaw": "east", "pitch": 0, "target": balcony}]),
			(living, [{"yaw": 0, "pitch": 140, "target": balcony}]),
			(living, [{"yaw": 0, "pitch": 0, "target": balcony}] * 21),
			(plan_row, []),                                             # hotspots on a plan
		):
			with self.subTest(spots=str(spots)[:60]), self.assertRaises(frappe.ValidationError):
				save(row, spots)

	# ---- the cutaway and its room pins ---------------------------------------------------

	def cutaway_rows(self):
		add = lambda title, view_type, name: self.as_user(  # noqa: E731
			MANAGER, studio.add_media, "Unit Type", self.one_bed.name, title, view_type,
			self.upload(name, "Unit Type", self.one_bed.name).file_url,
		)
		return (
			add("The home from above", "Cutaway", "cutaway.jpg"),
			add("Living room", "Photo", "living.jpg"),
			add("Balcony view", "Panorama", "view.jpg"),
			add("Into the home", "Fly-in", "fly.mp4"),
		)

	def test_room_pins_open_a_view_of_the_same_home(self):
		cutaway, living, view, _fly = self.cutaway_rows()
		saved = self.as_user(MANAGER, studio.save_room_pins, self.one_bed.name, cutaway, json.dumps([
			{"x": 36.126, "y": 47, "label": "", "target": living},
			{"x": 0, "y": 100, "label": "The sea", "target": view},
		]))
		self.assertEqual(saved[0], {"x": 36.13, "y": 47.0, "label": "Living room", "target": living})
		media = self.as_user(SALES_A, studio.building, self.project.name)["unit_types"][self.one_bed.name]["media"]
		self.assertEqual([m["view_type"] for m in media], ["Cutaway", "Photo", "Panorama", "Fly-in"])
		self.assertEqual([p["label"] for p in media[0]["hotspots"]], ["Living room", "The sea"])
		self.assertNotIn("hotspots", media[1])

		# A salesperson cannot move the pins; removing a room takes its pin away.
		with self.assertRaises(frappe.PermissionError):
			self.as_user(SALES_A, studio.save_room_pins, self.one_bed.name, cutaway, "[]")
		self.as_user(MANAGER, studio.remove_media, "Unit Type", self.one_bed.name, living)
		media = self.as_user(SALES_A, studio.building, self.project.name)["unit_types"][self.one_bed.name]["media"]
		self.assertEqual([p["target"] for p in media[0]["hotspots"]], [view])

	def test_room_pins_must_be_on_the_picture_and_lead_to_a_room(self):
		cutaway, living, _view, fly = self.cutaway_rows()
		other = self.as_user(
			MANAGER, studio.add_media, "Unit Type", self.penthouse.name, "Living room", "Photo",
			self.upload("ph.jpg", "Unit Type", self.penthouse.name).file_url,
		)
		save = lambda row, pins: self.as_user(MANAGER, studio.save_room_pins, self.one_bed.name, row, json.dumps(pins))  # noqa: E731
		for row, pins in (
			(cutaway, [{"x": 10, "y": 10, "target": cutaway}]),   # to itself
			(cutaway, [{"x": 10, "y": 10, "target": fly}]),       # to the fly-in
			(cutaway, [{"x": 10, "y": 10, "target": other}]),     # to another home type's room
			(cutaway, [{"x": 10, "y": 10, "target": "nope"}]),
			(cutaway, [{"x": "left", "y": 10, "target": living}]),
			(cutaway, [{"x": 101, "y": 10, "target": living}]),
			(cutaway, [{"x": 10, "y": -1, "target": living}]),
			(cutaway, [{"x": 10, "y": 10, "target": living}] * 21),
			(living, []),                                          # pins on a photo
		):
			with self.subTest(pins=str(pins)[:60]), self.assertRaises(frappe.ValidationError):
				save(row, pins)

	def test_cutaway_and_fly_in_belong_to_a_home_type(self):
		image = self.upload("cutaway.jpg", "Project", self.project.name)
		for view_type in ("Cutaway", "Fly-in"):
			with self.subTest(view_type=view_type), self.assertRaises(frappe.ValidationError):
				self.as_user(MANAGER, studio.add_media, "Project", self.project.name, "Above", view_type, image.file_url)
		# A fly-in is a film; a cutaway is a picture.
		with self.assertRaises(frappe.ValidationError):
			self.as_user(MANAGER, studio.add_media, "Unit Type", self.one_bed.name, "Fly", "Fly-in", self.upload("x.jpg", "Unit Type", self.one_bed.name).file_url)
		with self.assertRaises(frappe.ValidationError):
			self.as_user(MANAGER, studio.add_media, "Unit Type", self.one_bed.name, "Cut", "Cutaway", self.upload("x.mp4", "Unit Type", self.one_bed.name).file_url)


	# ---- a whole floor from above, day and night, chapters ----------------------------------
	def floor_cutaway(self):
		return self.as_user(
			MANAGER, studio.add_media, "Project", self.project.name, "Residences from above", "Floor Cutaway",
			self.upload("floor.jpg", "Project", self.project.name).file_url, 1, 16,
		)

	def test_floor_cutaway_carries_a_pin_for_each_home_on_the_floor(self):
		row = self.floor_cutaway()
		saved = self.as_user(MANAGER, studio.save_home_pins, self.project.name, row, json.dumps([
			{"x": 60.556, "y": 40, "position": 2}, {"x": 10, "y": 40, "position": "1"},
		]))
		self.assertEqual(saved, [{"x": 10.0, "y": 40.0, "position": 1}, {"x": 60.56, "y": 40.0, "position": 2}])
		media = self.as_user(SALES_A, studio.building, self.project.name)["media"]
		floor = next(m for m in media if m["view_type"] == "Floor Cutaway")
		self.assertEqual((floor["floor_from"], floor["floor_to"]), (1, 16))
		self.assertEqual([p["position"] for p in floor["hotspots"]], [1, 2])  # kept in floor order
		self.assertNotIn("night_url", floor)
		with self.assertRaises(frappe.PermissionError):
			self.as_user(SALES_A, studio.save_home_pins, self.project.name, row, "[]")

	def test_home_pins_must_be_on_the_picture_one_per_home(self):
		row = self.floor_cutaway()
		photo = self.as_user(
			MANAGER, studio.add_media, "Project", self.project.name, "Front", "Photo",
			self.upload("front.jpg", "Project", self.project.name).file_url,
		)
		save = lambda r, pins: self.as_user(MANAGER, studio.save_home_pins, self.project.name, r, json.dumps(pins))  # noqa: E731
		for r, pins in (
			(row, [{"x": 10, "y": 10, "position": 1}, {"x": 20, "y": 10, "position": 1}]),  # one home, two pins
			(row, [{"x": 10, "y": 10, "position": 0}]),
			(row, [{"x": 10, "y": 10, "position": 51}]),
			(row, [{"x": 10, "y": 10, "position": "first"}]),
			(row, [{"x": 101, "y": 10, "position": 1}]),
			(row, [{"x": 10, "y": 10}]),
			(row, [{"x": 1, "y": 1, "position": i} for i in range(1, 52)]),
			(photo, []),  # pins on a photo
		):
			with self.subTest(pins=str(pins)[:60]), self.assertRaises(frappe.ValidationError):
				save(r, pins)

	def test_a_photo_of_the_building_carries_where_its_floors_are(self):
		photo = self.as_user(
			MANAGER, studio.add_media, "Project", self.project.name, "Front", "Photo",
			self.upload("front.jpg", "Project", self.project.name).file_url,
		)
		face = [[10, 80], [40.556, 80], [40, 20], [10, 22]]
		saved = self.as_user(MANAGER, studio.save_floor_areas, self.project.name, photo, json.dumps([
			{"tower": " Wing A ", "floor_from": "1", "floor_to": 27, "points": face},
		]))
		self.assertEqual(saved, [{
			"tower": "Wing A", "floor_from": 1, "floor_to": 27,
			"points": [[10.0, 80.0], [40.56, 80.0], [40.0, 20.0], [10.0, 22.0]],
		}])
		media = self.as_user(SALES_A, studio.building, self.project.name)["media"]
		self.assertEqual(next(m for m in media if m["row"] == photo)["floor_areas"], saved)
		with self.assertRaises(frappe.PermissionError):
			self.as_user(SALES_A, studio.save_floor_areas, self.project.name, photo, "[]")

		save = lambda r, areas: self.as_user(MANAGER, studio.save_floor_areas, self.project.name, r, json.dumps(areas))  # noqa: E731
		area = lambda **over: {"tower": "", "floor_from": 1, "floor_to": 5, "points": face, **over}  # noqa: E731
		for r, areas in (
			(photo, [area(points=face[:3])]),  # a face has four corners
			(photo, [area(points=[[10, 80], [40, 80], [40, 120], [10, 22]])]),  # off the picture
			(photo, [area(points="here")]),
			(photo, [area(floor_from=6)]),  # lowest above highest
			(photo, [area(floor_to="top")]),
			(photo, [area(floor_to=2.5)]),
			(photo, [area(floor_to="inf")]),
			(photo, ["Wing A"]),
			(photo, [area()] * 13),
			(self.floor_cutaway(), [area()]),  # only a photo
		):
			with self.subTest(areas=str(areas)[:70]), self.assertRaises(frappe.ValidationError):
				save(r, areas)
		# none left: the photo is an ordinary photo again
		self.assertEqual(save(photo, []), [])
		media = self.as_user(SALES_A, studio.building, self.project.name)["media"]
		self.assertNotIn("floor_areas", next(m for m in media if m["row"] == photo))

	def test_floor_cutaway_needs_its_floors_and_belongs_to_the_project(self):
		image = self.upload("floor.jpg", "Project", self.project.name).file_url
		with self.assertRaises(frappe.ValidationError):
			self.as_user(MANAGER, studio.add_media, "Project", self.project.name, "Floor", "Floor Cutaway", image)
		with self.assertRaises(frappe.ValidationError):
			self.as_user(
				MANAGER, studio.add_media, "Unit Type", self.one_bed.name, "Floor", "Floor Cutaway",
				self.upload("f.jpg", "Unit Type", self.one_bed.name).file_url, 1, 2,
			)

	def test_night_view_for_cutaways_only_and_served_like_the_day_one(self):
		cutaway, living, _view, _fly = self.cutaway_rows()
		night = self.upload("night.jpg", "Unit Type", self.one_bed.name)
		self.as_user(MANAGER, studio.set_night_view, "Unit Type", self.one_bed.name, cutaway, night.file_url)
		media = self.as_user(SALES_A, studio.building, self.project.name)["unit_types"][self.one_bed.name]["media"]
		self.assertIn("night=1", media[0]["night_url"])  # a private file, served by the Studio
		self.request()
		response = self.as_user(SALES_A, studio.media_file, "Unit Type", self.one_bed.name, cutaway, night=1)
		response.direct_passthrough = False
		self.assertEqual(response.get_data(), _content("night.jpg"))
		with self.assertRaises(frappe.PermissionError):
			self.as_user(SALES_B, studio.media_file, "Unit Type", self.one_bed.name, cutaway, night=1)

		# Not on a photo; not another record's file; not by a salesperson.
		with self.assertRaises(frappe.ValidationError):
			self.as_user(MANAGER, studio.set_night_view, "Unit Type", self.one_bed.name, living, night.file_url)
		other = self.upload("other.jpg", "Unit Type", self.penthouse.name).file_url
		with self.assertRaises(frappe.ValidationError):
			self.as_user(MANAGER, studio.set_night_view, "Unit Type", self.one_bed.name, cutaway, other)
		with self.assertRaises(frappe.PermissionError):
			self.as_user(SALES_A, studio.set_night_view, "Unit Type", self.one_bed.name, cutaway, night.file_url)
		# No file takes the night view away.
		self.as_user(MANAGER, studio.set_night_view, "Unit Type", self.one_bed.name, cutaway)
		media = self.as_user(SALES_A, studio.building, self.project.name)["unit_types"][self.one_bed.name]["media"]
		self.assertNotIn("night_url", media[0])

	def surroundings(self):
		wide = self.upload("around.jpg", "Project", self.project.name)
		return self.as_user(MANAGER, studio.add_media, "Project", self.project.name, "Around", "Panorama", wide.file_url)

	def save_sides(self, row, sides, user=MANAGER):
		return self.as_user(user, studio.save_sides, self.project.name, row, json.dumps(sides))

	def test_surroundings_carry_their_named_sides(self):
		row = self.surroundings()
		self.save_sides(row, [{"x": 6, "label": " The skyline ", "view": "City view"}, {"x": "44.123", "label": "The marina"}])
		media = next(m for m in self.as_user(SALES_A, studio.building, self.project.name)["media"] if m["row"] == row)
		self.assertEqual(media["hotspots"], [
			{"x": 6.0, "label": "The skyline", "view": "City view"}, {"x": 44.12, "label": "The marina", "view": ""},
		])
		self.save_sides(row, [])
		media = next(m for m in self.as_user(SALES_A, studio.building, self.project.name)["media"] if m["row"] == row)
		self.assertEqual(media["hotspots"], [])

	def test_sides_must_be_named_and_on_the_picture(self):
		row = self.surroundings()
		photo = self.as_user(
			MANAGER, studio.add_media, "Project", self.project.name, "Front", "Photo",
			self.upload("front.jpg", "Project", self.project.name).file_url,
		)
		for r, sides in (
			(row, [{"x": 101, "label": "A"}]), (row, [{"x": -1, "label": "A"}]), (row, [{"x": "nan", "label": "A"}]),
			(row, [{"x": 5, "label": "  "}]), (row, [{"label": "A"}]), (row, ["A"]), (row, {"x": 5, "label": "A"}),
			(row, [{"x": i, "label": "A"} for i in range(9)]),
			(photo, [{"x": 5, "label": "A"}]),  # a photo has no sides
		):
			with self.subTest(sides=str(sides)[:60]), self.assertRaises(frappe.ValidationError):
				self.save_sides(r, sides)

	def test_sides_are_named_only_by_who_may_edit_the_project(self):
		row = self.surroundings()
		for user in (SALES_A, SALES_B, NO_ROLE):
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				self.save_sides(row, [{"x": 5, "label": "A"}], user)

	def save_sun(self, user=MANAGER, latitude=6.93, longitude="79.85", faces=None, time_zone="Asia/Colombo"):
		faces = {"Sea view": 270} if faces is None else faces
		return self.as_user(user, studio.save_sun, self.project.name, latitude, longitude, json.dumps(faces), time_zone)

	def test_the_direction_of_a_view_is_set_never_guessed(self):
		frappe.db.set_value("Property Unit", self.u_ph.name, "view", "Sea view")
		shown = lambda: self.as_user(SALES_A, studio.building, self.project.name)["project"]["sun"]  # noqa: E731
		self.assertIsNone(shown())
		self.save_sun()
		sun = shown()
		self.assertEqual((sun["latitude"], sun["longitude"], sun["faces"]), (6.93, 79.85, {"Sea view": 270.0}))
		self.assertEqual(sun["time_zone"], "Asia/Colombo")
		# a project in another country keeps its own clock
		self.save_sun(latitude=25.2, longitude=55.3, time_zone="Asia/Dubai")
		self.assertEqual(shown()["time_zone"], "Asia/Dubai")

	def test_directions_must_be_of_this_projects_views_and_on_the_compass(self):
		frappe.db.set_value("Property Unit", self.u_ph.name, "view", "Sea view")
		for wrong in (
			{"faces": {}}, {"faces": {"Moon view": 10}}, {"faces": {"Sea view": 360}}, {"faces": {"Sea view": "nan"}},
			{"faces": {"Sea view": -1}}, {"faces": ["Sea view"]}, {"latitude": 91}, {"latitude": ""}, {"longitude": "inf"},
			{"time_zone": "Mars/Base"}, {"longitude": -157.8}, {"time_zone": "America/New_York"},
		):
			with self.subTest(wrong=str(wrong)), self.assertRaises(frappe.ValidationError):
				self.save_sun(**wrong)
		for user in (SALES_A, SALES_B, NO_ROLE):
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				self.save_sun(user)

	def test_the_suggested_place_is_named(self):
		at = self.as_user(MANAGER, studio.sun_place, self.project.name)
		if frappe.utils.get_system_timezone() == "Asia/Colombo":
			self.assertEqual((at["city"], round(at["latitude"]), round(at["longitude"])), ("Colombo", 7, 80))

	def test_project_photos_carry_their_chapter(self):
		add = lambda title, chapter: self.as_user(  # noqa: E731
			MANAGER, studio.add_media, "Project", self.project.name, title, "Photo",
			self.upload(f"{title}.jpg", "Project", self.project.name).file_url, chapter=chapter,
		)
		add("Pool", "  Rooftop ")
		add("Front", "")
		media = self.as_user(SALES_A, studio.building, self.project.name)["media"]
		self.assertEqual({m["title"]: m.get("chapter") for m in media}, {"Pool": "Rooftop", "Front": None})


class TestStudioFloors(FrappeTestCase):
	def test_parse_floor(self):
		self.assertEqual([studio.parse_floor(v) for v in ("21", " 0 ", "-1", "", None, "G", "2.5")], [21, 0, -1, None, None, None, None])

	def test_parse_floors(self):
		self.assertEqual(studio.parse_floors("21"), (21, 21))
		self.assertEqual(studio.parse_floors("5-20"), (5, 20))
		self.assertEqual(studio.parse_floors(" 5 to 20 "), (5, 20))
		self.assertEqual(studio.parse_floors("20-5"), (None, None))
		self.assertEqual(studio.parse_floors("all"), (None, None))
		self.assertEqual(studio.parse_floors(None), (None, None))
