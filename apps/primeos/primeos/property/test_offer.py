# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""A home offered to one buyer on a page of their own (DECISIONS D67)."""

import frappe
from frappe.utils import add_days, flt, getdate, nowdate

from primeos.prime_os import watch
from primeos.property import buyer_link, family, offer
from primeos.property.test_family import LEADER, MANAGER, FamilyCase
from primeos.property.test_studio import NO_ROLE, SALES_A, SALES_B, _user
from primeos.sales_pipeline import assistant, hold, pipeline


class TestOffer(FamilyCase):
	def setUp(self):
		super().setUp()
		_user(MANAGER, ["Sales Manager"], self.company)
		_user(LEADER, ["Team Leader"], self.company)
		self.group = frappe.get_all("Customer Group", filters={"is_group": 0}, pluck="name", limit=1)[0]
		self.template = frappe.get_doc({
			"doctype": "Payment Plan Template", "template_name": f"Offer {frappe.generate_hash(length=6)}", "project": self.unit.project,
			"installments": [
				{"installment_no": n, "period_label": label, "percent_of_price": share, "due_date_basis": "Calendar Month from Agreement Date"}
				for n, label, share in ((1, "On signing", 30), (2, "Month 1", 70))
			],
		}).insert()

	def made(self, **more):
		"""An offer and its token, leaving us as the guest."""
		got = self.as_(SALES_A, offer.make, **{"property_unit": self.unit.name, "buyer_name": "Mr Perera", "mobile": "0771234567", "payment_plan": self.template.name, **more})
		frappe.set_user("Guest")
		return got, got["path"].rsplit("/", 1)[-1]

	def state(self, token):
		return offer.read(token)["offer"]["state"]

	def request(self, name):
		return frappe.db.get_value("Hold Request", {"offer": name, "status": "Waiting"})

	def quote(self, discount=0, customer=None):
		customer = customer or frappe.get_doc({
			"doctype": "Customer", "customer_name": "Mrs Silva", "customer_type": "Individual", "customer_group": self.group, "mobile_no": "0712223334",
		}).insert(ignore_permissions=True).name
		return frappe.get_doc({
			"doctype": "Property Quotation", "customer": customer, "property_unit": self.unit.name, "company": self.company,
			"quoted_price": self.unit.list_price, "discount_amount": discount, "valid_till": add_days(nowdate(), 20), "status": "Sent",
		}).insert(ignore_permissions=True)

	def test_the_buyer_sees_the_home_the_price_and_the_payments_by_date(self):
		got, token = self.made(words="The view you loved.", days=10)
		page = offer.read(token)
		self.assertTrue(page["open"])
		told = page["offer"]
		self.assertEqual((told["state"], told["buyer"], told["price"], told["words"]), ("Open", "Mr Perera", flt(self.unit.list_price), "The view you loved."))
		self.assertEqual((getdate(told["valid_until"]), told["days_left"]), (getdate(add_days(nowdate(), 10)), 10))
		self.assertEqual(sum(r["amount"] for r in told["payments"]), flt(self.unit.list_price))
		self.assertEqual(getdate(told["payments"][0]["due"]), getdate(nowdate()))
		self.assertEqual(page["page"]["home"]["code"], self.unit.unit_code)
		# the walk through the home is the private page that goes with it, and it says no price
		walk = buyer_link.home(page["walk"].rsplit("/", 1)[-1])
		self.assertTrue(walk["open"])
		self.assertIsNone(walk["price"])
		self.assertTrue(frappe.db.get_value("Home Offer", got["name"], "lead"))

	def test_what_was_offered_does_not_change_with_the_price_list(self):
		got, token = self.made()
		was = flt(self.unit.list_price)
		frappe.db.set_value("Property Unit", self.unit.name, "list_price", was * 2)
		frappe.db.set_value("Payment Plan Installment Row", {"parent": self.template.name}, "percent_of_price", 1)
		told = offer.read(token)["offer"]
		self.assertEqual((told["price"], sum(r["amount"] for r in told["payments"])), (was, was))
		row = next(r for r in self.as_(SALES_A, offer.board, self.company)["rows"] if r["name"] == got["name"])
		self.assertEqual(row["list_price_now"], was * 2)

	def test_a_demo_price_is_never_offered_but_a_colleague_sees_the_example(self):
		for field in ("price_is_demo", "is_sample_data"):
			frappe.db.set_value("Property Unit", self.unit.name, {"price_is_demo": 0, "is_sample_data": 0, field: 1})
			self.assertTrue(self.as_(SALES_A, offer.terms, self.unit.name)["why"])
			self.assertRaises(frappe.ValidationError, self.made)
		self.assertFalse(frappe.db.exists("Home Offer", {"property_unit": self.unit.name}))
		self.assertFalse(frappe.db.exists("Buyer Link", {"property_unit": self.unit.name}))
		page = self.as_(SALES_A, offer.example, self.unit.name, payment_plan=self.template.name, buyer_name="Mr Perera")
		self.assertTrue(page["example"] and page["demo"])
		self.assertEqual(len(page["offer"]["payments"]), 2)
		self.assertFalse(frappe.db.exists("Home Offer", {"property_unit": self.unit.name}))
		self.assertRaises(frappe.PermissionError, self.as_, "Guest", offer.example, self.unit.name)

	def test_an_offer_needs_a_price_a_free_home_a_number_and_a_sensible_day(self):
		for bad in ({"mobile": ""}, {"mobile": "12"}, {"buyer_name": " "}, {"days": 0}, {"days": 61}, {"payment_plan": "No such plan"}):
			self.assertRaises(frappe.ValidationError, self.made, **bad)
		frappe.db.set_value("Property Unit", self.unit.name, "list_price", 0)
		self.assertRaises(frappe.ValidationError, self.made)
		frappe.db.set_value("Property Unit", self.unit.name, {"list_price": 5_000_000, "status": "Reserved"})
		self.assertRaises(frappe.ValidationError, self.made)

	def test_a_discount_is_offered_only_once_it_is_approved(self):
		quoted = self.quote(discount=100_000)
		self.assertIn("discount", self.as_(SALES_A, offer.terms, quotation=quoted.name)["why"])
		self.assertRaises(frappe.ValidationError, self.made, property_unit=None, quotation=quoted.name)
		frappe.db.set_value("Property Quotation", quoted.name, "discount_status", "Approved")
		self.assertRaises(frappe.ValidationError, self.made, property_unit=None, quotation=quoted.name, days=30)
		got, token = self.made(property_unit=None, quotation=quoted.name, buyer_name="Mrs Silva", mobile="0712223334")
		told = offer.read(token)["offer"]
		self.assertEqual((told["price"], told["list_price"]), (flt(self.unit.list_price) - 100_000, flt(self.unit.list_price)))
		# it stays with the customer it was quoted to, and nobody is asked who they are
		offer.accept(token)
		row = next(r for r in self.as_(SALES_A, hold.requests, self.company)["rows"] if r["offer"] == got["name"])
		self.assertEqual((row["needs_group"], row["on_record"]), (False, None))
		done = self.as_(SALES_A, hold.approve, row["name"], self.unit.name, add_days(nowdate(), 5))
		self.assertEqual(frappe.db.get_value("Reservation", done["reservation"], "customer"), quoted.customer)
		self.assertEqual(self.as_("Guest", self.state, token), "Held")

	def test_saying_yes_sells_and_holds_nothing_by_itself(self):
		got, token = self.made()
		said = offer.accept(token)
		self.assertTrue(said["kept"])
		self.assertEqual(said["offer"]["state"], "Accepted")
		self.assertEqual(self.status(self.unit), ("Available", None))
		self.assertEqual(frappe.db.count("Hold Request", {"offer": got["name"]}), 1)
		self.assertIn("offer", frappe.db.get_value("Hold Request", self.request(got["name"]), "note"))
		# two taps are one yes
		offer.accept(token)
		self.assertEqual(frappe.db.count("Hold Request", {"offer": got["name"]}), 1)

	def test_they_may_think_again_until_somebody_answers(self):
		got, token = self.made()
		offer.accept(token)
		self.assertTrue(offer.take_back(token)["kept"])
		self.assertEqual(self.state(token), "Open")
		self.assertIsNone(self.request(got["name"]))
		offer.accept(token)
		self.as_(SALES_A, hold.approve, self.request(got["name"]), self.unit.name, add_days(nowdate(), 3), customer_group=self.group, reply="Welcome home.")
		frappe.set_user("Guest")
		self.assertFalse(offer.take_back(token)["kept"])
		told = offer.read(token)["offer"]
		self.assertEqual((told["state"], told["reply"], getdate(told["until"])), ("Held", "Welcome home.", getdate(add_days(nowdate(), 3))))
		self.assertEqual(self.status(self.unit)[0], "Reserved")

	def test_taking_back_on_the_homes_own_page_opens_the_offer_again(self):
		_got, token = self.made()
		offer.accept(token)
		hold.take_back(offer.read(token)["walk"].rsplit("/", 1)[-1])
		self.assertEqual(self.state(token), "Open")

	def test_a_no_is_told_with_its_words_and_they_may_say_yes_again(self):
		got, token = self.made()
		offer.accept(token)
		self.as_(SALES_A, hold.decline, self.request(got["name"]), self.unit.name, "We will call you.")
		frappe.set_user("Guest")
		told = offer.read(token)["offer"]
		self.assertEqual((told["state"], told["reply"]), ("Declined", "We will call you."))
		self.assertEqual(offer.accept(token)["offer"]["state"], "Accepted")

	def test_of_two_buyers_only_one_has_the_home(self):
		first, one = self.made()
		second, two = self.made(buyer_name="Ms Dias", mobile="0765556667")
		self.assertEqual(self.as_(SALES_A, offer.terms, self.unit.name)["others"], 2)
		frappe.set_user("Guest")
		offer.accept(one), offer.accept(two)
		self.as_(SALES_A, hold.approve, self.request(first["name"]), self.unit.name, add_days(nowdate(), 3), customer_group=self.group)
		frappe.set_user("Guest")
		told = offer.read(two)["offer"]
		self.assertEqual((self.state(one), told["state"]), ("Held", "Taken"))
		self.assertNotIn("price", told)
		self.assertFalse(offer.accept(two)["kept"])

	def test_an_offer_ends_on_its_day_and_when_it_is_taken_back_by_us(self):
		got, token = self.made()
		frappe.db.set_value("Home Offer", got["name"], "valid_until", add_days(nowdate(), -1))
		told = offer.read(token)["offer"]
		self.assertEqual(told["state"], "Ended")
		self.assertNotIn("price", told)
		self.assertFalse(offer.accept(token)["kept"])
		self.assertFalse(frappe.db.exists("Hold Request", {"offer": got["name"]}))
		got, token = self.made()
		self.as_(SALES_A, offer.withdraw, got["name"])
		frappe.set_user("Guest")
		self.assertEqual(self.state(token), "Withdrawn")
		self.assertFalse(offer.accept(token)["kept"])

	def test_an_offer_somebody_said_yes_to_is_answered_not_withdrawn(self):
		got, token = self.made()
		offer.accept(token)
		self.assertRaises(frappe.ValidationError, self.as_, SALES_A, offer.withdraw, got["name"])

	def test_a_yes_in_time_still_waits_after_the_day(self):
		got, token = self.made()
		offer.accept(token)
		frappe.db.set_value("Home Offer", got["name"], "valid_until", add_days(nowdate(), -1))
		self.assertEqual(self.state(token), "Accepted")
		self.as_(SALES_A, hold.decline, self.request(got["name"]), self.unit.name)
		frappe.set_user("Guest")
		answer = offer.accept(token)
		self.assertEqual((answer["kept"], answer["offer"]["state"]), (False, "Ended"))

	def test_a_question_and_its_answer(self):
		got, token = self.made()
		offer.ask(token, " May I pay in two parts? ")
		self.assertEqual(frappe.db.get_value("Home Offer", got["name"], "waiting"), 1)
		self.assertTrue(self.as_(SALES_A, offer.board, self.company)["waiting"])
		self.as_(SALES_A, offer.answer, got["name"], "Gladly.")
		frappe.set_user("Guest")
		self.assertEqual([(t["us"], t["words"]) for t in offer.read(token)["offer"]["talk"]], [(False, "May I pay in two parts?"), (True, "Gladly.")])
		self.assertEqual(frappe.db.get_value("Home Offer", got["name"], "waiting"), 0)
		self.assertRaises(frappe.ValidationError, offer.ask, token, "  ")
		self.assertRaises(frappe.ValidationError, self.as_, SALES_A, offer.answer, got["name"], "")

	def test_a_colleague_looking_is_not_the_buyer(self):
		got, token = self.made()
		for call in (offer.accept, lambda t: offer.ask(t, "Hm?")):
			self.assertFalse(self.as_(SALES_A, call, token)["kept"])
		self.as_(SALES_A, offer.opened, token)
		self.assertEqual(frappe.db.get_value("Home Offer", got["name"], ["status", "talk", "opens"]), ("Open", None, 0))
		frappe.set_user("Guest")
		offer.opened(token), offer.opened(token)
		self.assertEqual(frappe.db.get_value("Home Offer", got["name"], "opens"), 1)

	def test_no_other_token_opens_it_and_its_own_opens_nothing_else(self):
		got, token = self.made()
		link = frappe.db.get_value("Home Offer", got["name"], "buyer_link")
		for wrong in (None, "", "o.", token[:-1] + ("0" if token[-1] != "0" else "1"), got["name"], buyer_link.token_of(link), buyer_link.token_of(got["name"]), f"o.{link}-{buyer_link._signature(link)}"):
			self.assertFalse(offer.read(wrong)["open"], wrong)
			self.assertFalse(offer.accept(wrong)["open"], wrong)
		self.assertFalse(buyer_link.home(token)["open"])
		self.assertFalse(family.share(token)["open"])
		# the link switched off closes the offer
		self.as_(SALES_A, buyer_link.switch_off, link)
		frappe.set_user("Guest")
		self.assertFalse(offer.read(token)["open"])

	def test_who_may_offer_and_see_offers(self):
		got, _token = self.made()
		for user in (LEADER, SALES_B, NO_ROLE, "Guest"):
			self.assertRaises(frappe.PermissionError, self.as_, user, offer.make, self.unit.name, buyer_name="X", mobile="0771234567")
		for user in (SALES_B, NO_ROLE, "Guest"):
			for call in (offer.withdraw, lambda n: offer.answer(n, "Hi")):
				self.assertRaises(frappe.PermissionError, self.as_, user, call, got["name"])
		self.assertRaises(frappe.PermissionError, self.as_, SALES_B, offer.board, self.company)
		self.assertNotIn(got["name"], [r["name"] for r in self.as_(SALES_B, offer.board)["rows"]])
		# nobody writes a price into the record by hand
		self.assertRaises(frappe.PermissionError, self.as_, MANAGER, frappe.get_doc("Home Offer", got["name"]).save)
		self.assertRaises(frappe.PermissionError, self.as_, MANAGER, frappe.get_doc({"doctype": "Home Offer", "property_unit": self.unit.name, "price": 1}).insert)

	def test_a_chat_shows_neither_the_name_nor_the_price(self):
		got, _token = self.made()
		shown = frappe.as_json(offer.preview(got["path"]))
		self.assertNotIn("Perera", shown)
		self.assertNotIn(str(int(self.unit.list_price)), shown)
		self.assertIsNone(offer.preview("/prime-os/home/x"))

	def test_the_salesperson_and_the_panel_hear_of_it(self):
		got, token = self.made(days=2)
		lead = frappe.db.get_value("Home Offer", got["name"], "lead")
		kinds = lambda: [r["kind"] for b in self.as_(SALES_A, assistant.today, self.company)["rows"] if b["about"] == lead for r in b["reasons"]]  # noqa: E731
		self.assertIn("offer_ending", kinds())
		frappe.set_user("Guest")
		offer.ask(token, "Is parking included?")
		self.assertIn("offer_asked", kinds())
		sales = next(d for d in self.as_(MANAGER, watch.panel, self.company)["departments"] if d["key"] == "sales")
		self.assertTrue(next(r for r in sales["rules"] if r["key"] == "offer_questions")["waiting"])
		self.as_(SALES_A, offer.answer, got["name"], "Yes.")
		self.assertNotIn("offer_asked", kinds())

	def test_it_goes_with_the_home_and_with_the_buyer(self):
		got, token = self.made()
		offer.accept(token)
		frappe.set_user("Administrator")
		frappe.delete_doc("Lead", frappe.db.get_value("Home Offer", got["name"], "lead"))
		self.assertFalse(frappe.db.exists("Home Offer", got["name"]))
		got, token = self.made()
		offer.accept(token)
		frappe.set_user("Administrator")
		frappe.delete_doc("Property Unit", self.unit.name)
		self.assertFalse(frappe.db.exists("Home Offer", got["name"]))

	def hold(self, name, **more):
		return self.as_(MANAGER, hold.approve, name=self.request(name), home=self.unit.name, until=add_days(nowdate(), 5), **more)

	def agreement(self, held):
		start = self.as_(SALES_A, pipeline.agreement_defaults, held["reservation"])
		return start, {"doctype": "Sales Agreement", "company": self.company, "agreement_date": nowdate(), **start}

	def test_the_price_they_said_yes_to_reaches_the_agreement(self):
		quoted = self.quote(discount=100_000)
		frappe.db.set_value("Property Quotation", quoted.name, {"discount_status": "Approved"})
		got, token = self.made(property_unit=None, quotation=quoted.name, payment_plan=None)
		offer.accept(token)
		# the day of the quotation passes and the price list goes up before the agreement is drawn up
		frappe.db.set_value("Property Quotation", quoted.name, "valid_till", add_days(nowdate(), -1))
		held = self.hold(got["name"])
		frappe.db.set_value("Property Unit", self.unit.name, "list_price", flt(self.unit.list_price) + 500_000)
		start, doc = self.agreement(held)
		self.assertEqual(start["sale_price"] - start["discount_amount"], flt(quoted.final_price))
		self.as_(SALES_A, lambda: frappe.get_doc(doc).run_method("validate"))
		with self.assertRaises(frappe.ValidationError):
			self.as_(SALES_A, lambda: frappe.get_doc({**doc, "discount_amount": start["discount_amount"] + 5_000_000}).run_method("validate"))

	def test_asking_on_the_homes_own_page_is_a_yes_to_the_offer(self):
		got, token = self.made()
		walk = offer.read(token)["walk"].rsplit("/", 1)[-1]
		hold.ask(walk, note="We love it.")
		self.assertEqual(self.state(token), "Accepted")
		note = frappe.db.get_value("Hold Request", self.request(got["name"]), "note")
		self.assertIn(f"{flt(self.unit.list_price):,.0f}", note)
		self.assertIn("We love it.", note)
		# asking once more, from a page opened before, does not loosen the yes
		hold.ask(walk)
		self.assertEqual(self.state(token), "Accepted")
		self.assertTrue(offer.take_back(token)["kept"])
		self.assertEqual(self.state(token), "Open")

	def test_a_home_kept_for_them_by_phone_is_not_told_as_gone(self):
		_got, token = self.made()
		frappe.set_user("Administrator")
		other = frappe.get_doc({"doctype": "Customer", "customer_name": "K. Perera", "customer_type": "Individual", "customer_group": self.group, "mobile_no": "077 123 4567"}).insert().name
		frappe.get_doc({"doctype": "Reservation", "property_unit": self.unit.name, "customer": other, "reserved_on": nowdate(), "expiry_date": add_days(nowdate(), 7)}).insert()
		frappe.set_user("Guest")
		self.assertEqual(self.state(token), "Held")
		self.assertIn("price", offer.read(token)["offer"])
		# once the offer itself has ended, its price is not shown with the hold
		frappe.db.set_value("Home Offer", _got["name"], "valid_until", add_days(nowdate(), -1))
		self.assertEqual(self.state(token), "Held")
		self.assertNotIn("price", offer.read(token)["offer"])

	def test_a_declined_offer_ends_on_its_day_too(self):
		got, token = self.made()
		offer.accept(token)
		self.as_(MANAGER, hold.decline, name=self.request(got["name"]), home=self.unit.name)
		frappe.db.set_value("Home Offer", got["name"], "valid_until", add_days(nowdate(), -1))
		frappe.set_user("Guest")
		told = offer.read(token)["offer"]
		self.assertEqual(told["state"], "Ended")
		self.assertNotIn("price", told)

	def test_a_quotation_from_before_the_price_changed_is_not_offered(self):
		quoted = self.quote()
		frappe.db.set_value("Property Unit", self.unit.name, "list_price", flt(self.unit.list_price) + 1_000_000)
		with self.assertRaises(frappe.ValidationError):
			self.made(property_unit=None, quotation=quoted.name, payment_plan=None)

	def test_a_quotation_on_its_last_day_is_offered_for_that_day(self):
		quoted = self.quote()
		frappe.db.set_value("Property Quotation", quoted.name, "valid_till", nowdate())
		got, _token = self.made(property_unit=None, quotation=quoted.name, payment_plan=None, days=0)
		self.assertEqual(got["days_left"], 0)
		with self.assertRaises(frappe.ValidationError):
			self.made(days=0)

	def test_a_deleted_customer_takes_their_offer_along(self):
		quoted = self.quote()
		got, _token = self.made(property_unit=None, quotation=quoted.name, payment_plan=None)
		frappe.set_user("Administrator")
		quoted.delete()
		frappe.delete_doc("Customer", quoted.customer)
		self.assertFalse(frappe.db.exists("Home Offer", got["name"]))
