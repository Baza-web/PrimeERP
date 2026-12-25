# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""The family page, asking to hold a home, and the interest map that counts them (DECISIONS D59 to D61)."""

import frappe
from frappe.utils import add_days, cstr, getdate, nowdate

from primeos.prime_os import watch
from primeos.property import buyer_link, family, interest
from primeos.property import test_buyer_link as base
from primeos.property.test_studio import NO_ROLE, SALES_A, SALES_B, _user
from primeos.sales_pipeline import assistant, hold

ANN, BEN = "a" * 20, "b" * 20
MANAGER = "test-meeting-manager@primeos.test"
LEADER = "test-family-leader@primeos.test"


class FamilyCase(base.TestBuyerLink):
	"""Homes, links and people to try with. The parent's own tests run in its own module."""

	def as_(self, user, call, *args, **more):
		frappe.set_user(user)
		try:
			return call(*args, **more)
		finally:
			frappe.set_user("Administrator")

	def pages(self, **more):
		"""A link of two homes, with its family page: (link name, buyer's token, family's token)."""
		made, token = self.send(more_homes=[self.other.name], mobile="0771234567", **more)
		shared = family.share(token)  # `send` leaves us as the guest
		return made["name"], token, shared["path"].rsplit("/", 1)[-1]

	def status(self, unit):
		return frappe.db.get_value("Property Unit", unit.name, ["status", "active_reservation"])


# only the tests below run here
for _name in [n for n in dir(base.TestBuyerLink) if n.startswith("test_")]:
	setattr(FamilyCase, _name, None)


