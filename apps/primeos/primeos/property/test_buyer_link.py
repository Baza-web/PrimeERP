# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""The private page sent to a buyer (property/buyer_link.py): what a stranger with a link may see,
and that a link opens one home, for as long as it was meant to."""

import json
from urllib.parse import unquote

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_to_date, now_datetime, nowdate

from primeos import plans
from primeos.property import buyer_link
from primeos.property.test_studio import NO_ROLE, SALES_A, SALES_B, _user

PRICE = 98_765_432


class TestBuyerLink(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		self.company = companies[0]
		_user(SALES_A, ["Sales Executive"], companies[0])
		_user(SALES_B, ["Sales Executive"], companies[1])
		_user(NO_ROLE, [])
		tag = self.tag = frappe.generate_hash(length=6)
		self.project = frappe.get_doc({
			"doctype": "Project", "project_name": f"Test Link {tag}", "company": self.company,
			"plan_documents": [
				self.media("Building", "Photo", "/private/files/building.jpg"),
				self.media("Not for clients", "Photo", "/private/files/secret.jpg", client=0),
			],
		}).insert()
		self.type = self.unit_type("A")
		self.other_type = self.unit_type("B")
		self.unit = self.home("1", self.type)
		self.other = self.home("2", self.other_type)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def media(self, title, kind, url, client=1):
		return {"title": title, "view_type": kind, "attachment": url, "include_in_client_view": client}

	def unit_type(self, letter):
		return frappe.get_doc({
			"doctype": "Unit Type", "type_name": f"Test Link {letter} {self.tag}", "project": self.project.name,
			"kind": "Apartment", "size_sqft": 900, "bedrooms": 2, "unit_count": 1,
			"plan_documents": [self.media(f"Living {letter}", "Photo", f"/private/files/living-{letter}.jpg")],
		}).insert()

	def home(self, code, kind):
		return frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TL{code}-{self.tag}", "project": self.project.name,
			"company": self.company, "floor_no": "3", "unit_type": kind.name, "list_price": PRICE,
		}).insert()

	def send(self, user=SALES_A, **more):
		frappe.set_user(user)
		made = buyer_link.create(self.unit.name, "Mr Perera", **more)
		frappe.set_user("Guest")
		return made, made["path"].rsplit("/", 1)[-1]

	def opens(self, name):
		return frappe.db.get_value("Buyer Link", name, "opens")

	def test_a_guest_sees_the_home_and_no_price_unless_it_was_chosen(self):
		_made, token = self.send()
		page = buyer_link.home(token)
		self.assertTrue(page["open"])
		self.assertEqual((page["buyer"], page["home"]["code"]), ("Mr Perera", self.unit.unit_code))
		self.assertIsNone(page["price"])
		self.assertNotIn(str(PRICE), json.dumps(page, default=str))
		_made, token = self.send(show_price=1)
		self.assertEqual(buyer_link.home(token)["price"]["amount"], PRICE)

	def test_nothing_of_another_home_is_on_the_page(self):
		_made, token = self.send(show_price=1)
		text = json.dumps(buyer_link.home(token), default=str)
		for other in (self.other.name, self.other.unit_code, self.other_type.type_name, "Living B", "Not for clients", "secret.jpg"):
			self.assertNotIn(other, text)

	def test_a_sold_home_no_longer_shows_its_price(self):
		_made, token = self.send(show_price=1)
		frappe.db.set_value("Property Unit", self.unit.name, "status", "Sold")
		self.assertIsNone(buyer_link.home(token)["price"])

	def test_a_wrong_token_opens_nothing(self):
		made, token = self.send()
		name, signature = token.split("-")
		wrong = [None, "", "-", name, f"{name}-", f"{name}-{'0' * 32}", f"{name[:-1]}x-{signature}", token[:-1], token + "0", "é-é", ["x"], {"a": 1}]
		for bad in wrong:
			self.assertEqual(buyer_link.home(bad), {"open": False}, bad)
			buyer_link.opened(bad)
			self.assertRaises(frappe.PermissionError, buyer_link.picture, bad, "x")
		self.assertEqual(self.opens(made["name"]), 0)

	def test_the_record_alone_does_not_give_the_link(self):
		made, token = self.send()
		stored = json.dumps(frappe.get_doc("Buyer Link", made["name"]).as_dict(), default=str)
		self.assertNotIn(token.split("-")[1], stored)

	def test_an_ended_or_switched_off_link_opens_nothing(self):
		made, token = self.send()
		frappe.db.set_value("Buyer Link", made["name"], "expires_on", nowdate())
		self.assertTrue(buyer_link.home(token)["open"])  # through its last day
		frappe.db.set_value("Buyer Link", made["name"], "expires_on", add_days(nowdate(), -1))
		self.assertEqual(buyer_link.home(token), {"open": False})
		made, token = self.send()
		frappe.set_user(SALES_A)
		self.assertIsNone(buyer_link.switch_off(made["name"])["path"])
		frappe.set_user("Guest")
		self.assertEqual(buyer_link.home(token), {"open": False})

	def test_only_the_pictures_of_the_page_are_served(self):
		_made, token = self.send()
		served = []
		real, buyer_link.studio.send_media = buyer_link.studio.send_media, lambda *a: served.append(a[:3])
		self.addCleanup(setattr, buyer_link.studio, "send_media", real)
		page = buyer_link.home(token)
		shown = page["project"]["media"] + page["home"]["media"]
		self.assertEqual([m["title"] for m in shown], ["Building", "Living A"])
		for m in shown:
			self.assertIn("primeos.property.buyer_link.picture?token=", m["url"])
			buyer_link.picture(token, m["row"])
		self.assertEqual(len(served), 2)
		hidden = next(r.name for r in self.project.plan_documents if r.title == "Not for clients")
		for row in (hidden, self.other_type.plan_documents[0].name, None, ""):
			self.assertRaises(frappe.PermissionError, buyer_link.picture, token, row)
		self.assertEqual(len(served), 2)

	def test_opens_are_counted_once_a_visit_and_not_for_colleagues(self):
		made, token = self.send()
		buyer_link.opened(token)
		buyer_link.opened(token)
		self.assertEqual(self.opens(made["name"]), 1)
		frappe.db.set_value("Buyer Link", made["name"], "last_opened", add_to_date(now_datetime(), hours=-2))
		frappe.set_user(SALES_A)
		buyer_link.opened(token)
		self.assertEqual(self.opens(made["name"]), 1)
		frappe.set_user("Guest")
		buyer_link.opened(token)
		self.assertEqual(self.opens(made["name"]), 2)
		frappe.set_user(SALES_A)
		self.assertEqual(buyer_link.links(property_unit=self.unit.name)[0]["opens"], 2)

	def test_the_count_cannot_be_written_by_hand(self):
		made, token = self.send()
		buyer_link.opened(token)
		frappe.set_user(SALES_A)
		doc = frappe.get_doc("Buyer Link", made["name"])
		doc.opens = 99
		doc.save()
		self.assertEqual(self.opens(made["name"]), 1)

	def test_who_may_send_and_see_links(self):
		made, _token = self.send()
		for user in (SALES_B, NO_ROLE, "Guest"):
			frappe.set_user(user)
			self.assertRaises(frappe.PermissionError, buyer_link.create, self.unit.name, "X")
			self.assertRaises(frappe.PermissionError, buyer_link.switch_off, made["name"])
			if user == SALES_B:
				self.assertEqual(buyer_link.links(project=self.project.name), [])
			else:
				self.assertRaises(frappe.PermissionError, buyer_link.links, project=self.project.name)

	def test_a_guest_cannot_call_the_salespersons_side(self):
		for method in (buyer_link.create, buyer_link.links, buyer_link.switch_off, buyer_link.my_contact):
			self.assertNotIn(method, frappe.guest_methods)
		for method in (buyer_link.home, buyer_link.opened, buyer_link.picture):
			self.assertIn(method, frappe.guest_methods)

	def test_a_sold_home_and_an_endless_link_are_refused(self):
		frappe.set_user(SALES_A)
		self.assertRaises(frappe.ValidationError, buyer_link.create, self.unit.name, "X", days=400)
		self.assertRaises(frappe.ValidationError, buyer_link.create, self.unit.name, "  ")
		frappe.db.set_value("Property Unit", self.unit.name, "status", "Sold")
		self.assertRaises(frappe.ValidationError, buyer_link.create, self.unit.name, "X")

	def test_numbers_are_written_the_way_whatsapp_takes_them(self):
		frappe.db.set_value("Company", self.company, "country", "Sri Lanka")
		for given in ("077 123 4567", "771234567", "+94 77 123 4567", "0094771234567", "94771234567", "+94 (0)77 123 4567", "+94 077 123 4567", "0094 077 123 4567"):
			self.assertEqual(buyer_link.whatsapp_number(given, self.company), "94771234567", given)
		self.assertEqual(buyer_link.whatsapp_number("+44 20 7946 0018", self.company), "442079460018")
		self.assertEqual(buyer_link.whatsapp_number("", self.company), "")
		for bad in ("123", "+1", "077"):
			self.assertRaises(frappe.ValidationError, buyer_link.whatsapp_number, bad, self.company)
		frappe.db.set_value("Company", self.company, "country", "India")
		# a number that itself begins with 91
		for given in ("9198765432", "09198765432", "+91 91987 65432", "919198765432"):
			self.assertEqual(buyer_link.whatsapp_number(given, self.company), "919198765432", given)

		# the first 0 belongs to the number there
		frappe.db.set_value("Company", self.company, "country", "Italy")
		for given in ("06 1234 5678", "+39 06 1234 5678", "0039 06 1234 5678"):
			self.assertEqual(buyer_link.whatsapp_number(given, self.company), "390612345678", given)

	def test_a_record_written_by_hand_follows_the_same_rules(self):
		frappe.db.set_value("Company", self.company, "country", "Sri Lanka")
		frappe.set_user(SALES_A)
		row = {
			"doctype": "Buyer Link", "property_unit": self.unit.name, "buyer_name": "X", "mobile": "077 123 4567",
			"expires_on": add_days(nowdate(), 5),
		}
		self.assertEqual(frappe.get_doc(row).insert().mobile, "+94771234567")
		frappe.db.set_value("Property Unit", self.unit.name, "status", "Sold")
		self.assertRaises(frappe.ValidationError, frappe.get_doc(row).insert)

	def test_only_the_chosen_payment_plan_is_shown(self):
		def template(name, project):
			return frappe.get_doc({
				"doctype": "Payment Plan Template", "template_name": f"{name} {self.tag}", "project": project,
				"installments": [{"installment_no": 1, "period_label": "All", "percent_of_price": 100}],
			}).insert().name

		elsewhere = frappe.get_doc({"doctype": "Project", "project_name": f"Test Link 2 {self.tag}", "company": self.company}).insert()
		mine, theirs = template("Mine", self.project.name), template("Theirs", elsewhere.name)
		_made, token = self.send(show_price=1)
		self.assertIsNone(buyer_link.home(token)["price"]["plan"])
		_made, token = self.send(show_price=1, payment_plan=mine)
		self.assertEqual(buyer_link.home(token)["price"]["plan"]["rows"][0]["amount"], PRICE)
		with self.assertRaises(frappe.ValidationError):
			self.send(show_price=1, payment_plan=theirs)

	def test_a_link_can_always_be_switched_off(self):
		plan = frappe.get_doc({
			"doctype": "Payment Plan Template", "template_name": f"Easy {self.tag}", "project": self.project.name,
			"installments": [{"installment_no": 1, "period_label": "All", "percent_of_price": 100}],
		}).insert()
		made, token = self.send(show_price=1, payment_plan=plan.name)
		frappe.set_user("Administrator")
		plan.delete()
		self.assertIsNone(buyer_link.home(token)["price"]["plan"])
		# a number kept from before the rules
		frappe.db.set_value("Buyer Link", made["name"], "mobile", "12")
		frappe.set_user(SALES_A)
		self.assertTrue(buyer_link.switch_off(made["name"])["switched_off"])
		frappe.set_user("Guest")
		self.assertEqual(buyer_link.home(token), {"open": False})

	def test_a_renamed_plan_stays_on_the_page(self):
		plan = frappe.get_doc({
			"doctype": "Payment Plan Template", "template_name": f"Old {self.tag}", "project": self.project.name,
			"installments": [{"installment_no": 1, "period_label": "All", "percent_of_price": 100}],
		}).insert()
		_made, token = self.send(show_price=1, payment_plan=plan.name)
		frappe.set_user("Administrator")
		frappe.rename_doc("Payment Plan Template", plan.name, f"New {self.tag}", force=True, show_alert=False)
		self.assertEqual(len(buyer_link.home(token)["price"]["plan"]["rows"]), 1)

	def test_a_pin_leads_only_to_a_picture_on_the_page(self):
		frappe.set_user("Administrator")
		self.type.append("plan_documents", self.media("Tour", "360 Tour", "/private/files/tour.jpg"))
		self.type.append("plan_documents", self.media("Cut", "Cutaway", "/private/files/cut.jpg"))
		self.type.save()
		rows = {m.title: m.name for m in self.type.plan_documents}
		pins = [{"x": 10, "y": 10, "label": t, "target": rows[t]} for t in ("Tour", "Living A")]
		frappe.db.set_value("Plan Document", rows["Cut"], "hotspots", json.dumps(pins))
		_made, token = self.send()
		cut = next(m for m in buyer_link.home(token)["home"]["media"] if m["view_type"] == "Cutaway")
		self.assertEqual([p["label"] for p in cut["hotspots"]], ["Living A"])

	def test_the_building_is_as_high_as_in_the_studio(self):
		_made, token = self.send()
		self.assertEqual(buyer_link.home(token)["project"]["storeys"], 3)
		frappe.set_user("Administrator")
		for kind in (self.type, self.other_type):
			kind.db_set("residence_class", "Duplex")
		self.assertEqual(buyer_link.home(token)["project"]["storeys"], 4)

	def test_the_sun_needs_a_direction_for_this_homes_view(self):
		frappe.set_user("Administrator")
		self.unit.db_set("view", "Sea view")
		self.project.db_set("prime_sunlight", json.dumps({"latitude": 6.9, "longitude": 79.8, "faces": {"City view": 90}}))
		_made, token = self.send()
		self.assertIsNone(buyer_link.home(token)["home"]["sun"])
		self.project.db_set("prime_sunlight", json.dumps({"latitude": 6.9, "longitude": 79.8, "faces": {"City view": 90, "Sea view": 270}}))
		sun = buyer_link.home(token)["home"]["sun"]
		self.assertEqual(sun["faces"], 270)
		self.assertNotIn("City view", json.dumps(sun))

	def test_a_home_with_a_link_can_be_deleted(self):
		made, _token = self.send()
		frappe.set_user("Administrator")
		frappe.delete_doc("Property Unit", self.unit.name)
		self.assertFalse(frappe.db.exists("Buyer Link", made["name"]))

	def test_the_chat_preview_does_not_name_the_buyer(self):
		_made, token = self.send(show_price=1)
		shown = buyer_link.preview(buyer_link.PAGE + token)
		self.assertIn(self.unit.unit_code, shown["share_title"])
		self.assertNotIn("Perera", json.dumps(shown))
		self.assertEqual(shown["share_image"], "")  # the building's picture is a private file here
		self.assertEqual(buyer_link.preview(buyer_link.PAGE + "x-y")["share_title"], "A home for you")
		self.assertEqual(buyer_link.preview("/prime-os/studio")["share_title"], "PRIME OS")

	def test_the_brochures_code_opens_only_a_live_link(self):
		made, token = self.send()
		drawn = buyer_link.code(token)
		self.assertTrue(drawn["open"])
		self.assertTrue(drawn["svg"].startswith("<svg"))
		self.assertIn("viewBox=", drawn["svg"])
		self.assertNotIn("<script", drawn["svg"])
		self.assertEqual(buyer_link.code(made["name"]), {"open": False})
		self.assertEqual(buyer_link.code(None), {"open": False})
		frappe.db.set_value("Buyer Link", made["name"], "switched_off", 1)
		self.assertEqual(buyer_link.code(token), {"open": False})

	def test_the_brochure_has_the_same_preview_as_the_page(self):
		_made, token = self.send()
		page = buyer_link.preview(buyer_link.PAGE + token)
		self.assertIn(self.unit.unit_code, page["share_title"])
		self.assertEqual(buyer_link.preview(f"{buyer_link.PAGE}{token}/brochure"), page)

	# ---- several homes on one page

	def test_the_homes_a_buyer_likes_are_on_one_page(self):
		made, token = self.send(more_homes=json.dumps([self.other.name, self.unit.name]), show_price=1, email="p@example.com")
		self.assertEqual(made["homes"], 2)
		page = buyer_link.home(token)
		self.assertEqual([h["code"] for h in page["homes"]], [self.unit.unit_code, self.other.unit_code])
		self.assertEqual(page["home"]["code"], self.unit.unit_code)
		self.assertEqual(buyer_link.home(token, 1)["home"]["code"], self.other.unit_code)
		for n in (9, -1, "x"):
			self.assertEqual(buyer_link.home(token, n)["home"]["code"], self.unit.unit_code)
		# the pictures of both, and of no third
		served = []
		real, buyer_link.studio.send_media = buyer_link.studio.send_media, lambda *a: served.append(a[2])
		self.addCleanup(setattr, buyer_link.studio, "send_media", real)
		row = self.other_type.plan_documents[0].name
		buyer_link.picture(token, row)
		self.assertEqual(served, [row])
		frappe.set_user(SALES_A)
		self.assertEqual([r["name"] for r in buyer_link.links(property_unit=self.other.name)], [made["name"]])

	def test_a_buyer_marks_the_homes_they_love(self):
		made, token = self.send(more_homes=[self.other.name])
		self.assertEqual(buyer_link.home(token)["favourites"], [])
		self.assertEqual(buyer_link.favourite(token, 1)["favourites"], [self.other.unit_code])
		out = buyer_link.favourite(token, 0)
		self.assertEqual((out["kept"], out["favourites"]), (True, [self.unit.unit_code, self.other.unit_code]))
		self.assertEqual(buyer_link.favourite(token, 0)["favourites"], out["favourites"])
		self.assertEqual(buyer_link.favourite(token, 1, 0)["favourites"], [self.unit.unit_code])
		self.assertEqual(buyer_link.home(token, 1)["favourites"], [self.unit.unit_code])
		frappe.set_user(SALES_A)
		self.assertEqual(buyer_link.links(property_unit=self.unit.name)[0]["favourites"], [self.unit.unit_code])
		# saved by hand it stays what the buyer said
		doc = frappe.get_doc("Buyer Link", made["name"])
		doc.favourites = self.other.name
		doc.save()
		self.assertEqual(frappe.db.get_value("Buyer Link", made["name"], "favourites"), self.unit.name)

	def test_only_the_buyer_marks_and_only_their_own_homes(self):
		made, token = self.send()
		for n in (1, -1, 99):
			self.assertEqual(buyer_link.favourite(token, n), {"open": False})
		self.assertEqual(buyer_link.favourite(token[:-1] + "x", 0), {"open": False})
		frappe.set_user(SALES_A)
		self.assertEqual(buyer_link.favourite(token, 0), {"open": True, "kept": False, "favourites": []})
		code = buyer_link.qr_token(self.unit.name)
		frappe.set_user("Guest")
		self.assertEqual(buyer_link.favourite(code, 0), {"open": False})
		self.assertIsNone(buyer_link.home(code)["favourites"])
		frappe.db.set_value("Property Unit", self.unit.name, "status", "Sold")
		self.assertRaises(frappe.ValidationError, buyer_link.favourite, token, 0)
		frappe.db.set_value("Buyer Link", made["name"], "switched_off", 1)
		self.assertEqual(buyer_link.favourite(token, 0), {"open": False})

	def test_a_price_not_chosen_is_not_on_the_row_of_homes(self):
		_made, token = self.send(more_homes=[self.other.name])
		self.assertNotIn(str(PRICE), json.dumps(buyer_link.home(token), default=str))

	def test_homes_of_another_project_or_company_are_refused(self):
		elsewhere = frappe.get_doc({"doctype": "Project", "project_name": f"Test Link 3 {self.tag}", "company": self.company}).insert()
		far = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TLF-{self.tag}", "project": elsewhere.name, "company": self.company, "floor_no": "1",
		}).insert()
		self.assertRaises(frappe.ValidationError, self.send, more_homes=[far.name])
		frappe.set_user("Administrator")
		frappe.db.set_value("Property Unit", self.other.name, "status", "Sold")
		self.assertRaises(frappe.ValidationError, self.send, more_homes=[self.other.name])
		self.assertRaises(frappe.ValidationError, self.send, more_homes="{}")

	# ---- the QR code of a home

	def qr(self, user=SALES_A, **which):
		frappe.set_user(user)
		rows = buyer_link.qr_codes(**(which or {"property_unit": self.unit.name}))["homes"]
		frappe.set_user("Guest")
		return rows, unquote(rows[0]["path"].rsplit("/", 1)[-1])

	def test_a_homes_qr_opens_its_page_without_a_name_or_a_price(self):
		rows, token = self.qr()
		self.assertTrue(rows[0]["svg"].startswith("<svg"))
		page = buyer_link.home(token)
		self.assertTrue(page["open"] and page["qr"])
		self.assertEqual((page["buyer"], page["home"]["code"], page["price"]), ("", self.unit.unit_code, None))
		self.assertNotIn(str(PRICE), json.dumps(page, default=str))
		buyer_link.opened(token)
		self.assertTrue(buyer_link.code(token)["open"])
		self.assertIn(self.unit.unit_code, buyer_link.preview(buyer_link.PAGE + token)["share_title"])

	def test_a_qr_cannot_be_made_up_or_turned_to_another_home(self):
		_rows, token = self.qr()
		signature = token.rsplit("-", 1)[1]
		for bad in (f"q.{self.other.name}-{signature}", f"{self.unit.name}-{signature}", f"q.{self.unit.name}-{'0' * 32}", f"q.{self.unit.name}"):
			self.assertEqual(buyer_link.home(bad), {"open": False}, bad)

	def test_a_qr_closes_when_the_home_is_sold_or_it_is_switched_off(self):
		_rows, token = self.qr()
		frappe.db.set_value("Property Unit", self.unit.name, "status", "Sold")
		self.assertEqual(buyer_link.home(token), {"open": False, "sold": True})
		self.assertEqual(buyer_link.ask_visit(token, add_days(nowdate(), 2), "10:00", "A", "0771234567"), {"open": False})
		frappe.db.set_value("Property Unit", self.unit.name, {"status": "Available", "qr_off": 1})
		self.assertEqual(buyer_link.home(token), {"open": False})

	def test_who_may_print_the_codes(self):
		rows, _token = self.qr(project=self.project.name)
		self.assertEqual([r["unit_code"] for r in rows], [self.unit.unit_code, self.other.unit_code])
		for user in (SALES_B, NO_ROLE, "Guest"):
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				self.qr(user)
		frappe.set_user(SALES_B)
		self.assertEqual(buyer_link.qr_codes(project=self.project.name)["homes"], [])
		for user in (SALES_A, SALES_B, "Guest"):
			frappe.set_user(user)
			self.assertRaises(frappe.PermissionError, buyer_link.switch_qr, self.unit.name, 0)
		frappe.set_user("Administrator")
		self.assertTrue(buyer_link.switch_qr(self.unit.name, 0)["qr_off"])
		self.assertFalse(buyer_link.switch_qr(self.unit.name, 1)["qr_off"])

	# ---- asking for a visit

	def visits(self):
		return frappe.get_all("Site Visit", filters={"project": self.project.name}, fields=["*"])

	def test_a_buyer_asks_for_a_visit(self):
		frappe.db.set_value("Company", self.company, "country", "Sri Lanka")
		made, token = self.send(mobile="077 555 0101")
		soon = add_days(nowdate(), 3)
		self.assertTrue(buyer_link.ask_visit(token, soon, "10:00", note="With my parents")["open"])
		(visit,) = self.visits()
		self.assertEqual((visit.status, visit.property_unit, visit.request_note), ("Requested", self.unit.name, "With my parents"))
		lead = frappe.get_doc("Lead", visit.lead)
		self.assertEqual((lead.lead_name, lead.company, lead.lead_owner), ("Mr Perera", self.company, SALES_A))
		self.assertEqual(str(buyer_link.home(token)["visit"]["scheduled_on"]), f"{soon} 10:00:00")
		# asked again, it moves
		buyer_link.ask_visit(token, soon, "15:00")
		(visit,) = self.visits()
		self.assertEqual(str(visit.scheduled_on), f"{soon} 15:00:00")
		frappe.set_user(SALES_A)
		self.assertEqual(buyer_link.links(property_unit=self.unit.name)[0]["visit"]["status"], "Requested")
		self.assertEqual(frappe.get_list("Site Visit", filters={"name": visit.name}, pluck="name"), [visit.name])

	def test_a_passer_by_gives_a_name_and_number_and_a_known_one_is_found(self):
		frappe.db.set_value("Company", self.company, "country", "Sri Lanka")
		_rows, token = self.qr()
		soon = add_days(nowdate(), 3)
		for name, phone in (("", "0775550102"), ("Ms Silva", ""), ("Ms Silva", "12")):
			self.assertRaises(frappe.ValidationError, buyer_link.ask_visit, token, soon, "10:00", name, phone)
		self.assertEqual(self.visits(), [])
		frappe.set_user("Administrator")
		known = frappe.get_doc({"doctype": "Lead", "first_name": "Dilani Silva", "company": self.company, "mobile_no": "077 555 0102"}).insert()
		frappe.set_user("Guest")
		answer = buyer_link.ask_visit(token, soon, "10:00", "Ms Silva", "+94 77 555 0102")
		self.assertEqual(self.visits()[0].lead, known.name)
		# nothing of the lead goes back to a guest
		self.assertNotIn("Dilani", json.dumps(answer, default=str))
		self.assertNotIn(known.name, json.dumps(answer, default=str))

	def test_a_number_typed_at_a_printed_code_cannot_move_a_buyers_own_request(self):
		frappe.db.set_value("Company", self.company, "country", "Sri Lanka")
		_made, private = self.send(mobile="077 555 0104")
		soon = add_days(nowdate(), 3)
		buyer_link.ask_visit(private, soon, "10:00", note="Our own time")
		(own,) = self.visits()
		_rows, code = self.qr()
		buyer_link.ask_visit(code, add_days(nowdate(), 9), "16:00", "Somebody", "0775550104", "Mine now")
		own = frappe.get_doc("Site Visit", own.name)
		self.assertEqual((str(own.scheduled_on), own.request_note, bool(own.buyer_link)), (f"{soon} 10:00:00", "Our own time", True))
		self.assertEqual(len(self.visits()), 2)
		self.assertEqual(str(buyer_link.home(private)["visit"]["scheduled_on"]), f"{soon} 10:00:00")
		# the same passer-by asking again moves their own request, and makes no third
		buyer_link.ask_visit(code, add_days(nowdate(), 10), "09:00", "Somebody", "0775550104")
		self.assertEqual(len(self.visits()), 2)

	def test_only_so_many_requests_wait_at_one_printed_code(self):
		frappe.db.set_value("Company", self.company, "country", "Sri Lanka")
		_rows, code = self.qr()
		real, buyer_link.MAX_WAITING = buyer_link.MAX_WAITING, 2
		self.addCleanup(setattr, buyer_link, "MAX_WAITING", real)
		soon = add_days(nowdate(), 3)
		for n in (1, 2):
			buyer_link.ask_visit(code, soon, "10:00", f"Guest {n}", f"077555020{n}")
		self.assertRaises(frappe.ValidationError, buyer_link.ask_visit, code, soon, "10:00", "Guest 3", "0775550203")
		# one who has asked already may still move their time
		buyer_link.ask_visit(code, soon, "11:00", "Guest 2", "0775550202")
		self.assertEqual(len(self.visits()), 2)

	def test_a_confirmed_visit_that_is_moved_waits_to_be_confirmed_again(self):
		frappe.db.set_value("Company", self.company, "country", "Sri Lanka")
		# no number on the link: the buyer types one, and another the next time
		_made, token = self.send()
		soon = add_days(nowdate(), 3)
		buyer_link.ask_visit(token, soon, "10:00", phone="0775550301")
		(visit,) = self.visits()
		frappe.db.set_value("Site Visit", visit.name, "status", "Scheduled")
		buyer_link.ask_visit(token, soon, "14:00", phone="0775550302")
		(again,) = self.visits()
		self.assertEqual((again.name, again.status, str(again.scheduled_on), again.lead), (visit.name, "Requested", f"{soon} 14:00:00", visit.lead))

	def test_a_buyer_known_by_email_is_found_and_an_address_is_never_refused(self):
		frappe.db.set_value("Company", self.company, "country", "Sri Lanka")
		frappe.set_user("Administrator")
		known = frappe.get_doc({"doctype": "Lead", "first_name": "Known By Mail", "company": self.company, "email_id": f"k{self.tag}@example.com"}).insert()
		other_company = next(c for c in frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name") if c != self.company)
		frappe.get_doc({"doctype": "Lead", "first_name": "Elsewhere", "company": other_company, "email_id": f"e{self.tag}@example.com"}).insert()
		soon = add_days(nowdate(), 3)
		_made, token = self.send(mobile="077 555 0401", email=f"k{self.tag}@example.com")
		buyer_link.ask_visit(token, soon, "10:00")
		self.assertEqual(self.visits()[0].lead, known.name)
		# the address is on a lead of another company: a lead is made here, without it
		_made, token = self.send(mobile="077 555 0402", email=f"e{self.tag}@example.com")
		answer = buyer_link.ask_visit(token, soon, "10:00")
		self.assertTrue(answer["open"])
		made = frappe.get_doc("Lead", {"mobile_no": "+94775550402"})
		self.assertEqual((made.company, made.email_id or None), (self.company, None))

	def test_a_visit_asked_for_on_a_sample_home_is_sample_data(self):
		frappe.db.set_value("Company", self.company, "country", "Sri Lanka")
		_made, token = self.send(mobile="077 555 0501")
		buyer_link.ask_visit(token, add_days(nowdate(), 3), "10:00")
		self.assertEqual(self.visits()[0].is_sample_data, 0)
		frappe.set_user("Administrator")
		frappe.db.set_value("Property Unit", self.other.name, "is_sample_data", 1)
		frappe.get_doc({"doctype": "Demo Record", "reference_doctype": "Property Unit", "reference_name": self.other.name, "sequence": 1}).insert(ignore_permissions=True)
		frappe.set_user(SALES_A)
		token = buyer_link.create(self.other.name, "Mr Perera", mobile="077 555 0502")["path"].rsplit("/", 1)[-1]
		frappe.set_user("Guest")
		buyer_link.ask_visit(token, add_days(nowdate(), 3), "10:00")
		visit = next(v for v in self.visits() if v.property_unit == self.other.name)
		self.assertEqual(visit.is_sample_data, 1)
		self.assertFalse(frappe.db.get_value("Lead", visit.lead, "prime_unit_interest"))
		from primeos.demo import names
		self.assertIn(visit.name, names("Site Visit"))
		self.assertIn(visit.lead, names("Lead"))
		order = dict(frappe.get_all("Demo Record", filters={"reference_name": ["in", [visit.name, visit.lead]]}, fields=["reference_name", "sequence"], as_list=True))
		self.assertGreater(order[visit.name], order[visit.lead])  # the visit goes first
		from primeos.property import sample_marina
		self.assertEqual(sample_marina._with_records([self.other.name, self.unit.name]), {self.unit.name})

	def test_a_renamed_home_keeps_its_printed_code(self):
		_rows, token = self.qr()
		frappe.set_user("Administrator")
		new = frappe.rename_doc("Property Unit", self.unit.name, f"TLR/{self.tag}", force=True)
		frappe.set_user("Guest")
		self.assertTrue(buyer_link.home(token)["open"])
		rows, again = self.qr(property_unit=new)
		self.assertEqual(again, token)
		self.assertNotIn("/", token)

	def test_very_many_codes_are_printed_some_levels_at_a_time(self):
		frappe.set_user("Administrator")
		frappe.db.set_value("Property Unit", self.other.name, "floor_no", "2")
		real, buyer_link.MAX_CODES = buyer_link.MAX_CODES, 1
		self.addCleanup(setattr, buyer_link, "MAX_CODES", real)
		frappe.set_user(SALES_A)
		answer = buyer_link.qr_codes(project=self.project.name)
		self.assertEqual((answer["homes"], answer["too_many"]), ([], True))
		self.assertEqual(answer["parts"], [{"from": 2, "to": 2, "homes": 1}, {"from": 3, "to": 3, "homes": 1}])
		part = buyer_link.qr_codes(project=self.project.name, floor_from=2, floor_to=2)
		self.assertEqual([h["unit_code"] for h in part["homes"]], [self.other.unit_code])

	def test_the_days_offered_are_the_business_calendars(self):
		_made, token = self.send()
		self.assertEqual(buyer_link.home(token)["visit_days"], {"first": add_days(nowdate(), 1), "last": add_days(nowdate(), 60)})

	def test_a_visit_is_on_a_day_ahead_at_a_time_offered(self):
		_made, token = self.send(mobile="+94775550103")
		for day, time in ((nowdate(), "10:00"), (add_days(nowdate(), 61), "10:00"), (add_days(nowdate(), 2), "03:00"), ("soon", "10:00"), (None, "10:00"), (add_days(nowdate(), 2), None)):
			with self.subTest(day=day, time=time):
				self.assertRaises(frappe.ValidationError, buyer_link.ask_visit, token, day, time)
		self.assertEqual(buyer_link.ask_visit("x", add_days(nowdate(), 2), "10:00"), {"open": False})
		self.assertEqual(self.visits(), [])

	def test_a_plan_without_the_studio_closes_it(self):
		_made, token = self.send()
		before = frappe.local.conf.get(plans.KEY)
		self.addCleanup(lambda: frappe.local.conf.update({plans.KEY: before}))
		frappe.local.conf[plans.KEY] = "Tower"
		self.assertFalse(plans.has("studio"))
		self.assertFalse(plans.open_doctype("Buyer Link"))
		self.assertTrue(any("primeos.property.buyer_link.home".startswith(m) for m in plans._closed()["methods"]))
		self.assertNotIn(self.unit.unit_code, buyer_link.preview(buyer_link.PAGE + token)["share_title"])
