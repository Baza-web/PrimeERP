# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""The Prime Marina sample building: its shape and its price design (no database writes)."""

from collections import Counter

from frappe.tests.utils import FrappeTestCase

from primeos.property import sample_marina, studio


class TestSampleMarina(FrappeTestCase):
	def test_the_building_has_224_homes_in_two_wings(self):
		homes = sample_marina.layout()
		self.assertEqual(len(homes), 224)
		self.assertEqual(len({code for code, *_ in homes}), 224)
		self.assertEqual(Counter(wing for _c, wing, *_ in homes), {"A": 112, "B": 112})
		self.assertEqual(
			Counter(key for *_rest, key in homes),
			{"1BR": 64, "2BR": 64, "3BR": 64, "4BR": 12, "DUP": 16, "PH": 4},
		)

	def test_each_band_sits_on_its_floors(self):
		floors = {}
		for _code, _wing, floor, key in sample_marina.layout():
			floors.setdefault(key, set()).add(floor)
		self.assertEqual(floors["1BR"], set(range(1, 17)))
		self.assertEqual(floors["4BR"], {17, 18})
		self.assertEqual(floors["DUP"], {19, 21, 23, 25})  # each on the lower floor of its pair
		self.assertEqual(floors["PH"], {27})
		per_floor = Counter(floor for _c, _w, floor, _k in sample_marina.layout())
		self.assertEqual({per_floor[f] for f in range(1, 17)}, {12})
		self.assertEqual((per_floor[17], per_floor[18], per_floor[27]), (6, 6, 4))

	def test_only_duplexes_and_penthouses_are_customisable_classes(self):
		from primeos.property.doctype.unit_type.unit_type import CUSTOMISABLE_CLASSES

		classes = {key: spec[1] for key, spec in sample_marina.TYPES.items()}
		self.assertEqual({k for k, c in classes.items() if c in CUSTOMISABLE_CLASSES}, {"DUP", "PH"})

	def test_prices_rise_with_the_floor_and_the_sea_facing_wing(self):
		rate = 1.0
		self.assertEqual(sample_marina.price("1BR", 1, "A", rate), round(780 * 480, -4))
		self.assertGreater(sample_marina.price("1BR", 16, "A", rate), sample_marina.price("1BR", 1, "A", rate))
		self.assertGreater(sample_marina.price("PH", 27, "B", rate), sample_marina.price("PH", 27, "A", rate))
		self.assertLess(sample_marina.price("PH", 27, "B", rate), 5_400_000)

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
		self.assertFalse(set(names) & set(extra))
		self.assertEqual(len(extra), len(set(extra)))
		self.assertEqual(set(sample_marina.NIGHT), set(sample_marina.TYPES))
		project_photos = {m[3] for m in sample_marina.MEDIA if m[1] == "project" and m[2] == "Photo"}
		self.assertLessEqual(set(sample_marina.CHAPTERS), project_photos)
