# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""A project's public page and the links that lead to it (property/public_page.py, sales_pipeline/marketing.py):
what a stranger may see, what an enquiry becomes, and which advert a buyer is counted to."""

import json
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from primeos import plans
from primeos.prime_os import watch
from primeos.property import buyer_link, hidden, public_page, studio
from primeos.property.test_studio import NO_ROLE, SALES_A, SALES_B, _user
from primeos.sales_pipeline import marketing

PRICE = 98_765_432
MANAGER = "public-manager@primeos-tests.invalid"


class TestPublicPage(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		self.company = companies[0]
		_user(SALES_A, ["Sales Executive"], companies[0])
		_user(SALES_B, ["Sales Executive"], companies[1])
		_user(MANAGER, ["Sales Manager", "Sales Executive"], companies[0])
		_user(NO_ROLE, [])
		tag = self.tag = frappe.generate_hash(length=6)
		media = lambda title, kind, url, client=1: {"title": title, "view_type": kind, "attachment": url, "include_in_client_view": client}  # noqa: E731
		self.project = frappe.get_doc({
			"doctype": "Project", "project_name": f"Test Page {tag}", "company": self.company,
			"plan_documents": [
				media("Building", "Photo", "/private/files/building.jpg"), media("Not for clients", "Photo", "/private/files/secret.jpg", 0),
				media("A floor of the building", "Floor Cutaway", "/files/floor.jpg"),
			],
		}).insert()
		self.types = [frappe.get_doc({
			"doctype": "Unit Type", "type_name": f"Page {beds} {tag}", "project": self.project.name, "kind": "Apartment", "size_sqft": 500 * beds, "bedrooms": beds, "unit_count": 1,
			"plan_documents": [media("Living", "Photo", f"/private/files/living-{beds}.jpg"), media("Our notes", "Plan", "/files/notes.jpg", 0)],
		}).insert() for beds in (2, 1)]
		self.unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TP1-{tag}", "project": self.project.name, "company": self.company, "floor_no": "3",
			"unit_type": self.types[0].name, "list_price": PRICE,
		}).insert()
		self.phone = "077 6" + str(int(tag, 16) % 1_000_000).zfill(6)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def open_page(self, **more):
		frappe.set_user(MANAGER)
		page = public_page.save_settings(self.project.name, on=1, **more)
		frappe.set_user("Guest")
		return page["path"].rsplit("/", 1)[-1]

	def advert(self, **more):
		frappe.set_user(MANAGER)
		name = marketing.save(project=self.project.name, **({"title": "Facebook, sunset film", "kind": "Advert", "channel": "Facebook"} | more))["name"]
		frappe.set_user("Guest")
		return name, frappe.db.get_value("Marketing Link", name, "code")

	def ask(self, key, **more):
		frappe.set_user("Guest")
		return public_page.enquire(key, **({"name": "Nimal Perera", "phone": self.phone} | more))

	def lead(self, phone=None):
		return frappe.get_all("Lead", filters={"company": self.company, "mobile_no": ["like", f"%{(phone or self.phone).replace(' ', '')[-9:]}"]}, fields=["*"])

	def row(self, name):
		frappe.set_user(MANAGER)
		return next(r for r in marketing.board(self.project.name)["rows"] if r.name == name)

	def test_the_page_is_closed_until_somebody_opens_it(self):
		frappe.set_user(MANAGER)
		self.assertFalse(public_page.settings(self.project.name)["on"])
		key = self.open_page()
		self.assertEqual(key, f"test-page-{self.tag}")
		self.assertTrue(public_page.page(key)["open"])
		for wrong in ("", None, "nobody", ["x"], {"public_on": 1}, self.project.name):
			self.assertEqual(public_page.page(wrong), {"open": False})
		frappe.set_user(MANAGER)
		public_page.save_settings(self.project.name, on=0)
		frappe.set_user("Guest")
		self.assertEqual(public_page.page(key), {"open": False})
		self.assertEqual(public_page.home_type(key, self.types[0].name), {"open": False})
		self.assertEqual(self.ask(key), {"open": False})
		self.assertFalse(self.lead())

	def test_a_hidden_project_has_no_page(self):
		key = self.open_page()
		with patch.object(hidden, "names", return_value=[self.project.name]):
			self.assertEqual(public_page.page(key), {"open": False})
			frappe.set_user(MANAGER)
			self.assertRaises(frappe.ValidationError, public_page.save_settings, self.project.name, on=1)

	def test_it_says_no_price_no_status_and_no_home(self):
		key = self.open_page()
		said = json.dumps([public_page.page(key), public_page.home_type(key, self.types[0].name)], default=str)
		for secret in (str(PRICE), self.unit.unit_code, self.unit.name, "Available", "Not for clients", "Our notes", "Floor Cutaway", "/private/", "list_price"):
			self.assertNotIn(secret, said)
		self.assertIn("Building", said)

	def test_homes_are_put_together_by_bedrooms(self):
		homes = public_page.page(self.open_page())["homes"]
		self.assertEqual([(g["bedrooms"], g["size_from"], len(g["types"])) for g in homes], [(1, 500, 1), (2, 1000, 1)])
		frappe.db.set_value("Unit Type", self.types[1].name, "residence_class", "Penthouse")
		homes = public_page.page(frappe.db.get_value("Project Profile", {"project": self.project.name}, "public_key"))["homes"]
		self.assertEqual([g["penthouse"] for g in homes], [False, True])

	def test_another_projects_home_and_pictures_stay_closed(self):
		key = self.open_page()
		other = frappe.get_all("Unit Type", filters={"project": ["not in", [self.project.name, ""]]}, limit=1, pluck="name")
		self.assertEqual(public_page.home_type(key, other[0]), {"open": False})
		rows = {r.title: r.name for r in frappe.get_doc("Project", self.project.name).plan_documents}
		sent = []
		with patch("primeos.property.studio.send_media", side_effect=lambda *a: sent.append(a)):
			public_page.picture(key, rows["Building"])
			for row in (rows["Not for clients"], rows["A floor of the building"], "x", None):
				self.assertRaises(frappe.PermissionError, public_page.picture, key, row)
			self.assertRaises(frappe.PermissionError, public_page.picture, key, rows["Building"], other[0])
			self.assertRaises(frappe.PermissionError, public_page.picture, "nobody", rows["Building"])
		self.assertEqual([a[:2] for a in sent], [("Project", self.project.name)])

	def test_who_may_open_the_page(self):
		for user in (SALES_A, SALES_B, NO_ROLE, "Guest"):
			frappe.set_user(user)
			self.assertRaises(frappe.PermissionError, public_page.save_settings, self.project.name, on=1)
		self.assertRaises(frappe.PermissionError, marketing.board, self.project.name)

	def test_an_enquiry_becomes_a_lead_with_what_they_asked(self):
		key = self.open_page()
		got = self.ask(key, wants="2", kind=self.types[0].name, note="Sea side please", email=f"n{self.tag}@example.com")
		self.assertEqual(got, {"open": True, "full": False, "visit": None})
		lead = self.lead()[0]
		self.assertEqual((lead.prime_project, lead.prime_unit_interest, lead.lead_name), (self.project.name, self.types[0].name, "Nimal Perera"))
		for word in ("Asks to be called", "2 bedrooms", "Sea side please"):
			self.assertIn(word, lead.prime_enquiry)
		self.assertFalse(frappe.db.exists("Site Visit", {"lead": lead.name}))

	def test_a_day_makes_a_visit_that_waits_and_asking_again_moves_it(self):
		key = self.open_page()
		first, later = add_days(nowdate(), 2), add_days(nowdate(), 5)
		self.assertEqual(self.ask(key, day=first, time="10:00")["visit"]["status"], "Requested")
		self.ask(key, day=later, time="15:00")
		self.assertEqual(len(self.lead()), 1)
		visits = frappe.get_all("Site Visit", filters={"lead": self.lead()[0].name}, fields=["scheduled_on", "property_unit", "project", "status"])
		self.assertEqual([(str(v.scheduled_on), v.property_unit, v.project) for v in visits], [(f"{later} 15:00:00", None, self.project.name)])

	def test_what_is_refused(self):
		key = self.open_page()
		for wrong in (
			{"name": " "}, {"phone": "12"}, {"phone": None}, {"email": "nobody"}, {"day": nowdate(), "time": "10:00"}, {"day": add_days(nowdate(), 2)},
			{"day": add_days(nowdate(), 2), "time": "03:00"}, {"day": "soon", "time": "10:00"}, {"day": add_days(nowdate(), 400), "time": "10:00"},
		):
			self.assertRaises(frappe.ValidationError, self.ask, key, **wrong)
		self.assertFalse(self.lead())
		# a machine that fills in every box is answered, and nothing is kept
		self.assertTrue(self.ask(key, website="http://x")["open"])
		self.assertFalse(self.lead())

	def test_the_first_advert_keeps_the_buyer(self):
		key = self.open_page()
		first, first_code = self.advert()
		second, second_code = self.advert(title="Newspaper")
		self.ask(key, code=first_code)
		self.ask(key, code=second_code)
		self.assertEqual(self.lead()[0].prime_marketing_link, first)
		self.assertEqual((self.row(first).leads, self.row(second).leads), (1, 0))

	def test_somebody_we_knew_is_not_counted_to_an_advert(self):
		key = self.open_page()
		name, code = self.advert()
		known = buyer_link.new_lead("Known", buyer_link.read_number(self.phone, self.company), None, self.unit, None, False)
		self.ask(key, code=code, note="Again")
		self.assertFalse(frappe.db.get_value("Lead", known, "prime_marketing_link"))
		self.assertIn("Again", frappe.db.get_value("Lead", known, "prime_enquiry"))
		self.assertEqual(self.row(name).leads, 0)

	def test_no_code_or_a_wrong_one_counts_to_the_page_itself(self):
		key = self.open_page()
		elsewhere = frappe.get_doc({"doctype": "Project", "project_name": f"Else {self.tag}", "company": self.company})
		frappe.set_user("Administrator")
		elsewhere.insert()
		foreign = frappe.get_doc({"doctype": "Marketing Link", "title": "Elsewhere", "project": elsewhere.name}).insert()
		frappe.set_user("Guest")
		for code in (None, "nobody", foreign.code, ["x"]):
			public_page.opened(key, code)
		self.ask(key, code=foreign.code)
		plain = public_page.plain_link(self.project.name)
		self.assertEqual((self.row(plain).opens, self.row(plain).leads), (4, 1))
		self.assertEqual(frappe.db.get_value("Marketing Link", foreign.name, "opens"), 0)

	def test_a_colleague_opening_the_page_is_not_counted(self):
		key = self.open_page()
		name, code = self.advert()
		public_page.opened(key, code)
		frappe.set_user(SALES_A)
		public_page.opened(key, code)
		self.assertEqual(self.row(name).opens, 1)

	def test_from_click_to_sale(self):
		key = self.open_page()
		name, code = self.advert(spent=50_000)
		self.ask(key, code=code, day=add_days(nowdate(), 2), time="10:00")
		self.assertEqual((self.row(name).leads, self.row(name).viewings), (1, 0))
		frappe.set_user("Administrator")
		lead = self.lead()[0].name
		visit = frappe.get_doc("Site Visit", {"lead": lead})
		visit.status = "Scheduled"
		visit.save()
		customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": f"Nimal {self.tag}", "customer_type": "Individual", "lead_name": lead,
			"customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}),
		}).insert()
		held = frappe.get_doc({"doctype": "Reservation", "property_unit": self.unit.name, "customer": customer.name, "expiry_date": add_days(nowdate(), 7)}).insert()
		row = self.row(name)
		self.assertEqual((row.viewings, row.reserved, row.sold, row.value), (1, 1, 0, 0))
		frappe.set_user("Administrator")
		held.db_set("status", "Cancelled")
		self.assertEqual(self.row(name).reserved, 0)
		frappe.set_user("Administrator")
		sale = frappe.get_doc({"doctype": "Sales Agreement", "customer": customer.name, "property_unit": self.unit.name, "sale_price": PRICE, "docstatus": 1})
		sale.name = f"TEST-SA-{self.tag}"
		sale.db_insert()
		row = self.row(name)
		self.assertEqual((row.reserved, row.sold, row.value), (1, 1, PRICE))

	def test_a_link_keeps_its_project_its_code_and_its_counts(self):
		self.open_page()
		name, code = self.advert()
		public_page.opened(frappe.db.get_value("Project Profile", {"project": self.project.name}, "public_key"), code)
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Marketing Link", name)
		doc.update({"code": "mine", "opens": 900, "kind": "Page"})
		doc.save()
		self.assertEqual((doc.code, doc.opens, doc.kind), (code, 1, "Advert"))
		frappe.set_user(MANAGER)
		self.assertRaises(frappe.ValidationError, marketing.save, name=public_page.plain_link(self.project.name), title="Mine")
		self.assertRaises(frappe.ValidationError, marketing.save, name=name, spent=-1)
		self.assertRaises(frappe.ValidationError, marketing.save, name=name, kind="Agent")

	def test_a_link_put_away_leaves_the_list_and_still_counts(self):
		key = self.open_page()
		name, code = self.advert()
		frappe.set_user(MANAGER)
		marketing.save(name=name, archived=1)
		board = marketing.board(self.project.name)
		self.assertNotIn(name, [r.name for r in board["rows"]])
		self.assertEqual(board["put_away"], 1)
		self.ask(key, code=code)
		frappe.set_user(MANAGER)
		self.assertEqual(next(r.leads for r in marketing.board(self.project.name, 1)["rows"] if r.name == name), 1)

	def test_other_companies_links_stay_theirs(self):
		self.open_page()
		name, _code = self.advert()
		frappe.set_user(SALES_B)
		self.assertRaises(frappe.PermissionError, marketing.board, self.project.name)
		self.assertRaises(frappe.PermissionError, marketing.save, name=name, title="Mine")
		self.assertRaises(frappe.PermissionError, marketing.code, name)

	def test_who_hears_of_it(self):
		told = []
		with patch("frappe.desk.doctype.notification_log.notification_log.enqueue_create_notification", side_effect=lambda users, doc, **k: told.append((users, doc["subject"]))):
			key = self.open_page()
			_name, code = self.advert()
			self.ask(key, code=code)
			self.assertIn(MANAGER, told[-1][0])
			self.assertNotIn(SALES_B, told[-1][0])
			self.assertIn("Facebook, sunset film", told[-1][1])
			frappe.set_user(MANAGER)
			public_page.save_settings(self.project.name, enquiries_to=SALES_A)
			self.ask(key, phone="077 7" + self.phone[-6:])
			self.assertEqual(told[-1][0], [SALES_A])
			self.assertEqual(self.lead("077 7" + self.phone[-6:])[0].lead_owner, SALES_A)
			frappe.set_user(MANAGER)
			for wrong in (SALES_B, "Administrator", "nobody@x.invalid"):
				self.assertRaises(frappe.ValidationError, public_page.save_settings, self.project.name, enquiries_to=wrong)

	def test_search_engines_are_asked_in_only_when_somebody_says_so(self):
		key = self.open_page()
		self.assertEqual(public_page.preview(public_page.PAGE + key)["robots"], "noindex")
		self.open_page(search=1)
		self.assertEqual(public_page.preview(public_page.PAGE + key)["robots"], "index, follow")
		with patch.object(public_page, "_is_sample", return_value=True):
			self.assertEqual(public_page.preview(public_page.PAGE + key)["robots"], "noindex")
		self.assertIsNone(public_page.preview("/prime-os/home/x"))

	def test_the_visitors_words_cannot_run_and_say_who_wrote_them(self):
		key = self.open_page()
		known = buyer_link.new_lead("Known", buyer_link.read_number(self.phone, self.company), None, self.unit, None, False)
		self.ask(key, name="Kamala", note="<script>alert(1)</script> 3 < 4", email=f"k{self.tag}@example.com")
		said = frappe.db.get_value("Lead", known, "prime_enquiry")
		self.assertFalse(set("<>") & set(said))
		for word in ("Kamala", self.phone.replace(" ", "")[-9:], f"k{self.tag}@example.com", "3 ‹ 4"):
			self.assertIn(word, said)

	def test_an_email_alone_does_not_open_somebody_elses_record(self):
		key = self.open_page()
		email = f"known{self.tag}@example.com"
		known = buyer_link.new_lead("Known", "94771" + self.phone[-6:], email, self.unit, None, False)
		self.ask(key, email=email)
		self.assertFalse(frappe.db.get_value("Lead", known, "prime_enquiry"))
		lead = self.lead()[0]
		self.assertNotEqual(lead.name, known)
		self.assertIn(email, lead.prime_enquiry)

	def test_a_plan_that_is_a_pdf_says_so(self):
		frappe.set_user("Administrator")
		kind = frappe.get_doc("Unit Type", self.types[0].name)
		for url in ("/private/files/plan.PDF", "/files/plan.webp"):
			kind.append("plan_documents", {"title": url[-4:], "view_type": "Plan", "attachment": url, "include_in_client_view": 1})
		kind.save()
		media = public_page.home_type(self.open_page(), kind.name)["media"]
		self.assertEqual([bool(m.get("pdf")) for m in media if m["view_type"] == "Plan"], [True, False])

	def test_too_many_requests_are_refused_kindly(self):
		key = self.open_page()
		with patch.object(public_page, "FROM_ONE_PHONE", 2):
			self.ask(key)
			self.ask(key)
			self.assertRaises(frappe.RateLimitExceededError, self.ask, key)
			self.ask(key, phone="077 5" + self.phone[-6:])
		with patch.object(public_page, "FOR_ONE_PROJECT", 3):
			self.assertRaises(frappe.RateLimitExceededError, self.ask, key, phone="077 4" + self.phone[-6:])

	def test_when_too_many_visits_wait_the_buyer_is_called(self):
		key = self.open_page()
		day = {"day": add_days(nowdate(), 3), "time": "10:00"}
		with patch.object(public_page, "MAX_WAITING", 1):
			self.ask(key, **day)
			other = "077 5" + self.phone[-6:]
			got = self.ask(key, phone=other, **day)
			self.assertEqual((got["visit"], got["full"]), (None, True))
			self.assertIn("call them to agree a day", self.lead(other)[0].prime_enquiry)
			# a day that has passed no longer stands in the way
			frappe.db.set_value("Site Visit", {"lead": self.lead()[0].name}, "scheduled_on", f"{add_days(nowdate(), -1)} 10:00:00")
			self.assertTrue(self.ask(key, phone=other, **day)["visit"])

	def test_asking_for_a_call_leaves_the_visit_and_says_so(self):
		key = self.open_page()
		self.ask(key, day=add_days(nowdate(), 3), time="10:00")
		self.assertIsNone(self.ask(key)["visit"])
		lead = self.lead()[0]
		self.assertIn("still waits", lead.prime_enquiry.split("\n\n")[0])
		self.assertEqual(frappe.db.get_value("Site Visit", {"lead": lead.name}, "status"), "Requested")

	def test_the_totals_count_links_put_away(self):
		key = self.open_page()
		name, code = self.advert()
		self.ask(key, code=code)
		self.ask(key, phone="077 5" + self.phone[-6:])
		frappe.set_user(MANAGER)
		marketing.save(name=name, archived=1)
		board = marketing.board(self.project.name)
		self.assertEqual((sum(r.leads for r in board["rows"]), board["totals"]["leads"]), (1, 2))

	def test_a_home_held_in_the_studio_is_counted_to_the_advert(self):
		key = self.open_page()
		name, code = self.advert()
		self.ask(key, code=code)
		frappe.set_user(SALES_A)
		studio.sell_home(self.unit.name, buyer_name="Nimal P", mobile=self.phone, hold_days=7)
		self.assertEqual(self.row(name).reserved, 1)
		self.assertEqual(self.lead()[0].status, "Converted")

	def test_a_colleague_who_left_is_not_the_one_told(self):
		told = []
		with patch("frappe.desk.doctype.notification_log.notification_log.enqueue_create_notification", side_effect=lambda users, doc, **k: told.append(users)):
			key = self.open_page(enquiries_to=SALES_A)
			self.ask(key)
			self.assertEqual(told[-1], [SALES_A])
			frappe.db.set_value("User", SALES_A, "enabled", 0)
			self.ask(key)
			self.assertIn(MANAGER, told[-1])
			self.assertNotIn(SALES_A, told[-1])

	def test_a_visit_without_a_home_is_named_by_its_project(self):
		rule = next(r for r in watch.RULES if r["key"] == "visit_requests")
		label = rule["label"](frappe._dict(lead_label="Nimal", property_unit_label="", project_label="Prime Marina", scheduled_on=None))
		self.assertTrue(label[1].startswith("Prime Marina"))

	def test_a_smaller_plan_has_no_public_page(self):
		self.assertTrue(any("primeos.property.public_page.page".startswith(m) for m in plans.METHODS["studio"]))
		self.assertTrue(any("primeos.sales_pipeline.marketing.board".startswith(m) for m in plans.METHODS["studio"]))