class TestFamily(FamilyCase):
	def test_the_family_page_is_there_only_once_the_buyer_opened_it(self):
		made, token = self.send()
		closed = family.token(made["name"])
		self.assertFalse(buyer_link.home(closed)["open"])
		shared = family.share(token)
		self.assertTrue(shared["on"] and shared["kept"])
		page = buyer_link.home(shared["path"].rsplit("/", 1)[-1])
		self.assertTrue(page["open"] and page["family"])
		self.assertEqual(page["home"]["code"], self.unit.unit_code)
		self.assertFalse(buyer_link.home(token)["family"])
		family.share(token, on=0)
		self.assertFalse(buyer_link.home(closed)["open"])

	def test_the_family_page_has_no_price_and_none_of_the_buyers_own_doings(self):
		_name, token, theirs = self.pages(show_price=1)
		self.assertTrue(buyer_link.home(token)["price"])
		page = buyer_link.home(theirs)
		self.assertIsNone(page["price"])
		self.assertEqual([h["price"] for h in page["homes"]], [None, None])
		self.assertEqual((page["visit"], page["favourites"], page["holds"]), (None, None, None))
		self.assertNotIn(cstr(base.PRICE), frappe.as_json(page))

	def test_the_family_cannot_act_for_the_buyer(self):
		name, _token, theirs = self.pages()
		self.assertFalse(buyer_link.favourite(theirs, 0, 1)["open"])
		self.assertFalse(buyer_link.ask_visit(theirs, day=add_days(nowdate(), 2), time="10:00", name="X", phone="0771234567")["open"])
		self.assertFalse(hold.ask(theirs, 0, phone="0771234567")["open"])
		self.assertFalse(hold.take_back(theirs)["open"])
		self.assertFalse(family.share(theirs, on=0)["open"])
		buyer_link.opened(theirs)
		self.assertEqual(frappe.db.get_value("Buyer Link", name, ["opens", "favourites", "family_on"]), (0, None, 1))
		self.assertFalse(frappe.db.exists("Site Visit", {"property_unit": self.unit.name}))

	def test_the_buyers_page_cannot_be_reached_from_the_familys(self):
		name, token, theirs = self.pages()
		self.assertNotEqual(token.rpartition("-")[2], theirs.rpartition("-")[2])
		self.assertFalse(buyer_link.home(f"{name}-{theirs.rpartition('-')[2]}")["open"])
		self.assertFalse(buyer_link.home(f"f.{name}-{token.rpartition('-')[2]}")["open"])
		self.assertIsNone(family.opinions(theirs)["path"])

	def test_everyone_says_what_they_think_and_may_change_their_mind(self):
		name, token, theirs = self.pages()
		family.give(theirs, ANN, " Ann  ", "Love it", "The view!", 0)
		family.give(theirs, BEN, "Ben", "Maybe", "", 1)
		got = family.give(theirs, ANN, "Aunt Ann", "Not for me", "Too high up", 0)["opinions"]
		self.assertEqual([(o["person"], o["code"], o["opinion"], o["mine"]) for o in got], [
			("Ben", self.other.unit_code, "Maybe", False), ("Aunt Ann", self.unit.unit_code, "Not for me", True),
		])
		# the buyer reads the same, and the salesperson too
		self.assertEqual({o["person"] for o in family.opinions(token)["opinions"]}, {"Ben", "Aunt Ann"})
		frappe.set_user(SALES_A)
		row = next(r for r in buyer_link.links(property_unit=self.unit.name) if r["name"] == name)
		self.assertEqual({o["person"] for o in row["family"]}, {"Ben", "Aunt Ann"})
		# a device's own word is not given out, nor kept as it came
		self.assertNotIn("person_key", frappe.as_json(row["family"]))
		self.assertFalse(frappe.db.exists("Family Opinion", {"person_key": ANN}))

	def test_an_opinion_needs_a_name_a_choice_and_a_page(self):
		_name, token, theirs = self.pages()
		for args in ((ANN, "", "Love it"), (ANN, "Ann", "Hate it"), ("short", "Ann", "Love it"), (None, "Ann", "Love it")):
			self.assertRaises(frappe.ValidationError, family.give, theirs, *args)
		self.assertFalse(family.give(token, ANN, "Ann", "Love it")["open"])
		self.assertFalse(family.give(theirs, ANN, "Ann", "Love it", n=7)["open"])
		self.assertFalse(family.give("f.x-y", ANN, "Ann", "Love it")["open"])
		frappe.set_user(SALES_A)
		self.assertFalse(family.give(theirs, ANN, "Ann", "Love it")["kept"])
		self.assertEqual(family.opinions(token)["opinions"], [])

	def test_a_page_takes_only_so_many_people(self):
		_name, _token, theirs = self.pages()
		for i in range(family.MAX_PEOPLE):
			family.give(theirs, f"person-number-{i:04d}", f"P{i}", "Maybe")
		self.assertRaises(frappe.ValidationError, family.give, theirs, ANN, "Ann", "Love it")
		# those who are there may still say more
		self.assertTrue(family.give(theirs, "person-number-0000", "P0", "Love it", n=1)["kept"])

	def test_an_opinion_is_taken_away_by_the_buyer_or_whoever_gave_it(self):
		_name, token, theirs = self.pages()
		first = family.give(theirs, ANN, "Ann", "Love it")["opinions"][0]["id"]
		self.assertEqual(len(family.take_away(theirs, first, BEN)["opinions"]), 1)
		self.assertEqual(len(family.take_away(theirs, first, ANN)["opinions"]), 0)
		second = family.give(theirs, BEN, "Ben", "Maybe")["opinions"][0]["id"]
		self.assertEqual(len(family.take_away(token, second)["opinions"]), 0)

	def test_a_link_that_is_deleted_or_ended_takes_the_family_page_with_it(self):
		name, _token, theirs = self.pages()
		family.give(theirs, ANN, "Ann", "Love it")
		family.looked(theirs, 0)
		frappe.set_user(SALES_A)
		buyer_link.switch_off(name)
		frappe.set_user("Guest")
		self.assertFalse(buyer_link.home(theirs)["open"])
		self.assertFalse(family.opinions(theirs)["open"])
		frappe.set_user("Administrator")
		frappe.delete_doc("Buyer Link", name)
		self.assertFalse(frappe.db.exists("Family Opinion", {"buyer_link": name}) or frappe.db.exists("Home Look", {"buyer_link": name}))

	def test_the_family_switch_cannot_be_written_by_hand(self):
		made, _token = self.send()
		frappe.set_user(SALES_A)
		doc = frappe.get_doc("Buyer Link", made["name"])
		doc.family_on = 1
		doc.save()
		self.assertFalse(frappe.db.get_value("Buyer Link", made["name"], "family_on"))

	def test_the_salesperson_is_told_what_the_family_thinks(self):
		name, _token, theirs = self.pages()
		family.give(theirs, ANN, "Ann", "Love it")
		family.give(theirs, BEN, "Ben", "Maybe")
		frappe.set_user(SALES_A)
		row = next(b for b in assistant.today(self.company)["rows"] if b["about"] == name)
		why = next(r["why"] for r in row["reasons"] if r["kind"] == "family")
		self.assertIn("2 people", why)
		self.assertIn(self.unit.unit_code, why)
		# what was said earlier still counts, and a home that is sold is no longer named
		why = lambda: next(r["why"] for b in self.as_(SALES_A, assistant.today, self.company)["rows"] if b["about"] == name for r in b["reasons"] if r["kind"] == "family")  # noqa: E731
		frappe.db.set_value("Family Opinion", {"buyer_link": name, "person": "Ann"}, "given_on", add_days(nowdate(), -5))
		self.assertIn(self.unit.unit_code, why())
		frappe.db.set_value("Property Unit", self.unit.name, "status", "Sold")
		self.assertNotIn(self.unit.unit_code, why())


