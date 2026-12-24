# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""Demo prices (property/demo_prices.py) and the price list that replaces them (property/price_list.py)."""

import csv
import io
import json
import os
import tempfile

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import flt, nowdate

from primeos.prime_os import dashboard
from primeos.property import buyer_link, demo_prices, demo_sales, price_list, studio
from primeos.property.test_studio import SALES_A, SALES_B, _user
from primeos.sales_pipeline.pipeline import agreement_defaults
from primeos.system_check import invariants

MANAGER = "demo-price-manager@primeerp.test"


class TestDemoPrices(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		self.company = companies[0]
		_user(SALES_A, ["Sales Executive"], companies[0])
		_user(SALES_B, ["Sales Manager"], companies[1])
		_user(MANAGER, ["Sales Manager"], companies[0])
		tag = self.tag = frappe.generate_hash(length=6).upper()
		self.project = frappe.get_doc({"doctype": "Project", "project_name": f"Demo Price {tag}", "company": self.company}).insert().name
		self.kind = frappe.get_doc({
			"doctype": "Unit Type", "type_name": f"One {tag}", "project": self.project, "kind": "Apartment", "size_sqft": 570, "unit_count": 4,
			"residence_class": "Standard",
		}).insert().name
		self.homes = [self.home(n) for n in range(1, 4)]
		self.real = self.home(4, list_price=70000000)
		self.folder = tempfile.mkdtemp()
		self.plan = {"per_sqft": 482.8947, "from_floor": 1, "floor_step": 2.5, "round_to": 250, "views": {"Sea": 1.1}, "classes": {}}
		with open(os.path.join(self.folder, "project.json"), "w") as handle:
			json.dump({"project": f"Demo Price {tag}", "company": self.company, "demo_prices": self.plan}, handle)
		self.currency = frappe.db.get_value("Company", self.company, "default_currency")
		if self.currency != "USD":
			frappe.db.delete("Currency Exchange", {"from_currency": "USD", "to_currency": self.currency, "date": nowdate()})
			frappe.get_doc({
				"doctype": "Currency Exchange", "from_currency": "USD", "to_currency": self.currency, "exchange_rate": 300, "date": nowdate(),
			}).insert()
		demo_prices.load(self.folder, commit=0)

	def tearDown(self):
		frappe.set_user("Administrator")

	def home(self, n, **more):
		return frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"D{self.tag}-{n}", "project": self.project, "company": self.company,
			"unit_type": self.kind, "floor_no": str(n), "size_sqft": 570, "status": "Available", "tower": "T", **more,
		}).insert().name

	def read(self, name, field="list_price"):
		return frappe.db.get_value("Property Unit", name, field)

	def customer(self):
		return frappe.get_doc({"doctype": "Customer", "customer_name": f"Demo Buyer {frappe.generate_hash(length=5)}", "customer_type": "Individual",
			"customer_group": frappe.db.get_value("Customer Group", {"is_group": 0})}).insert().name

	def test_the_prices_follow_the_plan_and_leave_real_ones(self):
		self.assertEqual(demo_prices.usd(self.plan, 570, 1), 275250)
		self.assertEqual(demo_prices.usd(self.plan, 570, 1, "Sea"), 302750)
		self.assertGreater(demo_prices.usd(self.plan, 570, 9), demo_prices.usd(self.plan, 570, 8))
		if self.currency != "USD":
			self.assertEqual(self.read(self.homes[0]), 275250 * 300)
		self.assertTrue(all(self.read(h, "price_is_demo") for h in self.homes))
		self.assertEqual((self.read(self.real), self.read(self.real, "price_is_demo")), (70000000, 0))
		again = demo_prices.load(self.folder, commit=0)
		self.assertEqual((again["priced"], again["left_alone"]), (3, 1))
		self.assertEqual(demo_prices.remove(self.project, commit=0)["removed"], 3)
		self.assertEqual((flt(self.read(self.homes[0])), self.read(self.homes[0], "price_is_demo")), (0, 0))
		self.assertEqual(self.read(self.real), 70000000)

	def show(self, name, status):
		frappe.db.set_value("Property Unit", name, {"status": status, "status_is_demo": 1})

	def test_demo_sales_are_marked_repeat_the_same_and_clear(self):
		codes = [demo_sales.shown_as(f"PM-{n}", 3) for n in range(1000)]
		self.assertTrue(360 < codes.count("Sold") < 480 and 90 < codes.count("Reserved") < 190)
		self.assertLess([demo_sales.shown_as(f"PM-{n}", 22) for n in range(1000)].count("Sold"), 200)
		more = [self.home(n) for n in range(10, 40)]
		lead = frappe.get_doc({"doctype": "Lead", "lead_name": f"Visitor {self.tag}", "company": self.company}).insert().name
		frappe.get_doc({"doctype": "Site Visit", "lead": lead, "project": self.project, "property_unit": more[0], "scheduled_on": f"{nowdate()} 10:00:00", "status": "Scheduled"}).insert()
		done = demo_sales.load(self.project, commit=0)
		shown = {n: self.read(n, "status") for n in self.homes + [self.real] + more if self.read(n, "status_is_demo")}
		self.assertEqual((len(shown), "Available" in shown.values()), (done["sold"] + done["reserved"], False))
		self.assertTrue(done["sold"] or done["reserved"])  # the codes are new each time, so either one may be missing among so few homes
		self.assertNotIn(more[0], shown)
		again = demo_sales.load(self.project, commit=0)
		self.assertEqual((again["sold"], again["reserved"]), (0, 0))
		self.assertTrue(dashboard.executive_summary(self.company)["demo_sales"])
		self.assertEqual(sum(u.status_is_demo for u in studio.building(self.project)["units"]), len(shown))
		# somebody of another company, or who may not change homes, clears nothing
		frappe.set_user(SALES_B)
		with self.assertRaises((frappe.PermissionError, frappe.ValidationError)):
			demo_sales.clear(self.project)
		frappe.set_user(SALES_A)
		with self.assertRaises(frappe.PermissionError):
			demo_sales.clear(self.project)
		frappe.set_user(MANAGER)
		self.assertEqual(demo_sales.clear(self.project)["cleared"], len(shown))
		self.assertEqual({self.read(n, "status") for n in shown}, {"Available"})

	def test_a_real_sale_is_not_cleared_and_a_save_cannot_call_one_a_demo(self):
		frappe.db.set_value("Property Unit", self.homes[0], "status", "Sold")
		self.show(self.homes[1], "Reserved")
		doc = frappe.get_doc("Property Unit", self.homes[0])
		doc.status_is_demo = 1
		doc.save()
		self.assertFalse(self.read(self.homes[0], "status_is_demo"))
		self.assertEqual(demo_sales.clear(self.project)["cleared"], 1)
		self.assertEqual((self.read(self.homes[0], "status"), self.read(self.homes[1], "status")), ("Sold", "Available"))
		new = frappe.get_doc({"doctype": "Property Unit", "unit_code": f"D{self.tag}-77", "project": self.project, "company": self.company,
			"unit_type": self.kind, "status": "Available", "status_is_demo": 1}).insert().name
		self.assertFalse(self.read(new, "status_is_demo"))

	def test_a_demo_sale_never_stands_in_the_way_of_a_real_one(self):
		before = dashboard.executive_summary(self.company)["unsold_inventory_value"]
		self.show(self.homes[0], "Sold")
		self.show(self.homes[1], "Reserved")
		# nothing was sold: the value of what is left to sell stays
		self.assertEqual(dashboard.executive_summary(self.company)["unsold_inventory_value"], before)
		self.assertTrue(next(p for p in studio.projects() if p["name"] == self.project)["demo_sales"])
		sent = buyer_link.create(self.homes[0], "Real Buyer", more_homes=json.dumps([self.homes[1]]))
		self.assertTrue(sent)
		held = studio.sell_home(self.homes[0], hold_days=7, customer=self.customer())
		self.assertTrue(held)
		home = frappe.db.get_value("Property Unit", self.homes[0], ["status", "status_is_demo", "active_reservation"], as_dict=True)
		self.assertEqual((home.status, home.status_is_demo, bool(home.active_reservation)), ("Reserved", 0, True))
		# clearing the demo leaves the real reservation, even if the mark had stayed on it
		frappe.db.set_value("Property Unit", self.homes[0], "status_is_demo", 1)
		self.assertIn(self.homes[0], invariants.demo_home_is_free())
		self.assertEqual(demo_sales.clear(self.project)["cleared"], 1)
		self.assertEqual((self.read(self.homes[0], "status"), self.read(self.homes[1], "status")), ("Reserved", "Available"))

	def test_a_home_shown_as_sold_takes_its_real_price_and_a_buyer_sees_it_available(self):
		self.show(self.homes[0], "Sold")
		self.show(self.real, "Sold")
		listed = {r[0]: r for r in csv.reader(io.StringIO(price_list.download(self.project)["content"].lstrip("\ufeff")))}
		self.assertEqual(listed[f"D{self.tag}-1"][6], "Sold (demo)")
		self.assertEqual(next(p for p in price_list.projects() if p["name"] == self.project)["demo_sales"], 2)
		sent = price_list.upload(self.project, f"Home,New price\nD{self.tag}-1,65000000\n", apply=1)
		self.assertEqual((sent["kept"], sent["problems"]), (True, []))
		self.assertEqual((self.read(self.homes[0]), self.read(self.homes[0], "status")), (65000000, "Sold"))
		# a real price that was there is still guarded as any other
		frappe.set_user(MANAGER)
		doc = frappe.get_doc("Property Unit", self.real)
		doc.list_price = 100
		with self.assertRaises(frappe.ValidationError):
			doc.save()
		frappe.set_user("Administrator")
		codes = {h["name"]: h for h in buyer_link.qr_codes(project=self.project)["homes"]}
		self.assertEqual((codes[self.homes[0]]["gone"], codes[self.homes[0]]["status"]), (False, "Available"))
		page = buyer_link.home(codes[self.homes[0]]["path"].rsplit("/", 1)[-1])
		self.assertEqual((page["open"], page["home"]["status"]), (True, "Available"))

	def test_the_first_real_price_needs_no_approval_and_the_next_cut_does(self):
		frappe.set_user(MANAGER)
		doc = frappe.get_doc("Property Unit", self.homes[0])
		doc.list_price = 1000000
		doc.save()
		self.assertEqual((self.read(doc.name), self.read(doc.name, "price_is_demo"), self.read(doc.name, "peak_list_price")), (1000000, 0, 1000000))
		# calling a real price a demo on the way in changes nothing: the cut still needs its authority
		doc = frappe.get_doc("Property Unit", self.real)
		doc.price_is_demo = 1
		doc.list_price = 100
		with self.assertRaises(frappe.ValidationError):
			doc.save()
		doc = frappe.get_doc("Property Unit", self.real)
		doc.price_is_demo = 1
		doc.save()
		self.assertFalse(self.read(self.real, "price_is_demo"))
		frappe.set_user("Administrator")
		new = self.home(9, list_price=5, price_is_demo=1)
		self.assertFalse(self.read(new, "price_is_demo"))

	def test_a_demo_price_is_never_signed(self):
		buyer = self.customer()
		out = studio.sell_home(self.homes[1], customer=buyer, hold_days=7, quote=1)
		self.assertTrue(frappe.db.get_value("Property Quotation", out["quotation"], "price_is_demo"))
		agreement = {
			"doctype": "Sales Agreement", "customer": buyer, "property_unit": self.homes[1], "reservation": out["reservation"],
			"company": self.company, "sale_price": self.read(self.homes[1]), "agreement_date": nowdate(),
		}
		with self.assertRaisesRegex(frappe.ValidationError, "demo price"):
			frappe.get_doc(agreement).insert()
		# the real price can come while the home is held, and then it can be signed
		doc = frappe.get_doc("Property Unit", self.homes[1])
		doc.list_price = 60000000
		doc.save()
		self.assertFalse(self.read(self.homes[1], "price_is_demo"))
		frappe.get_doc({**agreement, "sale_price": 60000000}).insert()
		# from then on the held home's price is closed again
		doc = frappe.get_doc("Property Unit", self.homes[1])
		doc.list_price = 61000000
		with self.assertRaises(frappe.ValidationError):
			doc.save()
		# the quotation says what it was until somebody saves it again, at the real price
		self.assertTrue(frappe.db.get_value("Property Quotation", out["quotation"], "price_is_demo"))
		quote = frappe.get_doc("Property Quotation", out["quotation"])
		quote.save()
		self.assertEqual(frappe.db.get_value("Property Quotation", quote.name, ["quoted_price", "price_is_demo"]), (60000000, 0))

	def test_a_discount_on_a_demo_price_is_not_carried(self):
		buyer = self.customer()
		out = studio.sell_home(self.homes[1], customer=buyer, hold_days=7, quote=1)
		frappe.db.set_value("Property Quotation", out["quotation"], {"discount_amount": 500, "discount_status": "Approved"})
		self.assertEqual(agreement_defaults(out["reservation"])["discount_amount"], 0)
		frappe.db.set_value("Property Quotation", out["quotation"], "price_is_demo", 0)
		self.assertEqual(agreement_defaults(out["reservation"])["discount_amount"], 500)

	def test_every_screen_is_told(self):
		units = {u["name"]: u for u in studio.building(self.project)["units"]}
		self.assertTrue(units[self.homes[0]]["price_is_demo"])
		self.assertFalse(units[self.real]["price_is_demo"])
		self.assertTrue(dashboard.executive_summary(self.company)["demo_prices"])
		for name, demo in ((self.homes[0], True), (self.real, False)):
			for show in (1, 0):
				frappe.set_user(SALES_A)
				token = buyer_link.create(name, "Demo Buyer", show_price=show)["path"].rsplit("/", 1)[-1]
				page = buyer_link.home(token)
				frappe.set_user("Administrator")
				self.assertEqual(page["price"] and page["price"]["demo"], demo if show else None)

	def filled(self, prices):
		sheet = list(csv.reader(io.StringIO(price_list.download(self.project)["content"].lstrip("\ufeff"))))
		for row in sheet[1:]:
			row[-1] = prices.get(row[0], "")
		out = io.StringIO()
		csv.writer(out).writerows(sheet)
		return out.getvalue()

	def test_the_price_list_goes_out_and_comes_back(self):
		frappe.set_user(MANAGER)
		got = price_list.download(self.project)
		sheet = list(csv.reader(io.StringIO(got["content"].lstrip("\ufeff"))))
		self.assertEqual((got["homes"], len(sheet), sheet[1][0], sheet[1][-2], sheet[1][-1], sheet[4][-2]), (4, 5, self.homes[0], "Demo", "", "Real"))
		listed = {p["name"]: p for p in price_list.projects(self.company)}
		self.assertEqual((listed[self.project]["homes"], listed[self.project]["demo"]), (4, 3))
		demo = self.read(self.homes[1])
		text = self.filled({self.homes[0]: "LKR 59,000,000", self.homes[1]: f"{demo:.0f}", self.real: "70000000"})
		seen = price_list.upload(self.project, text)
		self.assertEqual((seen["changes"], seen["same"], seen["empty"], seen["problems"], seen["kept"]), (2, 1, 1, [], False))
		self.assertTrue(self.read(self.homes[0], "price_is_demo"))
		self.assertTrue(price_list.upload(self.project, text, apply=1)["kept"])
		self.assertEqual((self.read(self.homes[0]), self.read(self.homes[0], "price_is_demo")), (59000000, 0))
		# the same figure as the demo, sent back as the price, is the price
		self.assertEqual((self.read(self.homes[1]), self.read(self.homes[1], "price_is_demo")), (demo, 0))
		self.assertTrue(self.read(self.homes[2], "price_is_demo"))
		# Excel in some countries writes semicolons
		self.assertEqual(price_list.upload(self.project, f"Home;New price\n{self.homes[2]};61000000\n")["changes"], 1)

	def test_a_wrong_line_keeps_the_whole_list_out(self):
		frappe.set_user(MANAGER)
		for bad in ("abc", "-5", "0", "1e9", "=1+1"):
			seen = price_list.upload(self.project, self.filled({self.homes[0]: "59000000", self.homes[1]: bad}), apply=1)
			self.assertFalse(seen["kept"])
			self.assertIn("not a price", seen["problems"][0])
			self.assertTrue(self.read(self.homes[0], "price_is_demo"))
		# a cut beyond the person's authority, a home that is not there, a home twice
		self.assertTrue(price_list.upload(self.project, self.filled({self.homes[0]: "59000000", self.real: "1"}), apply=1)["problems"])
		text = f"Home,New price\nNOBODY-1,5\n{self.homes[0]},6\n{self.homes[0]},7\n"
		self.assertEqual(len(price_list.upload(self.project, text, apply=1)["problems"]), 2)
		self.assertTrue(self.read(self.homes[0], "price_is_demo"))
		self.assertEqual(self.read(self.real), 70000000)
		with self.assertRaises(frappe.ValidationError):
			price_list.upload(self.project, "Name,Cost\na,1\n")

	def test_a_price_is_read_as_it_was_meant_or_not_at_all(self):
		signs = price_list._signs("LKR")
		for text, price in {"59,000,000": 59000000, "LKR 59,000,000.50": 59000000.5, "Rs. 5,90,00,000": 59000000, "59 000 000": 59000000}.items():
			self.assertEqual(price_list._price(text, signs), price, text)
		for text in ("59,5", "59000000,50", "USD 240,000", "$240000", "-5", "59,00,00", "abc"):
			with self.assertRaises(ValueError, msg=text):
				price_list._price(text, signs)

	def test_homes_out_of_the_ordinary_do_not_stop_the_rest(self):
		"""One whose real price was cleared is left alone; one held without a price can still get its first."""
		cleared, held = self.home(5, list_price=60000000), self.homes[0]
		frappe.db.set_value("Property Unit", cleared, "list_price", 0)
		frappe.db.set_value("Property Unit", held, "status", "Reserved")
		demo_prices.remove(self.project, commit=0)
		self.assertEqual(self.read(held), 0)
		demo_prices.load(self.folder, commit=0)
		self.assertEqual((self.read(cleared), self.read(held, "price_is_demo")), (0, 1))
		demo_prices.remove(self.project, commit=0)
		doc = frappe.get_doc("Property Unit", held)
		doc.list_price = 58000000
		doc.save()
		self.assertEqual((self.read(held), self.read(held, "price_is_demo")), (58000000, 0))
		doc.list_price = 59000000
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_only_those_who_may_change_homes(self):
		for user in (SALES_A, SALES_B):
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError):
				price_list.download(self.project)
			with self.assertRaises(frappe.PermissionError):
				price_list.upload(self.project, f"Home,New price\n{self.homes[0]},5\n", apply=1)
		frappe.set_user(SALES_B)
		self.assertNotIn(self.project, [p["name"] for p in price_list.projects()])
