# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""My Workspace: whom to contact today, the morning summary and the morning notice."""

import json

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_to_date, cstr, getdate, now_datetime, nowdate

from primeos.prime_os import morning, watch
from primeos.property.test_studio import NO_ROLE, SALES_A, SALES_B, _user
from primeos.sales_pipeline import assistant, follow_up

MANAGER = "test-meeting-manager@primeos.test"
MATE = "test-assistant-mate@primeos.test"


class TestAssistant(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		self.company, self.other = companies[0], companies[1]
		_user(SALES_A, ["Sales Executive"], self.company)
		_user(MATE, ["Sales Executive"], self.company)
		_user(SALES_B, ["Sales Executive"], self.other)
		_user(MANAGER, ["Sales Manager"], self.company)
		_user(NO_ROLE, [])
		self.tag = frappe.generate_hash(length=6)
		self.today = getdate(nowdate())

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def lead(self, name="Buyer", status="Open", owner=SALES_A, days=0, **more):
		"""A buyer who came in some days ago. `more` goes straight to the record."""
		doc = frappe.get_doc({
			"doctype": "Lead", "lead_name": f"{name} {self.tag}", "company": self.company, "status": "Open", "lead_owner": owner,
			"mobile_no": "0770001234", "email_id": f"{name.lower()}.{self.tag}@example.com",
		}).insert(ignore_permissions=True)
		frappe.db.set_value("Lead", doc.name, {"status": status, "lead_owner": owner, "creation": add_to_date(now_datetime(), days=-days), **more}, update_modified=False)
		return doc.name

	def visit(self, lead, status="Scheduled", when=None, **more):
		doc = frappe.get_doc({
			"doctype": "Site Visit", "lead": lead, "company": self.company, "status": status, "requested_on": now_datetime(),
			"scheduled_on": when or f"{nowdate()} 23:59:00", **more,
		})
		doc.flags.ignore_mandatory = doc.flags.ignore_validate = doc.flags.ignore_links = True
		doc.db_insert()
		return doc.name

	def task(self, lead, kind="Next step", late=0, about="Second visit", person=SALES_A):
		return frappe.get_doc({
			"doctype": follow_up.DOCTYPE, "lead": lead, "company": self.company, "buyer_name": lead, "kind": kind, "about": about,
			"due_on": add_days(nowdate(), -late), "salesperson": person, "status": "Open",
		}).insert(ignore_permissions=True).name

	def rows(self, user=SALES_A, **args):
		frappe.set_user(user)
		try:
			got = assistant.today(self.company, **args)
		finally:
			frappe.set_user("Administrator")
		return {b["about"]: b for b in got["rows"]}, got

	def test_the_most_pressing_come_first(self):
		new, old = self.lead("New"), self.lead("Old", days=30)
		promised, visiting, quiet = self.lead("Promised", "Interested"), self.lead("Visiting", "Replied"), self.lead("Quiet", "Interested", days=40)
		self.task(promised)
		self.visit(visiting)
		rows, got = self.rows()
		mine = [b["about"] for b in got["rows"] if b["about"] in (new, old, promised, visiting, quiet)]
		self.assertEqual(mine, [visiting, promised, new, old, quiet])
		self.assertIn("40 days", rows[quiet]["reasons"][0]["why"])
		self.assertEqual(rows[new]["mobile"], "94770001234")
		self.assertFalse(got["failed"])

	def test_one_buyer_has_one_place_with_every_reason(self):
		lead = self.lead("Twice", "Replied")
		self.task(lead, late=2)
		self.task(lead, "Thank-you")
		self.visit(lead)
		rows, got = self.rows()
		self.assertEqual([r["kind"] for r in rows[lead]["reasons"]], ["visit", "follow_up", "follow_up"])
		self.assertIn("2 days late", rows[lead]["reasons"][1]["why"])
		self.assertEqual(sum(1 for b in got["rows"] if b["about"] == lead), 1)

	def test_a_visit_means_the_enquiry_was_answered(self):
		lead = self.lead("Booked")
		self.visit(lead)
		self.assertEqual([r["kind"] for r in self.rows()[0][lead]["reasons"]], ["visit"])

	def test_everyone_sees_their_own_buyers(self):
		mine, theirs, nobody = self.lead("Mine"), self.lead("Theirs", owner=MATE), self.lead("Nobody", owner=None)
		rows, got = self.rows()
		self.assertIn(mine, rows)
		self.assertNotIn(theirs, rows)
		self.assertNotIn(nobody, rows)
		self.assertFalse(got["manager"])
		# asking for the team changes nothing for a salesperson
		self.assertNotIn(theirs, self.rows(everyone=1)[0])
		self.assertIn(nobody, self.rows(MANAGER)[0])
		self.assertNotIn(mine, self.rows(MANAGER)[0])
		self.assertLessEqual({mine, theirs, nobody}, set(self.rows(MANAGER, everyone=1)[0]))

	def test_another_company_and_other_people_see_nothing(self):
		lead = self.lead("Private")
		frappe.set_user(SALES_B)
		self.assertNotIn(lead, [b["about"] for b in assistant.today(everyone=1)["rows"]])
		with self.assertRaises(frappe.PermissionError):
			assistant.today(self.company)
		with self.assertRaises(frappe.PermissionError):
			assistant.contacted("Lead", lead, "Call")
		frappe.set_user(NO_ROLE)
		self.assertFalse(assistant.today()["sells"])
		with self.assertRaises(frappe.PermissionError):
			assistant.contacted("Lead", lead, "Call")

	def test_contacted_writes_it_down_and_plans_the_next_step(self):
		lead = self.lead("Reached")
		first, promised = self.task(lead, about="Call back"), self.task(lead, "Written answers", about="How long is the lease?")
		frappe.set_user(SALES_A)
		assistant.contacted("Lead", lead, "Call", 1, "Wants floor 12", json.dumps([first]), "Second visit", cstr(add_days(nowdate(), 3)))
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Lead", lead, "status"), "Replied")
		self.assertEqual(frappe.db.get_value(follow_up.DOCTYPE, first, "status"), "Done")
		self.assertEqual(frappe.db.get_value(follow_up.DOCTYPE, promised, "status"), "Open")
		plan = frappe.get_all(follow_up.DOCTYPE, filters={"lead": lead, "kind": "Next step", "status": "Open"}, fields=["about", "due_on", "salesperson"])
		self.assertEqual([(p.about, getdate(p.due_on), p.salesperson) for p in plan], [("Second visit", getdate(add_days(nowdate(), 3)), SALES_A)])
		rows, got = self.rows()
		self.assertNotIn(lead, rows)
		self.assertGreaterEqual(got["done"], 1)

	def test_no_answer_brings_them_back_tomorrow(self):
		lead = self.lead("Silent")
		task = self.task(lead)
		frappe.set_user(SALES_A)
		assistant.contacted("Lead", lead, "Call", 0, None, json.dumps([task]))
		frappe.set_user("Administrator")
		self.assertEqual((frappe.db.get_value("Lead", lead, "status"), frappe.db.get_value(follow_up.DOCTYPE, task, "status")), ("Open", "Open"))
		self.assertNotIn(lead, self.rows()[0])
		frappe.db.set_value(assistant.CONTACT, {"about": lead}, "contacted_on", add_to_date(now_datetime(), days=-1))
		row = self.rows()[0][lead]
		self.assertFalse(row["last"]["reached"])

	def test_a_visit_asked_for_since_brings_them_back_today(self):
		lead = self.lead("Again")
		frappe.set_user(SALES_A)
		assistant.contacted("Lead", lead, "WhatsApp")
		frappe.set_user("Administrator")
		self.assertNotIn(lead, self.rows()[0])
		self.visit(lead, "Requested", f"{add_days(nowdate(), 4)} 10:00:00", requested_on=add_to_date(now_datetime(), minutes=5))
		self.assertEqual([r["kind"] for r in self.rows()[0][lead]["reasons"]], ["visit_asked"])

	def test_those_who_asked_to_be_left_alone(self):
		lead = self.lead("Closed", "Do Not Contact", days=40)
		self.assertNotIn(lead, self.rows()[0])
		self.visit(lead)
		self.assertIn(lead, self.rows()[0])

	def test_another_buyers_task_is_not_closed(self):
		lead, other = self.lead("One"), self.lead("Two")
		task = self.task(other)
		frappe.set_user(SALES_A)
		assistant.contacted("Lead", lead, "Call", 1, None, json.dumps([task]))
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value(follow_up.DOCTYPE, task, "status"), "Open")

	def test_bad_words_are_refused(self):
		lead = self.lead("Refused")
		frappe.set_user(SALES_A)
		for about_type, how, day in (("User", "Call", None), ("Lead", "Pigeon", None), ("Lead", "Call", cstr(add_days(nowdate(), -1)))):
			with self.assertRaises(frappe.ValidationError):
				assistant.contacted(about_type, lead, how, next_step="Visit", next_on=day)
		self.assertFalse(frappe.db.exists(assistant.CONTACT, {"about": lead}))

	def deal(self, doctype, customer, company, **more):
		doc = frappe.get_doc({"doctype": doctype, "name": f"T-{frappe.generate_hash(length=8)}", "customer": customer, "company": company, **more})
		doc.flags.ignore_mandatory = doc.flags.ignore_links = doc.flags.ignore_validate = True
		doc.db_insert()
		frappe.db.set_value(doctype, doc.name, "owner", more.get("owner") or SALES_A, update_modified=False)
		return doc.name

	def customer(self, lead=None):
		doc = frappe.get_doc({
			"doctype": "Customer", "customer_name": f"Holder {self.tag}", "customer_type": "Individual", "mobile_no": "0770009999",
			"customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}), "territory": frappe.db.get_value("Territory", {"is_group": 0}),
		}).insert(ignore_permissions=True)
		frappe.db.set_value("Customer", doc.name, {"lead_name": lead, "mobile_no": "0770009999"})
		return doc.name

	def test_a_request_from_nowhere_reaches_the_manager(self):
		"""One who scanned a QR code belongs to "Guest"; one whose salesperson left, to somebody gone."""
		scanned, left = self.lead("Scanned", owner="Guest"), self.lead("Left", owner=MATE)
		self.visit(scanned, "Requested", f"{add_days(nowdate(), 2)} 10:00:00")
		self.assertNotIn(left, self.rows(MANAGER)[0])
		frappe.db.set_value("User", MATE, "enabled", 0)
		rows, _got = self.rows(MANAGER)
		self.assertEqual((rows[scanned]["person"], rows[left]["person"]), ("", ""))
		self.assertNotIn(scanned, self.rows()[0])

	def test_a_visit_whose_time_has_passed(self):
		asked, over, long_ago = self.lead("Asked"), self.lead("Over", "Replied"), self.lead("Long", "Replied")
		self.visit(asked, "Requested", f"{add_days(nowdate(), -2)} 10:00:00")
		self.visit(over, when=add_to_date(now_datetime(), minutes=-5))
		self.visit(long_ago, "Requested", f"{add_days(nowdate(), -20)} 10:00:00")
		rows, _got = self.rows()
		self.assertEqual([r["kind"] for r in rows[asked]["reasons"]], ["visit_passed"])
		self.assertNotIn(over, rows)
		self.assertNotIn(long_ago, rows)

	def test_not_answered_is_said_only_when_nobody_did(self):
		seen, quoted = self.lead("Seen", days=5), self.lead("Quoted", days=5)
		self.visit(seen, "Completed", f"{add_days(nowdate(), -3)} 10:00:00")
		self.deal("Property Quotation", None, self.company, lead=quoted, status="Sent", valid_till=add_days(nowdate(), 10))
		rows, _got = self.rows()
		self.assertNotIn(seen, rows)
		self.assertNotIn(quoted, rows)

	def test_a_shared_customer_has_a_story_in_each_company(self):
		customer = self.customer()
		for company, owner in ((self.company, SALES_A), (self.other, SALES_B)):
			self.deal("Reservation", customer, company, status="Active", expiry_date=add_days(nowdate(), 1), owner=owner)
		frappe.set_user(SALES_B)
		assistant.contacted("Customer", customer, "Call", 1, "A private word", company=self.other)
		with self.assertRaises(frappe.PermissionError):
			assistant.contacted("Customer", customer, "Call", company=self.company)
		self.assertNotIn(customer, [b["about"] for b in assistant.today(self.other)["rows"]])
		row = self.rows()[0][customer]
		self.assertIsNone(row["last"])
		# a number written the local way is read as the company's country writes it
		self.assertEqual(row["mobile"], "94770009999")

	def test_a_hold_is_seen_when_the_buyer_was_another_companys_lead(self):
		lead = self.lead("Elsewhere", "Converted")
		frappe.db.set_value("Lead", lead, "company", self.other)
		customer = self.customer(lead)
		self.deal("Reservation", customer, self.company, status="Active", expiry_date=nowdate())
		self.assertEqual(self.rows()[0][customer]["reasons"][0]["kind"], "hold")

	def test_a_quotation_for_a_home_that_has_gone(self):
		lead = self.lead("Offered")
		customer = self.customer(lead)
		home = frappe.db.get_value("Property Unit", {"company": self.company, "status": "Available"})
		offer = self.deal("Property Quotation", customer, self.company, status="Sent", valid_till=add_days(nowdate(), 1), property_unit=home, lead=lead, owner=SALES_A)
		self.assertEqual([r["kind"] for r in self.rows()[0][lead]["reasons"]], ["offer"])
		frappe.db.set_value("Property Quotation", offer, "discount_status", "Pending Approval")
		self.assertEqual([r["kind"] for r in self.rows()[0][lead]["reasons"]], ["offer_waits"])
		frappe.db.set_value("Property Unit", home, "status", "Reserved")
		self.assertNotIn(lead, self.rows()[0])

	def test_dealt_with_but_never_marked_comes_back_when_quiet(self):
		lead = self.lead("Shown", days=40)
		self.visit(lead, "Completed", add_to_date(now_datetime(), days=-20))
		self.assertEqual([r["kind"] for r in self.rows()[0][lead]["reasons"]], ["quiet"])

	def test_only_what_the_list_shows_leaves_the_waiting_list(self):
		lead = self.lead("Listed")
		task = self.task(lead)
		frappe.set_user(SALES_A)
		self.assertIn(task, assistant.buyers(self.company).covered)
		frappe.set_user(MATE)
		self.assertNotIn(task, assistant.buyers(self.company).covered)

	def test_only_a_call_goes_unanswered(self):
		wrote, rang = self.lead("Wrote"), self.lead("Rang")
		frappe.set_user(SALES_A)
		assistant.contacted("Lead", wrote, "WhatsApp", 0)
		assistant.contacted("Lead", rang, "Call", 0, next_step="Second visit", next_on=cstr(add_days(nowdate(), 2)))
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Lead", wrote, "status"), "Replied")
		self.assertFalse(frappe.db.exists(follow_up.DOCTYPE, {"lead": rang}))
		got = self.rows()[1]
		self.assertEqual((got["done"], got["tried"]), (1, 1))

	def test_a_task_closed_elsewhere_does_not_stop_it(self):
		lead = self.lead("Stale")
		task = self.task(lead)
		frappe.db.set_value(follow_up.DOCTYPE, task, "status", "Done")
		frappe.set_user(SALES_A)
		self.assertTrue(assistant.contacted("Lead", lead, "Call", 1, None, json.dumps([task]))["ok"])

	def test_where_nothing_can_be_planned_it_says_so(self):
		lead = self.lead("Small")
		can = assistant._can
		assistant._can = lambda doctype: doctype != follow_up.DOCTYPE and can(doctype)
		try:
			self.assertFalse(self.rows()[1]["can_plan"])
			frappe.set_user(SALES_A)
			with self.assertRaises(frappe.ValidationError):
				assistant.contacted("Lead", lead, "Call", next_step="Visit", next_on=cstr(add_days(nowdate(), 2)))
		finally:
			assistant._can = can

	def link(self, lead_email, **more):
		doc = frappe.get_doc({
			"doctype": "Buyer Link", "name": f"T{frappe.generate_hash(length=10)}", "buyer_name": f"Page {self.tag}", "email": lead_email, "company": self.company,
			"opens": 2, "last_opened": now_datetime(), "expires_on": add_days(nowdate(), 9), "switched_off": 0, **more,
		})
		doc.db_insert()
		frappe.db.set_value("Buyer Link", doc.name, "owner", SALES_A, update_modified=False)
		return doc.name

	def test_a_page_opened_is_the_leads_also_by_email(self):
		open_one, closed = self.lead("Opener", "Replied"), self.lead("Shut", "Do Not Contact")
		for lead in (open_one, closed):
			self.link(frappe.db.get_value("Lead", lead, "email_id").upper())
		rows, _got = self.rows()
		self.assertEqual([r["kind"] for r in rows[open_one]["reasons"]], ["opened"])
		self.assertNotIn(closed, rows)
		self.assertFalse([b for b in rows.values() if b["about_type"] == "Buyer Link" and self.tag in b["name"]])
		# no answer today: the page is still a reason tomorrow
		frappe.set_user(SALES_A)
		assistant.contacted("Lead", open_one, "Call", 0)
		frappe.set_user("Administrator")
		frappe.db.set_value(assistant.CONTACT, {"about": open_one}, "contacted_on", add_to_date(now_datetime(), days=-1))
		self.assertIn(open_one, self.rows()[0])

	def test_a_heart_on_the_page_comes_before_an_opening(self):
		lead = self.lead("Lover", "Replied")
		home = frappe.get_all("Property Unit", limit=1, fields=["name", "unit_code"])[0]
		self.link(frappe.db.get_value("Lead", lead, "email_id"), favourites=f"{home.name}\nnot-there", favourites_on=now_datetime())
		reason = self.rows()[0][lead]["reasons"][0]
		self.assertEqual(reason["kind"], "loved")
		self.assertIn(home.unit_code, reason["why"])

	def test_a_loved_home_that_is_sold_is_not_talked_about(self):
		lead = self.lead("Late", "Replied")
		gone, free = frappe.get_all("Property Unit", limit=2, pluck="name", order_by="name")
		frappe.db.set_value("Property Unit", gone, {"status": "Sold", "status_is_demo": 0})
		frappe.db.set_value("Property Unit", free, {"status": "Available"})
		self.link(frappe.db.get_value("Lead", lead, "email_id"), favourites=f"{gone}\n{free}", favourites_on=now_datetime())
		reason = self.rows()[0][lead]["reasons"][0]
		self.assertEqual(reason["kind"], "loved")
		self.assertIn(frappe.db.get_value("Property Unit", free, "unit_code"), reason["why"])
		self.assertNotIn(frappe.db.get_value("Property Unit", gone, "unit_code"), reason["why"])

	def test_a_visit_on_a_sample_home_is_a_sample(self):
		lead = self.lead("Made", "Replied")
		self.visit(lead, is_sample_data=1)
		self.assertTrue(self.rows()[0][lead]["sample"])
		frappe.set_user(SALES_A)
		self.assertNotIn(lead, [b["about"] for b in assistant.buyers(real_only=True).rows])

	def test_what_was_written_goes_with_the_buyer(self):
		lead = self.lead("Gone")
		frappe.set_user(SALES_A)
		assistant.contacted("Lead", lead, "Call")
		frappe.set_user("Administrator")
		frappe.delete_doc("Lead", lead)
		self.assertFalse(frappe.db.exists(assistant.CONTACT, {"about": lead}))

	def test_the_summary_is_for_those_who_lead(self):
		self.lead("Yesterday", days=1)
		frappe.set_user(SALES_A)
		seen = morning.summary(self.company)
		self.assertEqual((seen["leader"], seen["happened"], seen["money"], seen["missed"]), (False, [], None, None))
		frappe.set_user(MANAGER)
		seen = morning.summary(self.company)
		lines = {line["key"]: line for line in seen["happened"]}
		self.assertGreaterEqual(lines["enquiries"]["n"], 1)
		# a sales manager may not read the payments taken in
		self.assertEqual("received" in lines, bool(frappe.has_permission("Payment Entry", "read")))
		self.assertTrue(seen["may_tell"])
		covered = assistant.buyers(self.company, everyone=1).covered
		self.assertFalse([i for i in seen["waiting"] if i["rule"] in morning.WITH_THE_BUYERS and i["name"] in covered])
		# "nothing is overdue" is said only to those who may read it
		self.assertEqual(seen["money"] is None, not frappe.has_permission("Sale Payment Plan", "read"))
		with self.assertRaises(frappe.PermissionError):
			morning.summary(self.other)

	def test_amounts_are_not_added_across_currencies(self):
		self.assertEqual(morning._sums([]), [])
		self.assertEqual(len(morning._sums([(self.company, 5), (self.company, 7)])), 1)
		self.assertIn("12", morning._sums([(self.company, 5), (self.company, 7)])[0])

	def bell(self, user):
		return frappe.get_all("Notification Log", filters={"for_user": user, "document_type": "User", "document_name": user}, fields=["subject", "read"], order_by="creation desc")

	def test_the_notice_comes_once_and_only_when_wanted(self):
		lead = self.lead("Morning")
		self.lead("Other", owner=MATE)
		frappe.set_user(MATE)
		morning.tell_me(0)
		frappe.set_user("Administrator")
		frappe.db.delete("Notification Log", {"document_type": "User"})
		morning.tell_everybody()
		morning.tell_everybody()
		self.assertEqual(frappe.session.user, "Administrator")
		told = self.bell(SALES_A)
		self.assertEqual(len(told), 1)
		self.assertIn(frappe.db.get_value("Lead", lead, "lead_name"), told[0].subject)
		self.assertEqual(self.bell(MATE), [])
		self.assertEqual(self.bell(NO_ROLE), [])
		# the bell opens My Workspace
		self.assertEqual(watch.ROUTES["User"], "workspace")

	def test_samples_stay_out_of_the_notice(self):
		lead = self.lead("Sample")
		frappe.get_doc({"doctype": "Demo Record", "reference_doctype": "Lead", "reference_name": lead}).insert(ignore_permissions=True)
		rows, _got = self.rows()
		self.assertTrue(rows[lead]["sample"])
		frappe.set_user(SALES_A)
		self.assertNotIn("Sample", morning._words(SALES_A) or "")