class TestHold(FamilyCase):
	def setUp(self):
		super().setUp()
		_user(MANAGER, ["Sales Manager"], self.company)
		_user(LEADER, ["Team Leader"], self.company)
		self.group = frappe.db.get_value("Customer Group", {"is_group": 0, "name": ["not like", "_Test%"]})

	def asked(self, **more):
		made, token = self.send(mobile="0771234567", more_homes=[self.other.name], **more)
		got = hold.ask(token, 0, note="Until Friday please")
		frappe.set_user("Administrator")
		return frappe.db.get_value("Hold Request", {"buyer_link": made["name"]}), token, got

	def test_asking_holds_nothing_by_itself(self):
		name, token, got = self.asked()
		self.assertEqual([(h["code"], h["status"]) for h in got["holds"]], [(self.unit.unit_code, "Waiting")])
		self.assertEqual(self.status(self.unit), ("Available", None))
		doc = frappe.get_doc("Hold Request", name)
		self.assertEqual((doc.buyer_name, doc.company, doc.note), ("Mr Perera", self.company, "Until Friday please"))
		self.assertEqual(frappe.db.get_value("Lead", doc.lead, "lead_owner"), SALES_A)
		self.assertEqual(buyer_link.home(token)["holds"][0]["status"], "Waiting")
		self.assertTrue(frappe.db.exists("Notification Log", {"document_name": name, "for_user": SALES_A}))

	def test_one_home_waits_at_a_time_and_it_can_be_taken_back(self):
		name, token, _got = self.asked()
		frappe.set_user("Guest")
		hold.ask(token, 0)
		got = hold.ask(token, 1)
		self.assertEqual([h["code"] for h in got["holds"]], [self.other.unit_code])
		self.assertEqual(frappe.db.count("Hold Request", {"lead": frappe.db.get_value("Hold Request", name, "lead")}), 1)
		self.assertEqual(hold.take_back(token)["holds"], [])
		self.assertEqual(frappe.db.get_value("Hold Request", name, "status"), "Withdrawn")

	def test_only_the_buyer_asks_and_only_for_a_free_home(self):
		made, token = self.send(mobile="0771234567")
		frappe.set_user(SALES_A)
		self.assertFalse(hold.ask(token, 0)["kept"])
		frappe.set_user("Guest")
		self.assertFalse(hold.ask(buyer_link.qr_token(self.unit.name), 0, phone="0771234567")["open"])
		self.assertFalse(hold.ask(token, 3)["open"])
		frappe.db.set_value("Property Unit", self.unit.name, "status", "Reserved")
		self.assertRaises(frappe.ValidationError, hold.ask, token, 0)
		# one only shown as reserved for a demo is free
		frappe.db.set_value("Property Unit", self.unit.name, "status_is_demo", 1)
		self.assertTrue(hold.ask(token, 0)["kept"])
		self.assertEqual(frappe.db.count("Hold Request", {"buyer_link": made["name"]}), 1)

	def test_a_buyer_without_a_number_gives_one(self):
		_made, token = self.send()
		self.assertRaises(frappe.ValidationError, hold.ask, token, 0)
		self.assertTrue(hold.ask(token, 0, phone="077 765 4321")["kept"])

	def test_agreeing_reserves_the_home_for_that_buyer(self):
		name, token, _got = self.asked()
		until = add_days(nowdate(), 5)
		self.assertRaises(frappe.ValidationError, self.as_, SALES_A, hold.approve, name, self.unit.name, until)
		done = self.as_(MANAGER, hold.approve, name, self.unit.name, until, reply="With pleasure", customer_group=self.group, customer_type="Individual")
		self.assertEqual(self.status(self.unit), ("Reserved", done["reservation"]))
		row = frappe.get_doc("Reservation", done["reservation"])
		self.assertEqual((getdate(row.expiry_date), row.status), (getdate(until), "Active"))
		self.assertEqual(frappe.db.get_value("Customer", row.customer, "lead_name"), frappe.db.get_value("Hold Request", name, "lead"))
		frappe.set_user("Guest")
		held = buyer_link.home(token)["holds"][0]
		self.assertEqual((held["status"], getdate(held["until"]), held["reply"]), ("Held", getdate(until), "With pleasure"))
		# answered once
		self.assertRaises(frappe.ValidationError, self.as_, MANAGER, hold.decline, name, self.unit.name)

	def test_the_buyers_page_never_says_held_after_the_hold_ended(self):
		name, token, _got = self.asked()
		done = self.as_(SALES_A, hold.approve, name, self.unit.name, add_days(nowdate(), 2), customer_group=self.group)
		frappe.get_doc("Reservation", done["reservation"]).cancel_reservation()
		frappe.set_user("Guest")
		self.assertEqual((hold.of_link(frappe.db.get_value("Hold Request", name, "buyer_link"))[0]["status"], self.status(self.unit)[0]), ("Ended", "Available"))
		# and may ask again
		self.assertEqual(hold.ask(token, 0)["holds"][0]["status"], "Waiting")

	def test_two_buyers_cannot_both_have_it(self):
		first, _token, _got = self.asked()
		second, _token2, _got2 = self.asked()
		frappe.db.set_value("Hold Request", second, "lead", frappe.get_doc({
			"doctype": "Lead", "first_name": f"Other {self.tag}", "company": self.company}).insert(ignore_permissions=True).name)
		rows = {r["name"]: r for r in self.as_(SALES_A, hold.requests, self.company)["rows"]}
		self.assertEqual((rows[first]["others"], rows[second]["others"]), (1, 1))
		self.as_(SALES_A, hold.approve, first, self.unit.name, add_days(nowdate(), 2), customer_group=self.group)
		self.assertRaises(frappe.ValidationError, self.as_, SALES_A, hold.approve, second, self.unit.name, add_days(nowdate(), 2), customer_group=self.group)
		self.assertEqual(self.status(self.unit)[1], frappe.db.get_value("Hold Request", first, "reservation"))
		self.assertEqual(frappe.db.get_value("Hold Request", second, "status"), "Waiting")

	def test_an_answer_is_about_the_home_on_the_screen(self):
		name, token, _got = self.asked()
		frappe.set_user("Guest")
		self.assertRaises(frappe.ValidationError, hold.ask, token, 1, code=self.unit.unit_code)
		hold.ask(token, 1, code=self.other.unit_code)
		until = add_days(nowdate(), 2)
		for call, more in ((hold.approve, {"until": until, "customer_group": self.group}), (hold.decline, {})):
			self.assertRaises(frappe.ValidationError, self.as_, SALES_A, call, name, self.unit.name, **more)
			self.assertRaises(frappe.ValidationError, self.as_, SALES_A, call, name, **more)
		self.assertEqual([self.status(u)[0] for u in (self.unit, self.other)], ["Available", "Available"])
		self.as_(SALES_A, hold.approve, name, self.other.name, until, customer_group=self.group)
		self.assertEqual([self.status(u)[0] for u in (self.unit, self.other)], ["Available", "Reserved"])

	def test_a_number_on_record_for_somebody_else_is_not_taken_for_the_buyer(self):
		known = frappe.get_doc({"doctype": "Lead", "first_name": "Agent Fernando", "mobile_no": "+94771234567", "company": self.company}).insert(ignore_permissions=True).name
		name, _token, _got = self.asked()
		self.assertEqual(frappe.db.get_value("Hold Request", name, ["lead", "mobile"]), (known, "+94771234567"))
		row = next(r for r in self.as_(SALES_A, hold.requests, self.company)["rows"] if r["name"] == name)
		self.assertEqual((row["on_record"], row["needs_group"]), ("Agent Fernando", True))
		until = add_days(nowdate(), 2)
		self.assertRaises(frappe.ValidationError, self.as_, SALES_A, hold.approve, name, self.unit.name, until, customer_group=self.group)
		done = self.as_(MANAGER, hold.approve, name, self.unit.name, until, customer_group=self.group, person="New")
		customer = frappe.db.get_value("Reservation", done["reservation"], "customer")
		self.assertEqual(frappe.db.get_value("Customer", customer, "customer_name"), "Mr Perera")
		self.assertFalse(frappe.db.exists("Customer", {"lead_name": known}))

	def test_a_hold_past_its_day_gives_no_day_and_an_ended_one_no_words(self):
		name, token, _got = self.asked()
		done = self.as_(SALES_A, hold.approve, name, self.unit.name, add_days(nowdate(), 2), reply="See you Thursday", customer_group=self.group)
		link = frappe.db.get_value("Hold Request", name, "buyer_link")
		frappe.db.set_value("Reservation", done["reservation"], "expiry_date", add_days(nowdate(), -1))
		self.assertEqual([(h["status"], h["until"]) for h in hold.of_link(link)], [("Held", None)])
		frappe.get_doc("Reservation", done["reservation"]).cancel_reservation()
		self.assertEqual([(h["status"], h["reply"]) for h in hold.of_link(link)], [("Ended", "")])

	def test_a_request_for_a_hidden_project_can_be_answered(self):
		name, _token, _got = self.asked()
		frappe.db.set_value("Project", self.unit.project, "is_active", "No")
		self.assertIn(name, [r["name"] for r in self.as_(SALES_A, hold.requests, self.company)["rows"]])

	def test_who_may_answer(self):
		name, _token, _got = self.asked()
		until = add_days(nowdate(), 2)
		for user in (LEADER, SALES_B, NO_ROLE, "Guest"):
			self.assertRaises(frappe.PermissionError, self.as_, user, hold.approve, name, self.unit.name, until, customer_group=self.group)
			self.assertRaises(frappe.PermissionError, self.as_, user, hold.decline, name, self.unit.name)
		self.assertFalse(self.as_(LEADER, hold.requests, self.company)["may_decide"])
		self.assertRaises(frappe.PermissionError, self.as_, SALES_B, hold.requests, self.company)
		self.assertNotIn(name, [r["name"] for r in self.as_(SALES_B, hold.requests)["rows"]])
		for bad in (nowdate(), add_days(nowdate(), 31), "never", None):
			self.assertRaises(frappe.ValidationError, self.as_, SALES_A, hold.approve, name, self.unit.name, bad, customer_group=self.group)
		# nobody writes the answer into the record by hand
		self.assertRaises(frappe.PermissionError, self.as_, MANAGER, frappe.get_doc("Hold Request", name).save)

	def test_declining_leaves_the_home_on_sale_and_tells_the_buyer(self):
		name, token, _got = self.asked()
		self.as_(SALES_A, hold.decline, name, self.unit.name, "It is promised to somebody else.")
		self.assertEqual(self.status(self.unit), ("Available", None))
		frappe.set_user("Guest")
		self.assertEqual(buyer_link.home(token)["holds"][0]["reply"], "It is promised to somebody else.")

	def test_the_salesperson_and_the_panel_hear_of_it(self):
		name, _token, _got = self.asked()
		lead = frappe.db.get_value("Hold Request", name, "lead")
		rows = self.as_(SALES_A, assistant.today, self.company)["rows"]
		self.assertEqual(next(b for b in rows if b["about"] == lead)["reasons"][0]["kind"], "hold_asked")
		panel = self.as_(MANAGER, watch.panel, self.company)
		sales = next(d for d in panel["departments"] if d["key"] == "sales")
		self.assertTrue(next(r for r in sales["rules"] if r["key"] == "hold_requests")["waiting"])
		self.as_(SALES_A, hold.decline, name, self.unit.name)
		rows = self.as_(SALES_A, assistant.today, self.company)["rows"]
		self.assertFalse(any(r["kind"] == "hold_asked" for b in rows for r in b["reasons"]))


