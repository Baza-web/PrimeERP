# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_to_date, cstr, now_datetime, nowdate

from primeos.prime_os import reminders, watch
from primeos.prime_os.reminders import DOCTYPE, reminded, today


class TestReminders(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.company = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, limit=1)[0].name
		self.project = frappe.get_all("Project", limit=1)[0].name
		self.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test Reminder Buyer", "customer_type": "Individual", "customer_group": "Individual", "mobile_no": "+94 77 123 4567",
		}).insert()
		self.unit_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": f"Test RM {frappe.generate_hash(length=5)}", "project": self.project, "kind": "Apartment", "size_sqft": 600, "unit_count": 1,
		}).insert()
		self.unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TRM-{frappe.generate_hash(length=6)}", "project": self.project, "company": self.company,
			"unit_type": self.unit_type.name, "list_price": 1_000_000,
		}).insert()
		self.plan = frappe.get_doc({
			"doctype": "Sale Payment Plan", "customer": self.customer.name, "property_unit": self.unit.name, "company": self.company, "total_price": 1_000_000, "anchor_date": nowdate(),
			"installments": [
				{"installment_no": n, "period_label": f"Part {n}", "percent_of_price": 25, "due_date_basis": "Calendar Month from Agreement Date"} for n in (1, 2, 3, 4)
			],
		}).insert()
		self.rows = [r.name for r in self.plan.installments]
		# late by ten days, late by one, in three days, in two months
		for row, days in zip(self.rows, (-10, -1, 3, 60)):
			frappe.db.set_value("Payment Plan Installment Row", row, {"due_date": add_days(nowdate(), days), "amount": 250_000, "paid_amount": 0})

	def tearDown(self):
		frappe.set_user("Administrator")

	def pay(self, *rows, amount=250_000):
		for n in rows:
			frappe.db.set_value("Payment Plan Installment Row", self.rows[n], "paid_amount", amount)

	def mine(self, group="ask"):
		found = [b for b in today()[group] if b["plan"] == self.plan.name]
		self.assertLessEqual(len(found), 1)
		return found[0] if found else None

	def write(self, days_ago=0, **more):
		name = reminded(self.plan.name, **{"how": "WhatsApp", "instalments": frappe.as_json(self.rows[:2]), **more})["name"]
		if days_ago:
			frappe.db.set_value(DOCTYPE, name, "reminded_on", add_to_date(now_datetime(), days=-days_ago))
		return name

	def test_one_line_a_buyer_with_what_is_late_and_what_comes(self):
		b = self.mine()
		self.assertEqual([r["row_name"] for r in b["rows"]], self.rows[:3])
		self.assertEqual((b["stage"], b["late_days"], b["late_sum"], b["sum"]), ("late", 10, 500_000, 750_000))
		self.assertEqual((b["name"], b["home"], b["mobile"]), ("Test Reminder Buyer", self.unit.unit_code, "94771234567"))
		self.assertEqual(b["currency"], frappe.get_cached_value("Company", self.company, "default_currency"))

	def test_the_stage_follows_the_oldest_open_instalment(self):
		self.pay(0, 1)
		self.assertEqual(self.mine()["stage"], "soon")
		frappe.db.set_value("Payment Plan Installment Row", self.rows[2], "due_date", nowdate())
		self.assertEqual(self.mine()["stage"], "today")
		self.pay(2)
		self.assertIsNone(self.mine())

	def test_part_of_an_instalment_leaves_the_rest_to_ask_for(self):
		self.pay(0, amount=100_000)
		self.assertEqual(self.mine()["rows"][0]["outstanding"], 150_000)

	def test_who_was_reminded_is_left_in_peace_for_some_days(self):
		name = self.write()
		self.assertIsNone(self.mine())
		self.assertEqual(self.mine("rest")["rests"]["why"], "reminded")
		frappe.db.set_value(DOCTYPE, name, "reminded_on", add_to_date(now_datetime(), days=-reminders.REST + 1))
		self.assertEqual(self.mine("rest")["rests"]["until"], cstr(add_days(nowdate(), 1)))
		frappe.db.set_value(DOCTYPE, name, "reminded_on", add_to_date(now_datetime(), days=-reminders.REST))
		b = self.mine()
		self.assertEqual((b["times"], b["before"][0]["how"]), (1, "WhatsApp"))

	def test_no_answer_brings_them_back_tomorrow(self):
		name = self.write(how="Call", reached=0, promised_on=add_days(nowdate(), 3))
		doc = frappe.get_doc(DOCTYPE, name)
		self.assertFalse(doc.reached or doc.promised_on, "nobody was there to promise anything")
		self.assertEqual(self.mine("rest")["rests"]["why"], "no_answer")
		frappe.db.set_value(DOCTYPE, name, "reminded_on", add_to_date(now_datetime(), days=-1))
		self.assertTrue(self.mine())
		# a message cannot go unanswered in that sense
		self.assertTrue(frappe.db.get_value(DOCTYPE, self.write(how="Email", reached=0), "reached"))

	def test_a_promise_is_waited_for_and_then_asked_about_first(self):
		name = self.write(days_ago=20, promised_on=add_days(nowdate(), 4))
		self.assertEqual(self.mine("rest")["rests"], {"why": "promised", "until": cstr(add_days(nowdate(), 4))})
		frappe.db.set_value(DOCTYPE, name, "promised_on", nowdate())
		self.assertTrue(self.mine("rest"), "the day itself is theirs")
		frappe.db.set_value(DOCTYPE, name, "promised_on", add_days(nowdate(), -1))
		self.assertEqual(self.mine()["stage"], "broken")
		# asked about since: left in peace again, and still a promise that was not kept
		self.write()
		self.assertEqual(self.mine("rest")["stage"], "broken")

	def test_a_promise_is_only_for_what_it_was_about(self):
		self.write(days_ago=20, promised_on=add_days(nowdate(), 4))
		frappe.db.set_value("Payment Plan Installment Row", self.rows[2], "due_date", nowdate())
		b = self.mine()
		self.assertTrue(b, "an instalment that came due since is asked for")
		self.assertEqual([r["waits"] for r in b["rows"]], [True, True, False], "and only that one")
		self.assertEqual((b["stage"], b["late_days"]), ("today", 0))
		# asked for it: left in peace, though the other day is still to come
		name = self.write(days_ago=1, instalments=frappe.as_json(self.rows[2:3]))
		self.assertEqual(self.mine("rest")["rests"]["why"], "reminded")
		# a day for this one does not undo the day for the others
		frappe.db.set_value(DOCTYPE, name, "promised_on", add_days(nowdate(), 1))
		self.assertEqual([r["promised_on"] for r in self.mine("rest")["rows"]], [cstr(add_days(nowdate(), n)) for n in (4, 4, 1)])
		frappe.db.set_value(DOCTYPE, name, "promised_on", add_days(nowdate(), -1))
		b = self.mine()
		self.assertEqual((b["stage"], b["promised_on"]), ("broken", cstr(add_days(nowdate(), -1))))
		# paid: what was promised is not held against them later
		self.pay(2)
		self.assertIsNone(self.mine("rest")["promised_on"])

	def test_a_new_day_takes_the_place_of_the_old_one(self):
		self.write(days_ago=9, promised_on=nowdate())
		frappe.db.set_value(DOCTYPE, {"plan": self.plan.name}, "promised_on", add_days(nowdate(), -2))
		self.write(promised_on=add_days(nowdate(), 6))
		self.assertEqual(self.mine("rest")["rests"], {"why": "promised", "until": cstr(add_days(nowdate(), 6))})
		self.assertEqual([str(p.promised_on) for p in reminders.promises([self.company]) if p.plan == self.plan.name], [cstr(add_days(nowdate(), 6))])

	def test_one_shared_plan_does_not_open_the_list(self):
		email = f"rm-{frappe.generate_hash(length=6)}@example.com"
		frappe.get_doc({"doctype": "User", "email": email, "first_name": "RM", "send_welcome_email": 0, "roles": [{"role": "Projects User"}]}).insert(ignore_permissions=True)
		frappe.share.add_docshare("Sale Payment Plan", self.plan.name, email, read=1, flags={"ignore_share_permission": True})
		frappe.set_user(email)
		with self.assertRaises(frappe.PermissionError):
			today()

	def test_what_is_refused(self):
		for more in ({"how": "Pigeon"}, {"promised_on": add_days(nowdate(), -1)}, {"promised_on": add_days(nowdate(), reminders.FURTHEST + 1)}, {"instalments": '["not-there"]'}):
			with self.assertRaises(frappe.ValidationError):
				self.write(**more)
		self.pay(0, 1)
		with self.assertRaises(frappe.ValidationError):
			self.write()
		self.assertFalse(frappe.db.exists(DOCTYPE, {"plan": self.plan.name}))

	def test_only_those_who_may_read_the_plan(self):
		email = f"rm-{frappe.generate_hash(length=6)}@example.com"
		frappe.get_doc({"doctype": "User", "email": email, "first_name": "RM", "send_welcome_email": 0, "roles": [{"role": "Projects User"}]}).insert(ignore_permissions=True)
		frappe.set_user(email)
		with self.assertRaises(frappe.PermissionError):
			today()
		with self.assertRaises(frappe.PermissionError):
			self.write()

	def test_only_ones_own_companies(self):
		other = frappe.get_all("Company", filters={"name": ["not in", [self.company]]}, pluck="name", limit=1)[0]
		email = f"rm-{frappe.generate_hash(length=6)}@example.com"
		frappe.get_doc({"doctype": "User", "email": email, "first_name": "RM", "send_welcome_email": 0, "roles": [{"role": "Finance Officer"}]}).insert(ignore_permissions=True)
		frappe.get_doc({"doctype": "User Permission", "user": email, "allow": "Company", "for_value": other}).insert(ignore_permissions=True)
		frappe.set_user(email)
		self.assertIsNone(self.mine())
		with self.assertRaises(frappe.PermissionError):
			self.write()

	def test_a_finance_officer_writes_it_down(self):
		email = f"rm-{frappe.generate_hash(length=6)}@example.com"
		frappe.get_doc({"doctype": "User", "email": email, "first_name": "RM", "send_welcome_email": 0, "roles": [{"role": "Finance Officer"}]}).insert(ignore_permissions=True)
		frappe.get_doc({"doctype": "User Permission", "user": email, "allow": "Company", "for_value": self.company}).insert(ignore_permissions=True)
		frappe.set_user(email)
		self.assertEqual(self.mine()["name"], "Test Reminder Buyer")
		self.assertEqual(frappe.db.get_value(DOCTYPE, self.write(note=" soon "), ["reminded_by", "note", "owed"]), (email, "soon", 500_000))

	def test_a_broken_promise_is_missed_on_the_panel(self):
		name = self.write(days_ago=9, promised_on=nowdate())
		rule = next(r for r in watch.RULES if r["key"] == "promises")
		find = lambda: next((r for r in watch._found(rule, [self.company], frappe.get_list, watch._settings()) if r.name == name), None)  # noqa: E731
		self.assertEqual(find().state, watch.WAITING)
		frappe.db.set_value(DOCTYPE, name, "promised_on", add_days(nowdate(), -2))
		row = find()
		self.assertEqual((row.state, row.late, row.owed), (watch.MISSED, 2, 500_000))
		self.assertEqual(rule["label"](row)[0], "Test Reminder Buyer")
		self.assertEqual(watch._people(rule, frappe._dict(row, owner="Administrator"), {}), [])
		# the bell opens the list, not the figures of the month
		self.assertEqual(watch.ROUTES["Sale Payment Plan"], "collections?tab=reminders")
		# put off with its building stage: no longer waited for
		for r in self.rows[:2]:
			frappe.db.set_value("Payment Plan Installment Row", r, "due_date", add_days(nowdate(), 90))
		self.assertIsNone(find())

	def test_it_goes_with_the_plan(self):
		self.write()
		frappe.delete_doc("Sale Payment Plan", self.plan.name, force=True)
		self.assertFalse(frappe.db.exists(DOCTYPE, {"plan": self.plan.name}))
