# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""The big screen led from a phone (property/big_screen.py): what travels, and between whom."""

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from primeos.property import big_screen
from primeos.property.test_studio import NO_ROLE, SALES_A, SALES_B, _user

COLLEAGUE = "big.screen.colleague@example.com"


class TestBigScreen(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		_user(SALES_A, ["Sales Executive"], companies[0])
		_user(COLLEAGUE, ["Sales Executive"], companies[0])
		_user(SALES_B, ["Sales Executive"], companies[1])
		_user(NO_ROLE, [])
		self.project = frappe.get_doc({"doctype": "Project", "project_name": f"Test Screen {frappe.generate_hash(length=6)}", "company": companies[0]}).insert().name
		frappe.set_user(SALES_A)
		self.code = big_screen.open_screen()["code"]

	def tearDown(self):
		for part in ("pair", "state", "seen", "led"):
			frappe.cache.delete_value(f"{big_screen.KEY}:{self.code}:{part}")
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def show(self, **state):
		return big_screen.show(self.code, json.dumps({"project": self.project, "stage": "building", **state}))

	def test_the_screen_shows_what_the_phone_shows(self):
		self.assertEqual(big_screen.look(self.code)["by"], "")
		self.assertTrue(big_screen.join(self.code.lower())["here"])
		self.assertTrue(self.show(home="PM-1", tab="outlook", live={"evening": 0.5})["here"])
		got = big_screen.look(self.code)
		self.assertEqual((got["state"]["home"], got["state"]["tab"], got["state"]["live"]), ("PM-1", "outlook", {"evening": 0.5}))
		self.assertNotIn("state", big_screen.look(self.code, got["n"]))
		self.show(home="PM-2")
		self.assertEqual(big_screen.look(self.code, got["n"])["state"]["home"], "PM-2")

	def test_two_changes_in_the_same_instant_are_two(self):
		big_screen.join(self.code)
		with patch.object(big_screen, "_now", return_value=big_screen._now()):
			self.show(home="PM-1")
			n = big_screen.look(self.code)["n"]
			self.show(home="PM-2")
			self.assertEqual(big_screen.look(self.code, n)["state"]["home"], "PM-2")

	def test_nothing_private_travels(self):
		big_screen.join(self.code)
		self.show(notes="He earns well", budget=90_000_000, sheet={"budget_to": 1}, wish={"budget": 5}, list_price=77, live={"notes": "x", "evening": "a" * 500})
		text = json.dumps(big_screen.look(self.code))
		for word in ("earns", "90000000", "budget", "notes", "77", "a" * 61):
			self.assertNotIn(word, text)

	def test_wrong_kinds_of_values_are_dropped(self):
		out = big_screen.clean({
			"project": ["x"], "floor": "3", "tab": "admin", "photo": 10**9, "liked": ["a", 3, *"bcdefghi"], "welcome": "n" * 200, "currency": "<b>", "hour": 99, "home": {"a": 1}, "live": {"pan": {"a": 1}},
		})
		self.assertEqual(out, {"photo": 999, "liked": ["a", "b", "c", "d", "e"], "welcome": "n" * 60, "hour": 24.0, "live": {}})
		self.assertRaises(frappe.ValidationError, big_screen.clean, "text")

	def test_only_the_two_of_them_have_it(self):
		big_screen.join(self.code)
		self.show(home="PM-1")
		frappe.set_user(COLLEAGUE)
		self.assertEqual(big_screen.look(self.code), {"gone": True})
		self.assertEqual(self.show(home="PM-9"), {"gone": True})
		self.assertRaises(frappe.ValidationError, big_screen.join, self.code)
		big_screen.leave(self.code)
		big_screen.close(self.code)
		frappe.set_user(SALES_A)
		self.assertEqual(big_screen.look(self.code)["state"]["home"], "PM-1")
		for user in (NO_ROLE, "Guest"):
			frappe.set_user(user)
			self.assertRaises(frappe.PermissionError, big_screen.open_screen)
			self.assertRaises(frappe.PermissionError, big_screen.join, self.code)
			self.assertEqual(big_screen.look(self.code), {"gone": True})

	def test_a_colleague_takes_over_a_screen_that_was_left(self):
		big_screen.join(self.code)
		self.show(welcome="Mr Perera")
		big_screen._put(self.code, "led", big_screen._now() - big_screen.LEFT - 1)
		frappe.set_user(COLLEAGUE)
		big_screen.join(self.code)
		self.assertEqual(self.show(home="PM-3")["here"], True)
		frappe.set_user(SALES_A)
		got = big_screen.look(self.code)
		self.assertEqual(got["state"]["home"], "PM-3")
		self.assertNotIn("Perera", json.dumps(got))

	def test_the_next_person_begins_with_a_clean_screen(self):
		big_screen.join(self.code)
		self.show(welcome="Mr Perera")
		big_screen.leave(self.code)
		got = big_screen.look(self.code)
		self.assertEqual((got["by"], got["n"]), ("", 0))
		self.assertNotIn("state", got)
		frappe.set_user(COLLEAGUE)
		big_screen.join(self.code)
		frappe.set_user(SALES_A)
		self.assertNotIn("state", big_screen.look(self.code))

	def test_a_project_of_another_company_is_not_shown(self):
		frappe.set_user(SALES_B)
		big_screen.join(self.code)
		self.assertRaises(frappe.PermissionError, self.show, home="PM-1")

	def test_a_screen_that_was_closed_has_no_code(self):
		big_screen.join(self.code)
		big_screen.close(self.code)
		self.assertEqual(big_screen.look(self.code), {"gone": True})
		self.assertEqual(self.show(home="PM-1"), {"gone": True})
		self.assertRaises(frappe.ValidationError, big_screen.join, self.code)
		for bad in (None, "", "ABC", "ABCDEF9", ["x"], {"a": 1}):
			self.assertRaises(frappe.ValidationError, big_screen.join, bad)

	def test_the_phone_is_told_when_the_screen_is_silent(self):
		big_screen.join(self.code)
		big_screen._put(self.code, "seen", big_screen._now() - big_screen.SILENT - 1)
		self.assertFalse(big_screen.show(self.code)["here"])
