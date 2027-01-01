# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""The Accounts department (primeos.accounts_desk).

Everything happens in two companies made for these tests, inside one transaction that is rolled
back, so the site's own books are never touched."""

import inspect
import json
from unittest.mock import patch

import frappe
from erpnext.accounts.utils import get_balance_on
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, getdate, now_datetime, nowdate

from primeos.accounts_desk import access, api, bank, budgets, entries, health, people, receipts, reports, setup
from primeos.prime_os.collections import receive_payment

ONE, TWO = "Accounts Desk Check One", "Accounts Desk Check Two"
USERS = {
	"user": ("accounts.desk.user@primeerp.test", ["Accounts User"]),
	"limited": ("accounts.desk.limited@primeerp.test", ["Accounts User"]),
	"outsider": ("accounts.desk.outsider@primeerp.test", ["Sales Manager", "Finance Manager"]),
	"owner": ("accounts.desk.owner@primeerp.test", ["Super Admin"]),
	"manager": ("accounts.desk.manager@primeerp.test", ["Accounts Manager"]),
	"colleague": ("accounts.desk.colleague@primeerp.test", ["Accounts User"]),
}
MODULES = (api, reports, entries, bank, setup, health, people, budgets, receipts)
# what a person without access may still ask: the menu's own question, which answers no
OPEN_TO_ASK = {"context"}
# the books here run over the last fifty days of one year, so early in a year they are kept in the one before
REAL = getdate(nowdate())
TODAY = nowdate() if REAL.timetuple().tm_yday > 60 else f"{REAL.year - 1}-12-20"
START = f"{getdate(TODAY).year}-01-01"


def callable_from_a_browser():
	for module in MODULES:
		for name, fn in inspect.getmembers(module, inspect.isfunction):
			if fn.__module__ == module.__name__ and fn in frappe.whitelisted:
				yield f"{module.__name__}.{name}", fn


