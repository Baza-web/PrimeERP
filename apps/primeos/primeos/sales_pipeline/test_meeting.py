# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""The meeting guide's client sheet: kept for a lead, by its own company's sales people only."""

import json

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, cstr, nowdate

from primeos.property import buyer_link
from primeos.property.test_studio import NO_ROLE, SALES_A, SALES_B, _user
from primeos.sales_pipeline import meeting

SHEET = {
	"purpose": "Rental income", "bedrooms": 2, "view": "Marina view", "floors": "Higher floors", "priorities": ["The view", "Return"],
	"timeline": "1 to 3 months", "concerns": ["Leasehold"], "deciders": "With their spouse", "payment_plan": "Monthly instalments",
	"payment_method": "Bank transfer", "funding": "Own funds", "budget_from": 100, "budget_to": 200, "next_step": "Second visit",
	"temperature": "Warm", "temperature_by_hand": 0, "nationality": "Sri Lanka", "profession": "Doctor", "notes": "Likes the pool", "stage": 8,
}


class TestMeeting(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		self.company, self.other = companies[0], companies[1]
		_user(SALES_A, ["Sales Executive"], self.company)
		_user(SALES_B, ["Sales Executive"], self.other)
		_user(NO_ROLE, [])
		self.tag = frappe.generate_hash(length=6)
		self.project = self.new_project("A", self.company)
		self.homes = [self.home(self.project, n) for n in "12"]
		frappe.set_user(SALES_A)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def new_project(self, code, company):
		return frappe.get_doc({"doctype": "Project", "project_name": f"Test Meeting {code} {self.tag}", "company": company}).insert().name

	def home(self, project, code):
		return frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TM{code}-{self.tag}", "project": project,
			"company": frappe.db.get_value("Project", project, "company"), "floor_no": "3", "list_price": 100,
		}).insert().name

	def begin(self, **more):
		return meeting.start(self.project, **{"name": f"Buyer {self.tag}", **more})

	def save(self, name, finished=0, **change):
		return meeting.save(name, json.dumps({**SHEET, **change}), finished=finished)

	def test_the_answers_are_on_the_lead(self):
		made = self.begin()
		self.assertEqual(frappe.db.get_value("Lead", made["lead"], ["prime_project", "lead_owner", "company"]), (self.project, SALES_A, self.company))
		on = cstr(add_days(nowdate(), 5))
		self.save(made["name"], finished=1, homes=[*self.homes, self.homes[0]], first_choice=self.homes[1], second_choice=self.homes[0], next_step_on=on)
		out = meeting.of_lead(made["lead"])
		sheet = out["latest"]["sheet"]
		self.assertEqual(out["count"], 1)
		self.assertEqual({k: sheet[k] for k in SHEET if k != "stage"}, {k: v for k, v in SHEET.items() if k != "stage"})
		self.assertEqual(sheet["next_step_on"], on)
		self.assertEqual(out["latest"]["homes"], [f"TM1-{self.tag}", f"TM2-{self.tag}"])
		self.assertEqual((out["latest"]["first_choice"], out["latest"]["second_choice"]), (f"TM2-{self.tag}", f"TM1-{self.tag}"))

	def test_a_meeting_is_picked_up_where_it_stopped(self):
		made = self.begin()
		self.save(made["name"], stage=4, homes=self.homes, first_choice=self.homes[1])
		again = meeting.resume(made["name"])
		self.assertEqual((again["homes"], again["first_choice"]), (self.homes, self.homes[1]))
		self.assertIn(made["name"], [m["name"] for m in meeting.unfinished(self.project)])
		self.assertEqual((meeting.resume(made["name"])["stage"], meeting.resume(made["name"])["sheet"]["purpose"]), (4, "Rental income"))
		self.save(made["name"], finished=1)
		self.assertNotIn(made["name"], [m["name"] for m in meeting.unfinished(self.project)])
		# an answer taken back is empty again
		self.save(made["name"], purpose="", bedrooms=0, priorities=[], next_step_on="")
		sheet = meeting.resume(made["name"])["sheet"]
		self.assertEqual((sheet["purpose"], sheet["bedrooms"], sheet["priorities"], sheet["next_step_on"]), ("", 0, [], ""))

	def test_a_known_number_is_the_same_lead(self):
		one = self.begin(phone="0771234567")
		two = self.begin(name="Another spelling", phone="+94 77 123 4567")
		self.assertEqual(one["lead"], two["lead"])
		self.assertRaises(frappe.ValidationError, self.begin, phone="12")
		# one who asked not to be contacted and walks in is that lead too, and it is said
		self.assertFalse(two["not_to_contact"])
		frappe.db.set_value("Lead", one["lead"], "status", "Do Not Contact")
		three = self.begin(phone="0771234567")
		self.assertEqual((three["lead"], three["not_to_contact"]), (one["lead"], True))
		self.assertRaises(frappe.ValidationError, self.begin, name=" ")
		self.save(two["name"], purpose="Holiday home")
		self.assertEqual(meeting.of_lead(one["lead"])["count"], 3)

	def test_another_company_neither_sees_nor_changes_it(self):
		made = self.begin()
		for user in (SALES_B, NO_ROLE, "Guest"):
			frappe.set_user(user)
			for call in (
				lambda: meeting.start(self.project, name="X"), lambda: meeting.resume(made["name"]), lambda: self.save(made["name"]),
				lambda: meeting.of_lead(made["lead"]),
			):
				self.assertRaises(frappe.PermissionError, call)
		frappe.set_user(SALES_B)
		self.assertRaises(frappe.PermissionError, meeting.unfinished, self.project)

	def test_without_leads_a_known_and_an_unknown_number_get_the_same_answer(self):
		self.begin(phone="0771234567")
		frappe.set_user("Administrator")
		_user(NO_ROLE, ["Team Leader"], self.company)
		if frappe.has_permission("Lead", "create", user=NO_ROLE):
			self.skipTest("This site gives a Team Leader leads.")
		frappe.set_user(NO_ROLE)
		said = []
		for number in ("0771234567", "0779999999"):
			frappe.clear_messages()
			with self.assertRaises(frappe.PermissionError) as refused:
				self.begin(phone=number)
			said.append(str(refused.exception))
		self.assertEqual(said[0], said[1])

	def test_a_lead_or_home_of_somewhere_else_is_refused(self):
		made = self.begin()
		frappe.set_user("Administrator")
		away = self.new_project("B", self.other)
		stranger = self.home(away, "9")
		theirs = frappe.get_doc({"doctype": "Lead", "first_name": f"Theirs {self.tag}", "company": self.other}).insert().name
		self.assertRaises(frappe.ValidationError, meeting.start, self.project, lead=theirs)
		frappe.set_user(SALES_A)
		self.assertRaises(frappe.PermissionError, meeting.start, self.project, lead=theirs)
		self.assertRaises(frappe.ValidationError, self.save, made["name"], homes=[stranger])
		self.assertRaises(frappe.ValidationError, self.save, made["name"], first_choice=stranger)

	def test_only_the_sheet_is_taken_and_only_real_answers(self):
		made = self.begin()
		self.save(made["name"], salesperson="Administrator", lead="x", company=self.other, owner="Guest")
		doc = frappe.get_doc("Client Meeting", made["name"])
		self.assertEqual((doc.salesperson, doc.lead, doc.company), (SALES_A, made["lead"], self.company))
		for wrong in ({"purpose": "Anything"}, {"temperature": "Boiling"}, {"next_step_on": "soon"}, {"budget_from": 5, "budget_to": 1}, {"budget_from": -1}):
			self.assertRaises(frappe.ValidationError, self.save, made["name"], **wrong)
		self.assertRaises(frappe.ValidationError, meeting.save, made["name"], "[]")

	def test_it_goes_with_the_lead_and_lets_go_of_a_deleted_home(self):
		made = self.begin()
		self.save(made["name"], homes=self.homes, first_choice=self.homes[0])
		frappe.set_user("Administrator")
		frappe.delete_doc("Property Unit", self.homes[0])
		kept = meeting.resume(made["name"])
		self.assertEqual((kept["homes"], kept["first_choice"]), ([self.homes[1]], None))
		self.assertEqual(meeting.of_lead(made["lead"])["latest"]["currency"], frappe.db.get_value("Company", self.company, "default_currency"))
		frappe.delete_doc("Property Unit", self.homes[1])
		# a lead keeps its project from being deleted; one that was only met about it does not
		self.assertRaises(frappe.LinkExistsError, frappe.delete_doc, "Project", self.project)
		frappe.db.set_value("Lead", made["lead"], "prime_project", None)
		frappe.delete_doc("Project", self.project)
		left = meeting.of_lead(made["lead"])["latest"]
		self.assertEqual((left["project"], left["finished"], left["sheet"]["purpose"]), (None, 1, "Rental income"))
		frappe.delete_doc("Lead", made["lead"])
		self.assertFalse(frappe.db.exists("Client Meeting", made["name"]))
		self.assertFalse(frappe.db.exists("Buyer Link Home", {"parent": made["name"]}))

	def test_the_thank_you_says_only_what_is_on_record(self):
		made = self.begin(phone="077 555 1234")
		third = self.elsewhere()
		self.save(made["name"], homes=[self.homes[0]], looked_at=[*self.homes, third, "nothing", self.homes[1]])
		out = meeting.thanks(made["name"])
		self.assertEqual(([h["name"] for h in out["liked"]], [h["name"] for h in out["looked_at"]]), ([self.homes[0]], [self.homes[1]]))
		self.assertEqual((out["liked"][0]["price"], out["liked"][0]["floor"], out["mobile"], out["page"], out["task"]), (100, 3, "94775551234", None, None))
		self.assertNotIn("Likes the pool", json.dumps(out, default=str))
		self.save(made["name"], finished=1, homes=[self.homes[0]])
		self.assertTrue(meeting.thanks(made["name"])["task"])
		link = buyer_link.create(self.homes[0], f"Buyer {self.tag}")
		self.assertEqual(meeting.thanks(made["name"])["page"], link["path"])
		self.assertEqual(meeting.resume(made["name"])["looked_at"], self.homes)
		# a sold home has no price to tell
		frappe.db.set_value("Property Unit", self.homes[0], "status", "Sold")
		self.assertEqual((meeting.thanks(made["name"])["liked"][0]["price"], meeting.thanks(made["name"])["liked"][0]["gone"]), (None, True))
		frappe.set_user(SALES_B)
		self.assertRaises(frappe.PermissionError, meeting.thanks, made["name"])

	def test_a_recommended_home_is_not_called_liked(self):
		made = self.begin()
		self.save(made["name"], homes=[], first_choice=self.homes[0], second_choice=self.homes[1], looked_at=[self.homes[1]])
		out = meeting.thanks(made["name"])
		self.assertEqual((out["liked"], [h["name"] for h in out["looked_at"]]), ([], [self.homes[1]]))

	def test_the_page_of_a_namesake_is_not_sent(self):
		made = self.begin(phone="077 555 1234")
		buyer_link.create(self.homes[0], f"Buyer {self.tag}", mobile="0775559999")
		self.assertIsNone(meeting.thanks(made["name"])["page"])
		own = buyer_link.create(self.homes[1], f"Mrs Buyer {self.tag}", mobile="0775551234")
		self.assertEqual(meeting.thanks(made["name"])["page"], own["path"])

	def test_no_thank_you_for_one_who_asked_not_to_be_contacted(self):
		made = self.begin()
		frappe.db.set_value("Lead", made["lead"], "status", "Do Not Contact")
		self.assertTrue(meeting.thanks(made["name"])["not_to_contact"])

	def elsewhere(self):
		frappe.set_user("Administrator")
		name = self.home(self.new_project("C", self.company), "9")
		frappe.set_user(SALES_A)
		return name
