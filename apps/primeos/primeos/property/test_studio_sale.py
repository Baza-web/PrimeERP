# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""Selling from the Studio: the payment plan a buyer is shown, and holding or quoting a home."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate, nowdate

from primeos.property import studio
from primeos.property.test_studio import NO_ROLE, SALES_A, SALES_B, _user


class TestStudioSale(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		self.company = companies[0]
		_user(SALES_A, ["Sales Executive"], companies[0])
		_user(SALES_B, ["Sales Executive"], companies[1])
		_user(NO_ROLE, [])
		tag = self.tag = frappe.generate_hash(length=6)
		self.project = frappe.get_doc({
			"doctype": "Project", "project_name": f"Test Sale {tag}", "company": self.company,
		}).insert()
		self.unit = self.home("1")
		self.template = frappe.get_doc({
			"doctype": "Payment Plan Template", "template_name": f"Test Sale {tag}", "project": self.project.name,
			"installments": [
				{"installment_no": n, "period_label": label, "percent_of_price": share, "due_date_basis": "Calendar Month from Agreement Date"}
				for n, label, share in ((1, "On signing", 33.33), (2, "Month 1", 33.33), (3, "Final", 33.34))
			],
		}).insert()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def home(self, code, price=10_000_001):
		return frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TS{code}-{self.tag}", "project": self.project.name,
			"company": self.company, "floor_no": "3", "list_price": price,
		}).insert()

	def status(self):
		return frappe.db.get_value("Property Unit", self.unit.name, "status")

	def test_the_plan_shown_is_the_whole_price_on_the_dates_a_sale_today_would_have(self):
		frappe.set_user(SALES_A)
		plan = next(p for p in studio.sale_terms(self.unit.name)["plans"] if p["name"] == self.template.name)
		self.assertEqual(round(sum(r["amount"] for r in plan["rows"]), 2), 10_000_001)
		self.assertEqual(getdate(plan["rows"][0]["due"]), getdate(nowdate()))
		self.assertGreater(getdate(plan["rows"][1]["due"]), getdate(nowdate()))

	def test_a_home_without_a_price_shows_no_plan(self):
		self.assertEqual(studio.sale_terms(self.home("0", price=0).name)["plans"], [])

	def test_hold_and_quote_for_a_new_buyer(self):
		frappe.set_user(SALES_A)
		out = studio.sell_home(self.unit.name, buyer_name=f"Buyer {self.tag}", mobile="0770000000", hold_days=7, quote=1)
		self.assertEqual(self.status(), "Reserved")
		hold = frappe.db.get_value("Reservation", out["reservation"], ["customer", "quotation", "expiry_date", "status"], as_dict=True)
		self.assertEqual((hold.customer, hold.quotation, hold.status), (out["customer"], out["quotation"], "Active"))
		self.assertEqual(getdate(hold.expiry_date), getdate(add_days(nowdate(), 7)))
		self.assertEqual(frappe.db.get_value("Property Quotation", out["quotation"], "final_price"), 10_000_001)

	def test_a_quotation_alone_leaves_the_home_on_sale(self):
		frappe.set_user(SALES_A)
		out = studio.sell_home(self.unit.name, buyer_name=f"Buyer {self.tag}", quote=1)
		self.assertIsNone(out["reservation"])
		self.assertEqual(self.status(), "Available")

	def test_a_home_already_held_is_refused_and_leaves_nothing_behind(self):
		frappe.set_user(SALES_A)
		studio.sell_home(self.unit.name, buyer_name=f"First {self.tag}", hold_days=3)
		with self.assertRaises(frappe.ValidationError):
			studio.sell_home(self.unit.name, buyer_name=f"Second {self.tag}", hold_days=3, quote=1)
		self.assertFalse(frappe.db.exists("Customer", {"customer_name": f"Second {self.tag}"}))

	def test_who_may_and_what_is_asked(self):
		for args in ({}, {"hold_days": 0}, {"hold_days": 61, "buyer_name": "x"}, {"hold_days": -2, "buyer_name": "x"}, {"hold_days": 5}):
			with self.subTest(args=args), self.assertRaises(frappe.ValidationError):
				studio.sell_home(self.unit.name, **args)
		for user in (SALES_B, NO_ROLE):
			frappe.set_user(user)
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				studio.sell_home(self.unit.name, buyer_name="Nobody", hold_days=5)
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				studio.sale_terms(self.unit.name)
		frappe.set_user("Administrator")
		self.assertEqual(self.status(), "Available")