class TestAccountsDesk(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		if TODAY != nowdate():
			back = REAL - getdate(TODAY)
			clock = patch("frappe.utils.data.now_datetime", lambda: now_datetime() - back)
			clock.start()
			cls.addClassCleanup(clock.stop)
		frappe.set_user("Administrator")
		for name, abbr in ((ONE, "ADK1"), (TWO, "ADK2")):
			frappe.get_doc({
				"doctype": "Company", "company_name": name, "abbr": abbr, "default_currency": "LKR", "country": "Sri Lanka",
				"create_chart_of_accounts_based_on": "Standard Template", "chart_of_accounts": "Standard",
			}).insert()
		for email, roles in USERS.values():
			if not frappe.db.exists("User", email):
				frappe.get_doc({
					"doctype": "User", "email": email, "first_name": "Accounts desk check", "send_welcome_email": 0,
					"roles": [{"role": r} for r in roles],
				}).insert(ignore_permissions=True)
		frappe.get_doc({
			"doctype": "User Permission", "user": USERS["limited"][0], "allow": "Company", "for_value": ONE,
		}).insert(ignore_permissions=True)
		cls.bank = frappe.get_doc({
			"doctype": "Account", "account_name": "Current Account", "company": ONE, "account_type": "Bank",
			"parent_account": "Bank Accounts - ADK1",
		}).insert().name
		cls.cash, cls.sales, cls.rent = "Cash - ADK1", "Sales - ADK1", "Office Rent - ADK1"
		group = lambda dt: frappe.db.get_value(dt, {"is_group": 0})  # noqa: E731
		cls.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Accounts Desk Buyer", "customer_type": "Individual",
			"customer_group": group("Customer Group"), "territory": group("Territory"),
		}).insert().name
		cls.supplier = frappe.get_doc({
			"doctype": "Supplier", "supplier_name": "Accounts Desk Builder", "supplier_group": group("Supplier Group"),
		}).insert().name
		cls.item = frappe.get_doc({
			"doctype": "Item", "item_code": "ACCOUNTS-DESK-CHECK", "item_group": group("Item Group"), "stock_uom": "Nos",
			"is_stock_item": 0,
		}).insert().name

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		super().tearDownClass()
		frappe.clear_cache()

	def setUp(self):
		frappe.db.savepoint("accounts_desk")
		self.conf = patch.dict(frappe.local.conf, {access.SWITCH: 1, "primeos_platform": 0})
		self.conf.start()
		self.as_("user")

	def tearDown(self):
		self.conf.stop()
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="accounts_desk")

	def as_(self, who):
		frappe.set_user(USERS[who][0])

	# ---- making things ----------------------------------------------------------------------

	def journal(self, debit, credit, amount, day=TODAY, company=ONE, post=1, **more):
		return entries.save_journal(
			company, [{"account": debit, "debit": amount}, {"account": credit, "credit": amount}], posting_date=day,
			post=post, **more,
		)["voucher_no"]

	def invoice(self, amount, days_ago=0, due_ago=0, buying=False):
		user = frappe.session.user
		frappe.set_user("Administrator")
		doc = frappe.get_doc({
			"doctype": "Purchase Invoice" if buying else "Sales Invoice", "company": ONE, "set_posting_time": 1,
			"supplier" if buying else "customer": self.supplier if buying else self.customer, "currency": "LKR",
			"conversion_rate": 1, "posting_date": add_days(TODAY, -days_ago), "due_date": add_days(TODAY, -due_ago),
			"items": [{"item_code": self.item, "qty": 1, "rate": amount, "cost_center": "Main - ADK1",
				"expense_account" if buying else "income_account": self.rent if buying else self.sales}],
		})
		if buying:
			doc.bill_no = frappe.generate_hash(length=6)
		doc.insert()
		doc.submit()
		frappe.set_user(user)
		return doc.name

	def some_books(self):
		self.journal(self.cash, "Capital Stock - ADK1", 500_000, START)
		self.journal(self.bank, self.sales, 120_000, add_days(TODAY, -3))
		self.journal(self.rent, self.cash, 45_000.55)
		self.invoice(80_000, 50, 40)
		self.invoice(30_000, buying=True)

	# ---- who may come in --------------------------------------------------------------------

	def refused_everywhere(self):
		tried = 0
		for name, fn in callable_from_a_browser():
			if name.rsplit(".", 1)[1] in OPEN_TO_ASK or fn.__module__.endswith(".people"):
				continue
			given = {
				p.name: "x" for p in inspect.signature(fn).parameters.values() if p.default is inspect.Parameter.empty
			}
			if "company" in inspect.signature(fn).parameters:
				given["company"] = ONE
			for number in ("amount", "counted", "rate", "on"):
				if number in given:
					given[number] = 1
			with self.assertRaises(frappe.PermissionError, msg=name):
				fn(**given)
			tried += 1
		self.assertGreater(tried, 35)

	def test_off_for_the_site_refuses_everyone(self):
		with patch.dict(frappe.local.conf, {access.SWITCH: 0}):
			frappe.set_user("Administrator")
			self.assertEqual(api.context(), {"on": False})
			self.refused_everywhere()
			self.as_("owner")
			self.assertEqual(people.access_list(), {"on": False, "levels": {}})
			with self.assertRaises(frappe.PermissionError):
				people.set_access(USERS["outsider"][0], "user")

	def test_it_is_off_unless_set_and_never_on_the_platforms_own_site(self):
		conf = dict(frappe.local.conf)
		conf.pop(access.SWITCH, None)
		with patch.object(frappe.local, "conf", frappe._dict(conf)):
			self.assertFalse(access.is_on())
		with patch.dict(frappe.local.conf, {"primeos_platform": 1}):
			self.assertFalse(access.is_on())

	def test_without_access_everything_is_refused(self):
		for who in ("outsider", "owner"):
			self.as_(who)
			self.assertEqual(api.context(), {"on": False})
			self.refused_everywhere()

	def test_the_owner_gives_and_takes_access(self):
		person = USERS["outsider"][0]
		self.as_("user")
		with self.assertRaises(frappe.PermissionError):
			people.set_access(person, "manager")
		self.as_("owner")
		people.set_access(person, "manager")
		self.assertEqual(people.access_list()["levels"][person], "manager")
		self.as_("outsider")
		self.assertTrue(api.context()["on"])
		self.as_("owner")
		people.set_access(person, "none")
		self.assertNotIn(person, people.access_list()["levels"])
		# their other work is left as it was
		self.assertIn("Sales Manager", frappe.get_roles(person))
		self.as_("outsider")
		with self.assertRaises(frappe.PermissionError):
			reports.chart(ONE)
		self.as_("owner")
		for nobody in ("Guest", "Administrator", "nobody@primeerp.test"):
			with self.assertRaises(frappe.ValidationError):
				people.set_access(nobody, "user")

	def test_a_person_of_one_company_cannot_read_anothers(self):
		theirs = self.journal("Cash - ADK2", "Sales - ADK2", 9_999, company=TWO)
		self.as_("limited")
		self.assertEqual([c["name"] for c in api.context()["companies"]], [ONE])
		for call in (
			lambda: reports.general_ledger(TWO), lambda: reports.trial_balance(TWO), lambda: reports.balance_sheet(TWO),
			lambda: reports.profit_and_loss(TWO), lambda: reports.cash_flow(TWO), lambda: reports.chart(TWO),
			lambda: reports.ageing(TWO, "Customer"), lambda: api.overview(TWO), lambda: health.health(TWO),
			lambda: entries.payments(TWO), lambda: entries.journals(TWO), lambda: entries.petty_cash(TWO),
			lambda: entries.entry("Journal Entry", theirs), lambda: entries.cancel_entry("Journal Entry", theirs),
			lambda: entries.journal_draft(theirs), lambda: reports.general_ledger(ONE, account="Cash - ADK2"),
			lambda: self.journal("Cash - ADK2", "Sales - ADK2", 5, company=TWO), lambda: setup.assets(TWO),
			lambda: self.journal("Cash - ADK2", self.sales, 5), lambda: setup.tax_rates(TWO),
		):
			with self.assertRaises(frappe.PermissionError):
				call()
		# "all companies" is theirs only
		self.assertEqual(api.overview()["companies"], [ONE])
		self.assertNotIn(theirs, [r.name for r in entries.journals(from_date=START)["rows"]])

	def test_the_test_companies_are_never_among_the_books(self):
		self.assertFalse([c for c in access.companies() if c.startswith("_Test")])
		tests = frappe.get_all("Company", filters={"name": ["like", "_Test%"]}, limit=1, pluck="name")
		for name in [*tests, "No Such Company"]:
			with self.assertRaises(frappe.PermissionError):
				reports.chart(name)

	# ---- the figures ------------------------------------------------------------------------

	def test_the_trial_balance_balances_and_is_the_ledger(self):
		self.some_books()
		tb = reports.trial_balance(ONE, START, TODAY)
		self.assertTrue(tb["balanced"])
		self.assertEqual(tb["total"]["closing_debit"], tb["total"]["closing_credit"])
		self.assertGreater(tb["total"]["closing_debit"], 0)
		for r in tb["rows"]:
			if not r["group"]:
				self.assertAlmostEqual(
					r["closing_debit"] - r["closing_credit"], flt(get_balance_on(r["account"], TODAY)), 2, r["account"]
				)
		cash = next(r for r in tb["rows"] if r["account"] == self.cash)
		self.assertEqual(cash["closing_debit"], 454_999.45)

	def test_statements_agree_with_each_other_and_the_front_page(self):
		self.some_books()
		pl, bs = reports.profit_and_loss(ONE, START, TODAY), reports.balance_sheet(ONE, TODAY)
		self.assertEqual(pl["summary"], {"income": 200_000, "expense": 75_000.55, "profit": 124_999.45})
		self.assertTrue(bs["balanced"])
		self.assertEqual(bs["summary"]["profit"], pl["summary"]["profit"])
		self.assertEqual(len(pl["periods"]), 1)
		rent = next(r for r in pl["rows"] if r["account"] == self.rent)
		self.assertEqual(rent["values"][pl["periods"][0]["key"]], 75_000.55)

		front = api.overview(ONE, START, TODAY)
		self.assertEqual(front["period"], {k: pl["summary"][k] for k in ("income", "expense", "profit")})
		cf = reports.cash_flow(ONE, START, TODAY)
		self.assertEqual(cf["summary"]["closing"], front["cash"]["cash"] + front["cash"]["bank"])
		self.assertEqual(cf["summary"], {"opening": 0, "change": 574_999.45, "closing": 574_999.45})
		self.assertEqual((front["receivable"]["total"], front["receivable"]["late"]), (80_000, 80_000))
		self.assertEqual(front["payable"]["total"], 30_000)
		self.assertEqual(sum(m["income"] for m in front["trend"]), 200_000)

		by_month = reports.profit_and_loss(ONE, START, TODAY, "month")
		self.assertEqual(by_month["summary"], pl["summary"])
		total = next(r for r in by_month["rows"] if r["account"] == self.rent)["values"]
		self.assertAlmostEqual(sum(v for k, v in total.items() if k != "total"), total["total"], 2)

	def test_more_than_a_year_at_once(self):
		self.some_books()
		# into the year that is there: the next one early in a year, else the one before
		span = (START, add_days(START, 400)) if getdate(TODAY) != REAL else (add_days(START, -365), TODAY)
		pl = reports.profit_and_loss(ONE, *span)
		self.assertGreater(len(pl["periods"]), 1)
		self.assertEqual(pl["summary"], {"income": 200_000, "expense": 75_000.55, "profit": 124_999.45})
		cf = reports.cash_flow(ONE, *span)
		self.assertEqual(cf["summary"], {"opening": 0, "change": 574_999.45, "closing": 574_999.45})

	def test_the_chart_holds_what_erpnext_says(self):
		self.some_books()
		chart = {r.name: r for r in reports.chart(ONE)["rows"]}
		for name, r in chart.items():
			sign = 1 if r.root_type in ("Asset", "Expense") else -1
			self.assertAlmostEqual(r.balance, flt(sign * get_balance_on(name, TODAY, ignore_account_permission=True)), 2, name)
		self.assertEqual(chart["Application of Funds (Assets) - ADK1"].indent, 0)
		self.assertTrue([y for y in reports.years() if y["start"] <= getdate(TODAY) <= y["end"]])
		self.assertIn(self.bank, [a.name for a in reports.accounts(ONE, "Bank,Cash")])
		self.assertEqual({a.root_type for a in reports.accounts(ONE, roots="Expense")}, {"Expense"})
		self.assertGreater(chart[self.cash].indent, 1)

	def test_the_ledger_opens_runs_and_closes(self):
		self.some_books()
		gl = reports.general_ledger(ONE, add_days(START, 1), TODAY, account=self.cash)
		self.assertEqual((gl["opening"], gl["closing"]), (500_000, 454_999.45))
		self.assertEqual([r["balance"] for r in gl["rows"]], [454_999.45])
		everything = reports.general_ledger(ONE, START, TODAY)
		self.assertIsNone(everything["opening"])
		self.assertEqual(everything["total"]["debit"], everything["total"]["credit"])
		cash = reports.general_ledger(ONE, START, TODAY, cash=1)
		self.assertEqual(cash["closing"], 574_999.45)
		# a heading stands for everything under it
		under = reports.general_ledger(ONE, START, TODAY, account=json.dumps(["Direct Income - ADK1"]))
		self.assertEqual(under["closing"], -200_000)

	def test_ageing_by_how_late(self):
		self.invoice(80_000, 50, 40)
		self.invoice(10_000, 0, -10)
		self.invoice(5_000, 10, 5)
		out = reports.ageing(ONE, "Customer")
		row = out["rows"][0]
		self.assertEqual((row["not_due"], row["b1"], row["b2"], row["late"], row["outstanding"]), (10_000, 5_000, 80_000, 85_000, 95_000))
		self.assertEqual(out["total"]["outstanding"], flt(get_balance_on(party_type="Customer", party=self.customer, company=ONE)))
		items = reports.open_items(ONE, "Customer", self.customer)
		self.assertEqual((len(items["rows"]), items["outstanding"]), (3, 95_000))
		said = reports.party_statement(ONE, "Customer", self.customer, add_days(TODAY, -20), TODAY)
		self.assertEqual((said["opening"], said["closing"]), (80_000, 95_000))

		self.invoice(30_000, 60, 45, buying=True)
		self.assertEqual(reports.party_statement(ONE, "Supplier", self.supplier, START, TODAY)["closing"], 30_000)
		self.assertEqual(reports.ageing(ONE, "Supplier")["total"]["b2"], 30_000)

	# ---- entries ----------------------------------------------------------------------------

	def test_a_draft_counts_for_nothing_until_it_is_posted(self):
		name = self.journal(self.cash, self.sales, 1_000, post=0)
		self.assertEqual(reports.profit_and_loss(ONE, START, TODAY)["summary"]["income"], 0)
		seen = entries.entry("Journal Entry", name)
		self.assertEqual((seen["status"], len(seen["lines"]), seen["can"]["edit"]), ("Draft", 2, True))
		again = entries.save_journal(
			ONE, [{"account": self.cash, "debit": 1_500}, {"account": self.sales, "credit": 1_500}], name=name,
			modified=entries.journal_draft(name)["modified"],
		)
		self.assertEqual(again["voucher_no"], name)
		with self.assertRaises(frappe.ValidationError):
			entries.save_journal(ONE, [], name=name, modified="2020-01-01 00:00:00")
		entries.submit_entry("Journal Entry", name)
		self.assertEqual(reports.profit_and_loss(ONE, START, TODAY)["summary"]["income"], 1_500)

	def test_a_cancelled_entry_leaves_every_figure(self):
		self.some_books()
		before = reports.trial_balance(ONE, START, TODAY)["total"]
		name = self.journal(self.rent, self.bank, 7_000)
		self.assertNotEqual(reports.trial_balance(ONE, START, TODAY)["total"], before)
		entries.cancel_entry("Journal Entry", name)
		self.assertEqual(reports.trial_balance(ONE, START, TODAY)["total"], before)
		self.assertNotIn(name, [r["voucher_no"] for r in reports.general_ledger(ONE, START, TODAY)["rows"]])
		self.assertNotIn(name, [r.name for r in entries.journals(ONE, START)["rows"]])
		self.assertEqual([r.name for r in entries.journals(ONE, START, status="Cancelled")["rows"]], [name])
		self.assertEqual(entries.entry("Journal Entry", name)["status"], "Cancelled")

	def test_journals_that_do_not_add_up_are_refused(self):
		for lines in (
			[{"account": self.cash, "debit": 100}, {"account": self.sales, "credit": 90}],
			[{"account": self.cash, "debit": 100}],
			[{"account": self.cash, "debit": 100, "credit": 100}, {"account": self.sales, "credit": 0}],
			[{"account": self.cash, "debit": -5}, {"account": self.sales, "credit": -5}],
			[{"account": "Debtors - ADK1", "debit": 100}, {"account": self.sales, "credit": 100}],
			[{"account": "Direct Income - ADK1", "credit": 100}, {"account": self.cash, "debit": 100}],
		):
			with self.assertRaises(frappe.ValidationError):
				entries.save_journal(ONE, lines, post=1)
		with self.assertRaises(frappe.ValidationError):
			self.journal(self.cash, self.sales, 10, add_days(TODAY, 1))

	def test_a_closed_period_stays_closed(self):
		frappe.set_user("Administrator")
		frappe.db.set_single_value("Accounts Settings", {
			"acc_frozen_upto": add_days(TODAY, -2), "frozen_accounts_modifier": "System Manager"})
		self.as_("user")
		with self.assertRaises(frappe.ValidationError):
			self.journal(self.cash, self.sales, 10, add_days(TODAY, -5))
		self.journal(self.cash, self.sales, 10, TODAY)

	# ---- payments ---------------------------------------------------------------------------

	def test_a_payment_settles_the_oldest_bill(self):
		old, new = self.invoice(80_000, 50, 40), self.invoice(20_000)
		found = entries.party_open(ONE, "Customer", self.customer)
		self.assertEqual([r["voucher_no"] for r in found["rows"]], [old, new])
		with self.assertRaises(frappe.ValidationError):  # a bank wants the slip number
			entries.record_payment(ONE, "Receive", 90_000, self.bank, "Customer", self.customer)
		settles = [{**found["rows"][0], "amount": 80_000}, {**found["rows"][1], "amount": 5_000}]
		with self.assertRaises(frappe.ValidationError):  # more settled than was paid
			entries.record_payment(ONE, "Receive", 50_000, self.cash, "Customer", self.customer, settles=settles)
		got = entries.record_payment(
			ONE, "Receive", 90_000, self.bank, "Customer", self.customer, reference_no="SLIP 1", settles=settles
		)
		self.assertEqual(frappe.db.get_value("Sales Invoice", old, "outstanding_amount"), 0)
		self.assertEqual(frappe.db.get_value("Sales Invoice", new, "outstanding_amount"), 15_000)
		self.assertEqual(entries.payments(ONE)["received"], 90_000)
		aged = reports.ageing(ONE, "Customer")["total"]
		self.assertEqual((aged["outstanding"], aged["advance"]), (10_000, 5_000))
		facts = entries.entry("Payment Entry", got["voucher_no"])["facts"]
		self.assertIn(old, [f.get("voucher_no") for f in facts])
		entries.cancel_entry("Payment Entry", got["voucher_no"])
		self.assertEqual(frappe.db.get_value("Sales Invoice", old, "outstanding_amount"), 80_000)
		self.assertEqual(entries.payments(ONE)["received"], 0)

	def test_a_refund_settles_no_bill(self):
		bill = self.invoice(80_000)
		self.assertEqual(entries.party_open(ONE, "Customer", self.customer, "Pay")["rows"], [])
		row = {**entries.party_open(ONE, "Customer", self.customer, "Receive")["rows"][0], "amount": 10_000}
		with self.assertRaises(frappe.ValidationError):
			entries.record_payment(ONE, "Pay", 10_000, self.cash, "Customer", self.customer, settles=[row])
		entries.record_payment(ONE, "Pay", 10_000, self.cash, "Customer", self.customer)
		self.assertEqual(frappe.db.get_value("Sales Invoice", bill, "outstanding_amount"), 80_000)

	def test_a_draft_tied_to_something_else_is_not_changed_here(self):
		lines = [{"account": self.rent, "debit": 100}, {"account": self.cash, "credit": 100}]
		draft = entries.save_journal(ONE, lines)["voucher_no"]
		self.assertTrue(entries.entry("Journal Entry", draft)["can"]["edit"])
		row = frappe.get_doc("Journal Entry", draft).accounts[0].name
		frappe.db.set_value("Journal Entry Account", row, "is_advance", "Yes")
		self.assertFalse(entries.entry("Journal Entry", draft)["can"]["edit"])
		with self.assertRaises(frappe.ValidationError):
			entries.save_journal(ONE, lines, name=draft)

	def test_money_paid_and_money_moved(self):
		self.journal(self.cash, "Capital Stock - ADK1", 100_000)
		bill = self.invoice(30_000, buying=True)
		entries.record_payment(ONE, "Pay", 30_000, self.cash, "Supplier", self.supplier,
			settles=[{"voucher_type": "Purchase Invoice", "voucher_no": bill, "amount": 30_000}])
		self.assertEqual(frappe.db.get_value("Purchase Invoice", bill, "outstanding_amount"), 0)
		entries.record_payment(ONE, "Internal Transfer", 40_000, self.cash, to_account=self.bank, reference_no="DEP 1")
		got = entries.payments(ONE)
		self.assertEqual((got["received"], got["paid"], got["moved"]), (0, 30_000, 40_000))
		held = {a.account: a.balance for a in api.cash_and_bank([ONE])}
		self.assertEqual((held[self.cash], held[self.bank]), (30_000, 40_000))
		with self.assertRaises(frappe.PermissionError):
			entries.record_payment(ONE, "Internal Transfer", 1, self.cash, to_account="Cash - ADK2")

	def test_a_payment_from_collections_is_here_once(self):
		frappe.set_user("Administrator")
		project = frappe.get_doc({"doctype": "Project", "project_name": "Accounts Desk Check", "company": ONE}).insert()
		kind = frappe.get_doc({"doctype": "Unit Type", "type_name": "Accounts Desk Check", "project": project.name,
			"kind": "Apartment", "size_sqft": 600, "unit_count": 1}).insert()
		unit = frappe.get_doc({"doctype": "Property Unit", "unit_code": "ADK-1", "project": project.name, "company": ONE,
			"unit_type": kind.name, "list_price": 1_000_000}).insert()
		plan = frappe.get_doc({"doctype": "Sale Payment Plan", "customer": self.customer, "property_unit": unit.name,
			"company": ONE, "total_price": 1_000_000, "anchor_date": TODAY, "installments": [
				{"installment_no": 1, "period_label": "On signing", "percent_of_price": 100,
					"due_date_basis": "Calendar Month from Agreement Date"}]}).insert()
		mode = frappe.get_doc({"doctype": "Mode of Payment", "mode_of_payment": "Accounts Desk Cash", "type": "Cash",
			"enabled": 1, "accounts": [{"company": ONE, "default_account": self.cash}]}).insert().name
		name = receive_payment(plan.name, plan.installments[0].name, 250_000, mode)["payment_entry"]
		self.as_("user")
		got = entries.payments(ONE)
		self.assertEqual([(r.name, r.plan) for r in got["rows"]], [(name, plan.name)])
		self.assertEqual(got["received"], 250_000)
		self.assertEqual(api.overview(ONE)["cash"]["cash"], 250_000)
		self.assertEqual([r["debit"] for r in reports.general_ledger(ONE, TODAY, TODAY, account=self.cash)["rows"]], [250_000])
		self.assertEqual(entries.entry("Payment Entry", name)["source"]["plan"], plan.name)
		# the form for a new payment points this customer's money back to Collections
		self.assertEqual(entries.party_open(ONE, "Customer", self.customer)["plans"], [plan.name])

	# ---- petty cash, bank, set-up, health ---------------------------------------------------

	def test_petty_cash_spent_and_counted(self):
		self.journal(self.cash, "Capital Stock - ADK1", 10_000)
		entries.spend(ONE, self.cash, self.rent, 2_500, "Water bottles")
		self.assertEqual(entries.petty_cash(ONE)["accounts"][0].balance, 7_500)
		with self.assertRaises(frappe.ValidationError):
			entries.spend(ONE, self.cash, self.sales, 10, "Not an expense")
		self.assertEqual(entries.count_cash(ONE, self.cash, 7_400)["voucher_no"], None)
		self.assertEqual(entries.petty_cash(ONE)["accounts"][0].balance, 7_500)
		got = entries.count_cash(ONE, self.cash, 7_400, "<b>short</b>", self.rent)
		self.assertEqual(got["difference"], -100)
		box = entries.petty_cash(ONE)["accounts"][0]
		self.assertEqual((box.balance, len(box.counts)), (7_400, 2))
		self.assertNotIn("<b>", box.counts[0].content)

	# ---- receipts ---------------------------------------------------------------------------

	def photo(self, name, doctype="Journal Entry"):
		return frappe.get_doc({"doctype": "File", "file_name": "receipt.txt", "content": frappe.generate_hash(), "is_private": 1,
			"attached_to_doctype": doctype, "attached_to_name": name}).insert().name

	def test_a_receipt_stays_with_the_expense(self):
		self.journal(self.cash, "Capital Stock - ADK1", 10_000)
		name = entries.spend(ONE, self.cash, self.rent, 2_500, "Water bottles")["voucher_no"]
		missing = lambda: [r["voucher_no"] for r in health.health(ONE)["checks"][-1]["rows"]]  # noqa: E731
		self.assertEqual(missing(), [name])
		self.assertEqual(entries.entry("Journal Entry", name)["can"]["attach"], True)
		photo = self.photo(name)
		self.assertEqual(missing(), [])
		opened = entries.entry("Journal Entry", name)["files"]
		self.assertEqual([(f.name, f.can_remove) for f in opened], [(photo, False)])
		self.assertEqual({r["voucher_no"]: r["files"] for r in reports.general_ledger(ONE, TODAY, TODAY, self.cash)["rows"]}[name], 1)
		self.assertEqual({r.name: r.files for r in entries.journals(ONE, TODAY, TODAY)["rows"]}[name], 1)
		# posted: the person who added it may not take it off, someone with full access may
		with self.assertRaises(frappe.PermissionError):
			receipts.remove_file(photo)
		# nor by any other door
		from frappe.desk.form.utils import remove_attach
		with patch.dict(frappe.local.form_dict, {"fid": photo}), self.assertRaises(frappe.PermissionError):
			remove_attach()
		self.assertTrue(frappe.get_doc("File", photo).exists_on_disk())
		moved = frappe.get_doc("File", photo)
		moved.attached_to_name = self.journal(self.rent, self.cash, 5, post=0)
		with self.assertRaises(frappe.PermissionError):
			moved.save()
		self.as_("outsider")
		with self.assertRaises(frappe.PermissionError):
			receipts.remove_file(photo)
		self.as_("manager")
		receipts.remove_file(photo)
		self.assertFalse(frappe.db.exists("File", photo))

	def test_a_drafts_receipt_is_its_owners(self):
		draft = self.journal(self.rent, self.cash, 5, post=0)
		photo = self.photo(draft)
		self.as_("colleague")
		with self.assertRaises(frappe.PermissionError):
			receipts.remove_file(photo)
		self.as_("user")
		receipts.remove_file(photo)
		self.assertEqual(entries.entry("Journal Entry", draft)["files"], [])

	def test_another_companys_receipt_and_other_files_are_refused(self):
		name = entries.save_journal(TWO, [{"account": "Cash - ADK2", "debit": 5}, {"account": "Sales - ADK2", "credit": 5}])["voucher_no"]
		photo = self.photo(name)
		self.as_("limited")
		with self.assertRaises(frappe.PermissionError):
			receipts.remove_file(photo)
		self.as_("manager")
		loose = frappe.get_doc({"doctype": "File", "file_name": "loose.txt", "content": "x", "is_private": 1}).insert().name
		with self.assertRaises(frappe.PermissionError):
			receipts.remove_file(loose)

	# ---- budgets ----------------------------------------------------------------------------

	def year(self):
		return budgets.year_of(TODAY, ONE).name

	def test_a_budget_is_set_changed_and_taken_away(self):
		self.some_books()
		with self.assertRaises(frappe.PermissionError):
			budgets.set_budget(ONE, self.year(), self.rent, 100_000)
		self.as_("manager")
		first = budgets.set_budget(ONE, self.year(), self.rent, 100_000)["budget"]
		self.as_("user")  # everyone in Accounts sees how it stands
		got = budgets.budgets(ONE)
		# a journal of 45,000.55 and a supplier's bill of 30,000
		self.assertEqual([(r.account, r.amount, r.spent, r.left, r.on) for r in got["rows"]],
			[(self.rent, 100_000, 75_000.55, 24_999.45, "")])
		self.assertEqual(got["unplanned"], [])
		self.as_("manager")
		with self.assertRaises(frappe.ValidationError):  # only one for each account
			budgets.set_budget(ONE, self.year(), self.rent, 5)
		second = budgets.set_budget(ONE, self.year(), self.rent, 90_000, action="Stop", budget=first)["budget"]
		self.assertEqual(frappe.db.get_value("Budget", second, "amended_from"), first)
		with self.assertRaises(frappe.ValidationError):  # the one opened before is out of date
			budgets.set_budget(ONE, self.year(), self.rent, 80_000, budget=first)
		budgets.set_budget(ONE, self.year(), self.rent, 0, budget=second)
		got = budgets.budgets(ONE)
		self.assertEqual((got["rows"], [r["account"] for r in got["unplanned"]]), ([], [self.rent]))
		for account, amount in ((self.sales, 10), (self.rent, -1), (self.rent, 0), ("Indirect Expenses - ADK1", 10)):
			with self.assertRaises(frappe.ValidationError):
				budgets.set_budget(ONE, self.year(), account, amount)

	def test_a_budget_warns_or_stops(self):
		self.journal(self.cash, "Capital Stock - ADK1", 10_000)
		self.as_("manager")
		name = budgets.set_budget(ONE, self.year(), self.rent, 1_000)["budget"]
		self.as_("user")
		self.assertEqual(entries.spend(ONE, self.cash, self.rent, 900, "Rent")["warnings"], [])
		said = entries.spend(ONE, self.cash, self.rent, 200, "Rent")["warnings"]
		self.assertEqual(len(said), 1)
		self.assertIn("Office Rent is over its budget", said[0])
		self.assertIn("budgets", [a["section"] for a in api.overview(ONE)["attention"]])
		self.as_("manager")
		budgets.set_budget(ONE, self.year(), self.rent, 1_200, action="Stop", budget=name)
		self.as_("user")
		with self.assertRaisesRegex(budgets.OverLimit, "Office Rent has a limit of"):
			entries.spend(ONE, self.cash, self.rent, 200, "Rent")

	# ---- money in other currencies ----------------------------------------------------------

	def dollar(self, name, kind, parent):
		who = frappe.session.user
		frappe.set_user("Administrator")
		account = frappe.get_doc({"doctype": "Account", "account_name": name, "company": ONE, "account_type": kind,
			"account_currency": "USD", "parent_account": parent}).insert().name
		frappe.set_user(who)
		return account

	def in_ledger(self, no):
		return {r.account: (r.own, r.base) for r in frappe.db.sql(
			"""select account, sum(debit_in_account_currency - credit_in_account_currency) own, sum(debit - credit) base
			from `tabGL Entry` where voucher_no = %s and is_cancelled = 0 group by account""", no, as_dict=True)}

	def test_dollars_received_against_a_rupee_bill(self):
		bank, bill = self.dollar("Dollar Account", "Bank", "Bank Accounts - ADK1"), self.invoice(302_500)
		pay = lambda **more: entries.record_payment(  # noqa: E731
			ONE, "Receive", 1_000, bank, "Customer", self.customer, reference_no="TT 1",
			settles=[{"voucher_type": "Sales Invoice", "voucher_no": bill, "amount": 302_500}], **more)["voucher_no"]
		with self.assertRaisesRegex(frappe.ValidationError, "Give the amount in LKR as well"):
			pay()
		with self.assertRaisesRegex(frappe.ValidationError, "add up to more"):
			pay(other_amount=302_499)
		no = pay(other_amount=302_500)
		self.assertEqual(self.in_ledger(no), {bank: (1_000, 302_500), "Debtors - ADK1": (-302_500, -302_500)})
		self.assertEqual(frappe.db.get_value("Sales Invoice", bill, "outstanding_amount"), 0)
		row = next(r for r in entries.payments(ONE, TODAY, TODAY)["rows"] if r.name == no)
		self.assertEqual((row.amount, row.foreign), (302_500, {"amount": 1_000, "currency": "USD"}))
		facts = {f["label"]: f for f in entries.entry("Payment Entry", no)["facts"]}
		self.assertEqual((facts["In USD"]["money"], facts["In USD"]["text"]), (1_000, "1 USD = 302.5 LKR"))
		self.assertIsNone(facts["Settles"]["currency"])
		held = next(a for a in api.cash_and_bank([ONE]) if a.account == bank)
		self.assertEqual((held.currency, held.own, held.balance), ("USD", 1_000, 302_500))

	def test_a_dollar_bill_paid_when_the_rate_has_moved(self):
		bank = self.dollar("Dollar Account", "Bank", "Bank Accounts - ADK1")
		owed = self.dollar("Dollar Creditors", "Payable", "Accounts Payable - ADK1")
		frappe.set_user("Administrator")
		abroad = frappe.get_doc({"doctype": "Supplier", "supplier_name": "Accounts Desk Abroad", "default_currency": "USD",
			"supplier_group": frappe.db.get_value("Supplier", self.supplier, "supplier_group"),
			"accounts": [{"company": ONE, "account": owed}]}).insert().name
		bill = frappe.get_doc({"doctype": "Purchase Invoice", "company": ONE, "supplier": abroad, "currency": "USD",
			"conversion_rate": 300, "credit_to": owed, "bill_no": "A1", "set_posting_time": 1, "posting_date": TODAY, "due_date": TODAY,
			"items": [{"item_code": self.item, "qty": 1, "rate": 500, "cost_center": "Main - ADK1", "expense_account": self.rent}]})
		bill.insert()
		bill.submit()
		self.as_("user")
		opened = entries.party_open(ONE, "Supplier", abroad, "Pay")
		self.assertEqual((opened["currency"], opened["rows"][0]["outstanding"]), ("USD", 500))
		pay = lambda **more: entries.record_payment(  # noqa: E731
			ONE, "Pay", 500, bank, "Supplier", abroad, reference_no="TT 2",
			settles=[{"voucher_type": "Purchase Invoice", "voucher_no": bill.name, "amount": 500}], **more)["voucher_no"]
		with self.assertRaisesRegex(frappe.ValidationError, "Give the rate"):
			pay()
		no = pay(rate=310)
		self.assertEqual(self.in_ledger(no), {bank: (-500, -155_000), owed: (500, 155_000)})
		# the 5,000 rupees the rate cost are in the books, and nothing is left owing in either money
		left = frappe.db.sql("""select sum(debit - credit), sum(debit_in_account_currency - credit_in_account_currency)
			from `tabGL Entry` where account = %s and is_cancelled = 0""", owed)[0]
		self.assertEqual([flt(x, 2) for x in left], [0, 0])
		lost = frappe.get_cached_value("Company", ONE, "exchange_gain_loss_account")
		self.assertEqual(frappe.db.sql("select sum(debit - credit) from `tabGL Entry` where account = %s and is_cancelled = 0", lost)[0][0], 5_000)
		facts = {f["label"]: f for f in entries.entry("Payment Entry", no)["facts"]}
		self.assertEqual(facts["Settles"]["currency"], "USD")

	def test_rupees_changed_into_dollars(self):
		bank = self.dollar("Dollar Account", "Bank", "Bank Accounts - ADK1")
		no = entries.record_payment(ONE, "Internal Transfer", 303_000, self.bank, to_account=bank, other_amount=1_000,
			reference_no="FX 1")["voucher_no"]
		self.assertEqual(self.in_ledger(no), {bank: (1_000, 303_000), self.bank: (-303_000, -303_000)})
		self.assertRaises(frappe.ValidationError, entries.two_sides, 5, "USD", "EUR", "LKR", 5, 5)

	def test_the_rate_of_the_day(self):
		frappe.set_user("Administrator")
		frappe.db.delete("Currency Exchange", {"from_currency": ["in", ["USD", "LKR"]], "to_currency": ["in", ["USD", "LKR"]]})
		for back, rate in ((5, 300), (0, 310)):
			frappe.get_doc({"doctype": "Currency Exchange", "from_currency": "USD", "to_currency": "LKR",
				"date": add_days(TODAY, -back), "exchange_rate": rate}).insert()
		self.as_("user")
		self.assertEqual(entries.day_rate(ONE, "USD")["rate"], 310)
		self.assertEqual(entries.day_rate(ONE, "USD", add_days(TODAY, -2)), {"rate": 300, "date": add_days(TODAY, -5)})
		self.assertIsNone(entries.day_rate(ONE, "USD", add_days(TODAY, -9)))
		self.as_("outsider")
		self.assertRaises(frappe.PermissionError, entries.day_rate, ONE, "USD")

	def test_a_dollar_box_is_counted_in_dollars(self):
		box = self.dollar("Dollar Box", "Cash", "Cash In Hand - ADK1")
		entries.record_payment(ONE, "Internal Transfer", 30_300, self.cash, to_account=box, other_amount=100)
		self.assertEqual(next(a.balance for a in entries.petty_cash(ONE)["accounts"] if a.account == box), 100)
		self.assertEqual(entries.count_cash(ONE, box, 90)["difference"], -10)

	def test_a_draft_for_a_project_can_be_gone_on_with(self):
		frappe.set_user("Administrator")
		project = frappe.get_doc({"doctype": "Project", "project_name": "Accounts Desk Draft Site", "company": ONE}).insert().name
		self.as_("user")
		lines = [{"account": self.rent, "debit": 40, "project": project}, {"account": self.cash, "credit": 40}]
		no = entries.save_journal(ONE, lines)["voucher_no"]
		self.assertTrue(entries.entry("Journal Entry", no)["can"]["edit"])
		entries.save_journal(ONE, entries.journal_draft(no)["lines"], name=no, post=1)
		self.assertEqual(frappe.db.get_value("GL Entry", {"voucher_no": no, "account": self.rent}, "project"), project)

	def test_a_limit_counts_every_branch_and_every_kind_of_document(self):
		self.journal(self.cash, "Capital Stock - ADK1", 10_000)
		frappe.set_user("Administrator")
		branch = frappe.get_doc({"doctype": "Cost Center", "cost_center_name": "Branch", "company": ONE,
			"parent_cost_center": budgets.top_centre(ONE)}).insert().name
		self.as_("manager")
		budgets.set_budget(ONE, self.year(), self.rent, 1_000, action="Stop")
		self.as_("user")
		entries.spend(ONE, self.cash, self.rent, 600, "Head office")
		lines = [{"account": self.rent, "debit": 600, "cost_center": branch}, {"account": self.cash, "credit": 600}]
		with self.assertRaises(budgets.OverLimit):
			entries.save_journal(ONE, lines, post=1)
		with self.assertRaises(budgets.OverLimit):  # a supplier's bill, from its own screen
			self.invoice(600, buying=True)

	def test_a_limit_already_passed_lets_a_cost_come_back(self):
		self.journal(self.cash, "Capital Stock - ADK1", 10_000)
		wrong = entries.spend(ONE, self.cash, self.rent, 200, "Entered twice")["voucher_no"]
		entries.spend(ONE, self.cash, self.rent, 5_000, "Rent")
		self.as_("manager")
		budgets.set_budget(ONE, self.year(), self.rent, 1_000, action="Stop")
		self.as_("user")
		entries.cancel_entry("Journal Entry", wrong)
		self.journal(self.cash, self.rent, 50)
		self.assertEqual(budgets.budgets(ONE)["rows"][0].spent, 4_950)

	def test_a_year_kept_for_another_company_is_not_ours(self):
		name = self.year()
		frappe.set_user("Administrator")
		doc = frappe.get_doc("Fiscal Year", name)
		doc.append("companies", {"company": TWO})
		doc.flags.ignore_validate = True
		doc.save()
		self.assertNotEqual((budgets.year_of(TODAY, ONE) or frappe._dict()).name, name)
		self.assertEqual(budgets.year_of(TODAY, TWO).name, name)

	def test_a_projects_budget_counts_only_the_project(self):
		self.journal(self.cash, "Capital Stock - ADK1", 10_000)
		frappe.set_user("Administrator")
		project = frappe.get_doc({"doctype": "Project", "project_name": "Accounts Desk Site", "company": ONE}).insert().name
		other = frappe.get_doc({"doctype": "Project", "project_name": "Accounts Desk Other Site", "company": TWO}).insert().name
		self.as_("manager")
		budgets.set_budget(ONE, self.year(), self.rent, 1_000)
		budgets.set_budget(ONE, self.year(), self.rent, 500, project=project)
		with self.assertRaises(frappe.ValidationError):
			budgets.set_budget(ONE, self.year(), self.rent, 500, project=other)
		self.as_("user")
		entries.spend(ONE, self.cash, self.rent, 300, "Rent")
		entries.spend(ONE, self.cash, self.rent, 100, "Site hut", project=project)
		with self.assertRaises(frappe.ValidationError):
			entries.spend(ONE, self.cash, self.rent, 100, "Site hut", project=other)
		self.assertEqual({r.on: r.spent for r in budgets.budgets(ONE)["rows"]}, {"": 400, "Accounts Desk Site": 100})
		# a copy of it is for the same project
		copied = entries.journal_draft(entries.journals(ONE, TODAY, TODAY)["rows"][0].name)["lines"]
		self.assertEqual({r["project"] for r in copied}, {project})
		entries.save_journal(ONE, copied, post=1)
		self.assertEqual({r.on: r.spent for r in budgets.budgets(ONE)["rows"]}["Accounts Desk Site"], 200)

	def test_a_budget_made_in_erpnext_keeps_its_other_accounts(self):
		self.as_("manager")
		salary = "Salary - ADK1"
		doc = frappe.get_doc({"doctype": "Budget", "company": ONE, "fiscal_year": self.year(), "budget_against": "Cost Center",
			"cost_center": budgets.top_centre(ONE), "accounts": [{"account": self.rent, "budget_amount": 10}, {"account": salary, "budget_amount": 20}]})
		doc.insert()
		doc.submit()
		budgets.set_budget(ONE, self.year(), self.rent, 15, budget=doc.name)
		self.assertEqual({r.account: r.amount for r in budgets.budgets(ONE)["rows"]}, {self.rent: 15, salary: 20})

	def bank_account(self):
		if not frappe.db.exists("Bank", "Accounts Desk Bank"):
			user = frappe.session.user
			frappe.set_user("Administrator")
			frappe.get_doc({"doctype": "Bank", "bank_name": "Accounts Desk Bank"}).insert()
			frappe.set_user(user)
		return bank.add_bank_account(ONE, self.bank, "Accounts Desk Bank", "Current")["name"]

	def test_a_statement_is_read_once_and_matched(self):
		account = self.bank_account()
		pay = entries.record_payment(ONE, "Receive", 12_500, self.bank, "Customer", self.customer, reference_no="S-77")
		day = getdate(TODAY).strftime("%d/%m/%Y")
		text = (
			"My Bank Ltd\nAccount,123\nDate,Particulars,Cheque No,Debit (LKR),Credit (LKR),Balance\n"
			f'{day},Deposit S-77,S-77,,"12,500.00","12,500.00"\n{day},Bank charges,,250.00,,"12,250.00"\n'
			f"{day},Bank charges,,250.00,,\"12,000.00\"\n99/99/2026,broken,,1,,\n,Total,,500,\"12,500\",\n"
		)
		read = bank.read_statement(account, text)
		self.assertEqual([r["amount"] for r in read["rows"]], [12_500, -250, -250])
		self.assertEqual((read["unread"], read["already"]), (1, 0))
		self.assertEqual(bank.add_statement(account, read["rows"]), {"added": 3, "already": 0})
		self.assertEqual(bank.add_statement(account, read["rows"]), {"added": 0, "already": 3})
		seen = bank.lines(account)
		self.assertEqual((seen["open"], seen["ledger"]), (3, 12_500))
		deposit = next(r for r in seen["rows"] if r.amount > 0)
		could = bank.matches(deposit.name)["rows"]
		self.assertEqual((could[0]["voucher_no"], could[0]["exact"]), (pay["voucher_no"], True))
		self.assertEqual(bank.match(deposit.name, [could[0]])["status"], "Reconciled")
		self.assertEqual(bank.unmatch(deposit.name)["status"], "Unreconciled")
		bank.match(deposit.name, [could[0]])
		for charge in [r for r in seen["rows"] if r.amount < 0]:
			self.assertEqual(bank.post_line(charge.name, "Miscellaneous Expenses - ADK1")["status"], "Reconciled")
		done = bank.lines(account)
		self.assertEqual((done["open"], done["done"], done["ledger"], done["expected"]), (0, 3, 12_000, 12_000))

	def test_reading_amounts_and_dates_as_banks_write_them(self):
		self.assertEqual(
			[bank._number(t) for t in ("1,234.50", "(1,234.50)", "-5", "LKR 12.00", "Rs. 1,000", "7.5 DR", "7.5 CR", "")],
			[1234.5, -1234.5, -5, 12, 1000, -7.5, 7.5, 0],
		)
		self.assertEqual(str(bank._date("03/04/2026", True)), "2026-04-03")
		self.assertEqual(str(bank._date("03/04/26", False)), "2026-03-04")
		self.assertEqual(str(bank._date("2026-04-03", False)), "2026-04-03")
		self.assertEqual(str(bank._date("3 Apr 2026", True)), "2026-04-03")
		read = {".50": 0.5, "-.75": -0.75, "Rs.50": 50, "Rs.1,000.50": 1000.5, "1234,50": 1234.5, "1.234,50": 1234.5,
			"1,234": 1234, "1,23,456.78": 123456.78, "1.234.567,8": 1234567.8, "1 234,5": 1234.5, "12.": 12}
		self.assertEqual({t: bank._number(t) for t in read}, read)
		for unclear in ("1.234", "1,234,50", "1.2.3", "none"):  # a wrong figure is worse than none
			self.assertRaises(ValueError, bank._number, unclear)
		# amounts without a sign, and a column that says which way they went, whatever it is called
		rows, problems = bank.parse(
			"Date,Details,Amount,Indicator\n01/02/2026,Rent,500.00,DR\n02/02/2026,Sale,900.00,Cr.\n03/02/2026,Odd,5.00,\n")
		self.assertEqual(([r["amount"] for r in rows], len(problems)), ([-500, 900], 1))
		rows, _problems = bank.parse("Date;Description;Amount\n01/02/2026;In;10\n02/02/2026;Out;-4.5\n")
		self.assertEqual([r["amount"] for r in rows], [10, -4.5])

	def test_accounts_and_taxes_are_kept_in_erpnext(self):
		made = setup.add_account(ONE, "Indirect Expenses - ADK1", "Tea and Coffee")["name"]
		self.assertEqual(frappe.db.get_value("Account", made, "root_type"), "Expense")
		name = setup.change_account(made, "Refreshments", disabled=1)["name"]
		self.assertEqual(frappe.db.get_value("Account", name, ["account_name", "disabled"]), ("Refreshments", 1))
		with self.assertRaises(frappe.PermissionError):
			setup.add_account(ONE, "Indirect Expenses - ADK2", "Somebody else's")
		dollars = setup.add_account(ONE, "Bank Accounts - ADK1", "Dollar account", account_type="Bank", currency="USD")["name"]
		self.assertEqual(frappe.db.get_value("Account", dollars, "account_currency"), "USD")
		self.assertNotEqual(frappe.db.get_value("Account", name, "account_currency"), "USD")
		for kind, currency in (("Tax", "USD"), ("Bank", "No such money")):
			with self.assertRaises(frappe.ValidationError):
				setup.add_account(ONE, "Bank Accounts - ADK1", "Not kept", account_type=kind, currency=currency)
		# the day to day role may see the rates; ERPNext lets only a manager change them
		head = setup.add_account(ONE, "Duties and Taxes - ADK1", "Output VAT", account_type="Tax")["name"]
		with self.assertRaises(frappe.PermissionError):
			setup.add_tax_rate(ONE, "Sales", "VAT 18%", 18, head)
		frappe.set_user("Administrator")
		for side in ("Sales", "Purchase"):
			made = setup.add_tax_rate(ONE, side, "VAT check 18%", 18, head)["name"]
			row = next(r for r in setup.tax_rates(ONE)["rows"] if r["name"] == made and r["side"] == side)
			self.assertEqual((row["taxes"][0]["rate"], row["taxes"][0]["account"]), (18, head))
			self.assertTrue(setup.use_tax_rate(side, made, 0)["disabled"])

	def test_an_asset_is_registered_and_written_off(self):
		frappe.set_user("Administrator")
		company = frappe.get_doc("Company", ONE)
		company.update({"accumulated_depreciation_account": "Accumulated Depreciation - ADK1",
			"depreciation_expense_account": "Depreciation - ADK1", "disposal_account": "Gain/Loss on Asset Disposal - ADK1",
			"depreciation_cost_center": "Main - ADK1"})
		company.save()
		frappe.get_doc({"doctype": "Asset Category", "asset_category_name": "Accounts Desk Plant", "accounts": [
			{"company_name": ONE, "fixed_asset_account": "Office Equipments - ADK1"}]}).insert()
		frappe.get_doc({"doctype": "Item", "item_code": "ACCOUNTS-DESK-LIFT", "item_group": frappe.db.get_value(
			"Item Group", {"is_group": 0}), "stock_uom": "Nos", "is_stock_item": 0, "is_fixed_asset": 1,
			"asset_category": "Accounts Desk Plant"}).insert()
		frappe.get_doc({"doctype": "Location", "location_name": "Accounts Desk Yard"}).insert()
		self.as_("user")
		name = setup.add_asset(ONE, "ACCOUNTS-DESK-LIFT", "Site lift", "Accounts Desk Yard", TODAY, 200_000)["name"]
		self.assertEqual((setup.assets(ONE)["rows"], len(setup.assets(ONE)["drafts"])), ([], 1))
		# ERPNext leaves putting an asset in its place to a manager
		self.assertFalse(setup.asset(name)["can"]["submit"])
		frappe.set_user("Administrator")
		people.set_access(USERS["user"][0], "manager")
		self.as_("user")
		self.assertTrue(setup.asset(name)["can"]["submit"])
		setup.post_asset(name)
		got = setup.assets(ONE)
		self.assertEqual(got["total"], {"cost": 200_000, "written_off": 0, "value": 200_000})
		self.assertTrue(setup.asset(name)["can"]["scrap"])
		voucher = setup.scrap(name)["voucher_no"]
		self.assertEqual(entries.entry("Journal Entry", voucher)["status"], "Posted")
		self.assertEqual(setup.assets(ONE)["total"]["value"], 0)

	def test_health_finds_what_is_wrong(self):
		self.some_books()
		state = lambda: {c["title"]: c["state"] for c in health.health(ONE)["checks"]}  # noqa: E731
		self.assertEqual(set(state().values()), {"good"})
		draft = self.journal(self.cash, self.sales, 5, post=0)
		self.assertEqual(state()["Drafts waiting to be posted"], "wait")
		entries.delete_draft("Journal Entry", draft)
		name = self.journal(self.cash, self.sales, 1_000)
		frappe.db.sql("update `tabGL Entry` set debit = debit + 10 where voucher_no = %s and debit > 0", name)
		wrong = health.health(ONE)
		self.assertEqual(wrong["wrong"], 2)
		self.assertIn(name, [r["voucher_no"] for c in wrong["checks"] for r in c["rows"]])
		self.assertFalse(reports.trial_balance(ONE, START, TODAY)["balanced"])