class TestInterest(FamilyCase):
	def map(self, days=0, user=SALES_A):
		got = self.as_(user, interest.report, self.project.name, days)
		return {h["name"]: h for h in got["homes"]}, got

	def test_it_counts_buyers_not_clicks(self):
		_name, token, theirs = self.pages()
		frappe.set_user("Guest")
		for _i in range(3):
			family.looked(token, 0)
		family.looked(theirs, 0)
		buyer_link.favourite(token, 0, 1)
		family.give(theirs, ANN, "Ann", "Love it", n=0)
		buyer_link.ask_visit(token, day=add_days(nowdate(), 2), time="10:00", n=0)
		hold.ask(token, 0)
		homes, got = self.map()
		home = homes[self.unit.name]
		self.assertEqual([home[s] for s in ("all", "looked", "loved", "meeting", "visit", "hold")], [1, 1, 1, 0, 1, 1])
		self.assertEqual((homes[self.other.name]["all"], got["buyers"]), (0, 1))
		seen = self.as_(SALES_A, interest.who, self.unit.name)
		self.assertEqual([(r["buyer"], r["signs"]) for r in seen["rows"]], [("Mr Perera", ["looked", "loved", "visit", "hold"])])

	def test_passers_by_are_counted_apart(self):
		frappe.set_user("Guest")
		code = buyer_link.qr_token(self.unit.name)
		family.looked(code, 0)
		family.looked(code, 0)
		homes, got = self.map()
		self.assertEqual((homes[self.unit.name]["scans"], homes[self.unit.name]["all"], got["scans"]), (2, 0, 2))

	def test_a_colleague_looking_is_not_interest(self):
		_made, token = self.send()
		frappe.set_user(SALES_A)
		family.looked(token, 0)
		self.assertFalse(frappe.db.exists("Home Look", {"property_unit": self.unit.name}))

	def test_a_meeting_counts_the_homes_they_were_shown(self):
		lead = frappe.get_doc({"doctype": "Lead", "first_name": f"Met {self.tag}", "company": self.company}).insert(ignore_permissions=True).name
		meeting = frappe.get_doc({"doctype": "Client Meeting", "lead": lead, "project": self.project.name, "salesperson": SALES_A}).insert(ignore_permissions=True)
		frappe.db.set_value("Client Meeting", meeting.name, {"looked_at": f"{self.unit.name}\n{self.other.name}", "first_choice": self.unit.name})
		homes, _got = self.map()
		self.assertEqual((homes[self.unit.name]["meeting"], homes[self.other.name]["meeting"]), (1, 1))

	def test_a_period_leaves_out_what_is_older(self):
		_made, token = self.send()
		family.looked(token, 0)
		frappe.db.sql("update `tabHome Look` set looked_on = %s where property_unit = %s", (add_days(nowdate(), -20), self.unit.name))
		self.assertEqual([self.map(d)[0][self.unit.name]["looked"] for d in (7, 30, 0)], [0, 1, 1])

	def test_only_the_sales_people_of_that_company_see_it(self):
		for user in (SALES_B, NO_ROLE, "Guest"):
			self.assertRaises(frappe.PermissionError, self.as_, user, interest.report, self.project.name)
			self.assertRaises(frappe.PermissionError, self.as_, user, interest.who, self.unit.name)

	def test_a_home_with_all_of_this_can_be_deleted(self):
		_name, token, theirs = self.pages()
		family.looked(token, 0)
		family.give(theirs, ANN, "Ann", "Love it")
		family.looked(token, 1)
		hold.ask(token, 0)
		frappe.set_user("Administrator")
		frappe.delete_doc("Property Unit", self.unit.name)
		self.assertFalse(frappe.db.exists("Home Look", {"buyer_link": _name}))
		for doctype in ("Home Look", "Family Opinion", "Hold Request"):
			self.assertFalse(frappe.db.exists(doctype, {"property_unit": self.unit.name}))
