# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""The Prime Marina sample building: its shape and its price design (no database writes)."""

from unittest.mock import patch
from collections import Counter

from frappe.tests.utils import FrappeTestCase

from primeos.property import sample_marina, studio


class TestSampleMarina(FrappeTestCase):
	def test_the_building_has_448_homes_in_four_wings(self):
		homes = sample_marina.layout()
		self.assertEqual(len(homes), 448)
		self.assertEqual(len({code for code, *_ in homes}), 448)
		self.assertEqual(Counter(wing for _c, wing, *_ in homes), {"A": 112, "B": 112, "C": 112, "D": 112})
		self.assertEqual(
			Counter(key for *_rest, key in homes),
			{"1BR": 128, "2BR": 128, "3BR": 128, "4BR": 24, "DUP": 32, "PH": 8},
		)
		# every wing has the same floor plates, so one floor picture serves them all
		plates = {wing: [(f, k) for _c, w, f, k in homes if w == wing] for wing in sample_marina.WINGS}
		self.assertTrue(all(plate == plates["A"] for plate in plates.values()))

	def test_each_band_sits_on_its_floors(self):
		floors = {}
		for _code, _wing, floor, key in sample_marina.layout():
			floors.setdefault(key, set()).add(floor)
		self.assertEqual(floors["1BR"], set(range(1, 17)))
		self.assertEqual(floors["4BR"], {17, 18})
		self.assertEqual(floors["DUP"], {19, 21, 23, 25})  # each on the lower floor of its pair
		self.assertEqual(floors["PH"], {27})
		per_floor = Counter(floor for _c, _w, floor, _k in sample_marina.layout())
		self.assertEqual({per_floor[f] for f in range(1, 17)}, {24})
		self.assertEqual((per_floor[17], per_floor[18], per_floor[27]), (12, 12, 8))

	def test_only_duplexes_and_penthouses_are_customisable_classes(self):
		from primeos.property.doctype.unit_type.unit_type import CUSTOMISABLE_CLASSES

		classes = {key: spec[1] for key, spec in sample_marina.TYPES.items()}
		self.assertEqual({k for k, c in classes.items() if c in CUSTOMISABLE_CLASSES}, {"DUP", "PH"})

	def test_prices_rise_with_the_floor_and_the_sea_facing_wing(self):
		rate = 1.0
		self.assertEqual(sample_marina.price("1BR", 1, rate), round(780 * 480, -4))
		self.assertGreater(sample_marina.price("1BR", 16, rate), sample_marina.price("1BR", 1, rate))
		self.assertLess(sample_marina.price("PH", 27, rate), 5_400_000)

	def test_every_visual_is_assigned_once(self):
		names = [m[0] for m in sample_marina.MEDIA]
		self.assertEqual(len(names), len(set(names)))
		# 12 project + 6 types x 8 + 2 night interiors + a cutaway per type + 2 fly-ins
		self.assertEqual(len(names), 70)
		cutaways = [m[1] for m in sample_marina.MEDIA if m[2] == "Cutaway"]
		self.assertEqual(sorted(cutaways), sorted(set(cutaways)))
		self.assertEqual(len(cutaways), 6)
		self.assertEqual(len([m for m in sample_marina.MEDIA if m[2] == "Fly-in"]), 2)

	def test_floor_cutaways_cover_every_floor_with_a_pin_per_home(self):
		homes = {}
		for _code, wing, floor, _key in sample_marina.layout():
			homes[(wing, floor)] = homes.get((wing, floor), 0) + 1
		covered = set()
		for _file, floors, title, pins in sample_marina.FLOOR_CUTAWAYS:
			low, high = studio.parse_floors(floors)
			for (wing, floor), count in homes.items():
				if low <= floor <= high:
					with self.subTest(title=title, wing=wing, floor=floor):
						self.assertEqual(len(pins), count)
					covered.add((wing, floor))
			self.assertTrue(all(0 <= x <= 100 and 0 <= y <= 100 for x, y in pins))
		self.assertEqual(covered, set(homes))

	def test_night_views_chapters_and_files_do_not_clash(self):
		names = [m[0] for m in sample_marina.MEDIA]
		extra = list(sample_marina.NIGHT.values()) + [f[0] for f in sample_marina.FLOOR_CUTAWAYS]
		extra += list(sample_marina.FLOOR_NIGHT.values())
		self.assertFalse(set(names) & set(extra))
		self.assertEqual(len(extra), len(set(extra)))
		# every floor cutaway has a night picture
		self.assertEqual(set(sample_marina.FLOOR_NIGHT), {f[2] for f in sample_marina.FLOOR_CUTAWAYS})
		self.assertEqual(set(sample_marina.NIGHT), set(sample_marina.TYPES))
		project_photos = {m[3] for m in sample_marina.MEDIA if m[1] == "project" and m[2] == "Photo"}
		self.assertLessEqual(set(sample_marina.CHAPTERS), project_photos)

	def test_every_wing_has_homes_on_both_sides_of_its_corridor(self):
		views = sample_marina.views()
		self.assertEqual(len(views), 448)
		by_wing_floor = {}
		for code, wing, floor, _key in sample_marina.layout():
			by_wing_floor.setdefault((wing, floor), []).append(views[code])
		for (wing, floor), seen in by_wing_floor.items():
			with self.subTest(wing=wing, floor=floor):
				# one side looks at the water, the other over the city
				self.assertIn(sample_marina.CITY, seen)
				self.assertTrue(set(seen) - {sample_marina.CITY})
				# the water side comes first, as the floor plan and the building draw it
				first_city = seen.index(sample_marina.CITY)
				self.assertTrue(all(v == sample_marina.CITY for v in seen[first_city:]))
				self.assertEqual(first_city, -(-len(seen) // 2))
		self.assertEqual([sample_marina.view_of(p, 6) for p in (1, 3, 4, 6)], ["Marina view"] * 2 + ["City view"] * 2)
		# a duplex or penthouse level has one home on each side
		self.assertEqual([sample_marina.view_of(p, 2) for p in (1, 2)], ["Marina view", "City view"])
		self.assertEqual([sample_marina.view_of(p, 3) for p in (1, 2, 3)], ["Marina view", "Marina view", "City view"])

	def test_the_four_wings_are_the_same(self):
		"""The same homes at the same places, with the same size, view and price, in every wing."""
		views = sample_marina.views()
		wings = {}
		for code, wing, floor, key in sample_marina.layout():
			size = sample_marina.TYPES[key][3]
			wings.setdefault(wing, []).append(
				(floor, code[-2:], key, size, views[code], sample_marina.price(key, floor, 300))
			)
		self.assertEqual(set(wings), set(sample_marina.WINGS))
		first = wings[sample_marina.WINGS[0]]
		self.assertEqual(len(first), 112)
		for wing, homes in wings.items():
			with self.subTest(wing=wing):
				self.assertEqual(homes, first)

	def test_the_mock_sales_are_a_fixed_mix_on_every_level(self):
		homes = sample_marina.layout()
		plan = {code: sample_marina.mock_status(code, floor) for code, _wing, floor, _key in homes}
		self.assertEqual(plan, {code: sample_marina.mock_status(code, floor) for code, _w, floor, _k in homes})
		counts = Counter(plan.values())
		self.assertEqual(sum(counts.values()), 448)
		# a believable building on sale: most of it still to sell, a good share gone, some on hold
		self.assertTrue(140 <= counts["Sold"] <= 220, counts)
		self.assertTrue(40 <= counts["Reserved"] <= 90, counts)
		self.assertGreater(counts["Available"], counts["Sold"])
		# the lower half has sold further than the upper
		low = Counter(plan[c] for c, _w, floor, _k in homes if floor <= 8)
		high = Counter(plan[c] for c, _w, floor, _k in homes if 9 <= floor <= 16)
		self.assertGreater(low["Sold"], high["Sold"])
		# every band shows all three states somewhere, penthouses included
		for floors, *_ in sample_marina.MOCK_SALES:
			with self.subTest(floors=floors):
				self.assertTrue({plan[c] for c, _w, floor, _k in homes if floor in floors} >= {"Sold", "Available"})
		self.assertEqual(
			Counter(plan[c] for c, _w, floor, _k in homes if floor == 27), {"Sold": 1, "Reserved": 1, "Available": 6}
		)


class TestMockSales(FrappeTestCase):
	"""Mock statuses on sample homes: set and cleared without touching real sales."""

	def setUp(self):
		import frappe

		self.frappe = frappe
		tag = frappe.generate_hash(length=6)
		self.company = frappe.db.get_value("Company", {"name": ["not like", "\\_Test%"]}, "name")
		self.project = frappe.get_doc({
			"doctype": "Project", "project_name": f"Test Mock Sales {tag}", "company": self.company,
		}).insert(ignore_permissions=True)
		self.units = []
		for i, (floor, sample) in enumerate([(1, 1), (1, 1), (2, 1), (2, 1), (3, 1), (3, 0)]):
			self.units.append(frappe.get_doc({
				"doctype": "Property Unit", "unit_code": f"TMS-{tag}-{i}", "project": self.project.name,
				"company": self.company, "floor_no": str(floor), "status": "Available", "list_price": 100000,
				"is_sample_data": sample,
			}).insert(ignore_permissions=True))

	def tearDown(self):
		for unit in self.units:
			self.frappe.delete_doc("Property Unit", unit.name, ignore_permissions=True, force=True)
		self.frappe.delete_doc("Project", self.project.name, ignore_permissions=True, force=True)
		# mock_sales commits as it goes, so the clean-up has to be committed too: the rollback that
		# ends the test class would otherwise bring the project and its homes back.
		self.frappe.db.commit()

	def status(self, unit):
		return self.frappe.db.get_value("Property Unit", unit.name, "status")

	def test_only_untouched_sample_homes_take_a_mock_status_and_give_it_back(self):
		frappe = self.frappe
		planned = {u.name: sample_marina.mock_status(u.name, int(u.floor_no)) for u in self.units}
		real, held = self.units[5], self.units[4]
		# a sample home a real reservation holds is left alone, whatever the plan says
		frappe.db.set_value("Property Unit", held.name, {"status": "Reserved", "active_reservation": "RES-REAL"})
		marked = sample_marina.mock_sales(self.project.name)
		for unit in self.units[:4]:
			self.assertEqual(self.status(unit), planned[unit.name])
		self.assertEqual(self.status(real), "Available")  # not sample data: never touched
		self.assertEqual(sum(marked.values()), sum(1 for u in self.units[:4] if planned[u.name] != "Available"))
		self.assertEqual(sample_marina.mock_sales(self.project.name), {"Sold": 0, "Reserved": 0})  # nothing more

		# a visit to a mock-sold home must not leave it sold for good
		visited = next((u for u in self.units[:4] if planned[u.name] != "Available"), None)
		visit = None
		if visited:
			visit = frappe.get_doc({
				"doctype": "Site Visit", "property_unit": visited.name, "project": self.project.name,
				"visit_date": frappe.utils.nowdate(),
			})
			visit.flags.ignore_mandatory = visit.flags.ignore_validate = visit.flags.ignore_links = True
			visit.insert(ignore_permissions=True)
		sample_marina.clear_mock_sales(self.project.name)
		if visit:
			frappe.delete_doc("Site Visit", visit.name, ignore_permissions=True, force=True)
		for unit in self.units[:4]:
			self.assertEqual(self.status(unit), "Available")
		self.assertEqual(self.status(held), "Reserved")  # the real one keeps its reservation
		frappe.db.set_value("Property Unit", held.name, {"status": "Available", "active_reservation": None})

	def test_a_view_is_filled_in_only_where_a_sample_home_has_none(self):
		frappe = self.frappe
		plan = {u.unit_code: "Marina view" for u in self.units}
		typed, real = self.units[1], self.units[5]
		frappe.db.set_value("Property Unit", typed.name, "view", "Lake view")
		with patch.object(sample_marina, "views", return_value=plan):
			self.assertEqual(sample_marina.set_views(self.project.name), 4)
			self.assertEqual(sample_marina.set_views(self.project.name), 0)  # nothing left to fill
		view = lambda unit: frappe.db.get_value("Property Unit", unit.name, "view")
		self.assertEqual(view(self.units[0]), "Marina view")
		self.assertEqual(view(typed), "Lake view")  # what somebody typed stays
		self.assertFalse(view(real))  # not sample data: never touched

	def test_homes_of_an_earlier_sample_are_made_the_same_in_every_wing(self):
		frappe = self.frappe
		# the test's own homes stand in for two places on one level of wings A, B and C
		wings = ["A", "A", "B", "B", "C"]
		by_code = {f"{wing}{n}": unit for n, (wing, unit) in enumerate(zip(wings, self.units))}
		layout = [(unit.unit_code, code[0], 1, "1BR") for code, unit in by_code.items()]
		for unit in by_code.values():
			frappe.db.set_value("Property Unit", unit.name, "is_sample_data", 1)
		set_ = lambda code, values: frappe.db.set_value("Property Unit", by_code[code].name, values)
		set_("A0", {"list_price": 100, "view": "Sea view"})
		set_("A1", {"list_price": 200, "view": "Lake view"})
		set_("B2", {"list_price": 102, "peak_list_price": 102, "view": "Marina view"})
		set_("B3", {"list_price": 204, "is_sample_data": 0})  # real figures: never touched
		set_("C4", {"list_price": 104, "active_reservation": "RES-REAL", "view": "Partial sea view"})
		plan = {unit.unit_code: "Marina view" for unit in by_code.values()}
		with patch.object(sample_marina, "layout", return_value=layout), patch.object(sample_marina, "views", return_value=plan):
			changed = sample_marina.same_in_every_wing(self.project.name)
			again = sample_marina.same_in_every_wing(self.project.name)
		get = lambda code: frappe.db.get_value(
			"Property Unit", by_code[code].name, ["list_price", "peak_list_price", "view"], as_dict=True
		)
		self.assertEqual(changed, {"views": 2, "prices": 1})
		self.assertEqual(again, {"views": 0, "prices": 0})
		self.assertEqual((get("B2").list_price, get("B2").peak_list_price), (100, 100))
		self.assertEqual(get("A0").view, "Marina view")
		self.assertEqual(get("A1").view, "Lake view")  # a view somebody typed stays
		self.assertEqual(get("B3").list_price, 204)
		# a home a real reservation holds keeps its price; its view is brought in line
		self.assertEqual((get("C4").list_price, get("C4").view), (104, "Marina view"))
		frappe.db.set_value("Property Unit", by_code["C4"].name, "active_reservation", None)

	def test_a_home_a_person_edits_is_no_longer_sample_data(self):
		frappe = self.frappe
		unit = self.units[0]
		frappe.db.set_value("Property Unit", unit.name, "is_sample_data", 1)
		doc = frappe.get_doc("Property Unit", unit.name)
		doc.tower = "Wing Z"  # where it stands is not one of its figures
		doc.save()
		self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "is_sample_data"), 1)
		doc.view = "Garden view"
		doc.save()
		self.assertEqual(frappe.db.get_value("Property Unit", unit.name, "is_sample_data"), 0)

	def test_a_floor_outside_the_sample_building_is_simply_available(self):
		self.assertEqual(sample_marina.mock_status("TMS-X", 40), "Available")

	def test_the_facade_areas_cover_every_wing_and_stay_on_the_picture(self):
		self.assertEqual(
			[tower for tower, _points in sample_marina.FACADE], [f"Wing {w}" for w in sample_marina.WINGS]
		)
		for _tower, points in sample_marina.FACADE:
			self.assertEqual(len(points), 4)
			self.assertTrue(all(0 <= x <= 100 and 0 <= y <= 100 for x, y in points))
			(_blx, bly), (_brx, bry), (_trx, try_), (_tlx, tly) = points
			self.assertTrue(bly > tly and bry > try_)  # the lowest floor is at the bottom

