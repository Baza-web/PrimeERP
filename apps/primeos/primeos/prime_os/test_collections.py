# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""Receiving a customer's payment against an instalment (primeos.prime_os.collections)."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, today

from primeos.prime_os.collections import can_receive, receive_payment
from primeos.prime_os.payment_plan_utils import installment_status

MARK = "Test COL "
MODE = "Test COL cash"
USERS = {
	"finance": ("test_col_finance@example.com", "Finance Officer"),
	"sales": ("test_col_sales@example.com", "Sales Executive"),
}


class TestCollections(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		for email, role in USERS.values():
			if not frappe.db.exists("User", email):
				frappe.get_doc({
					"doctype": "User", "email": email, "first_name": role, "send_welcome_email": 0,
					"roles": [{"role": role}],
				}).insert(ignore_permissions=True)

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		for email, _role in USERS.values():
			frappe.delete_doc("User", email, force=1, ignore_permissions=True)
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")
		self.company = frappe.get_all(
			"Company", filters={"name": ["not like", "_Test%"], "is_group": 0}, pluck="name", order_by="creation"
		)[0]
		self.project = frappe.get_all("Project", filters={"company": self.company}, limit=1)[0].name
		self.cash = frappe.get_all(
			"Account", filters={"account_type": "Cash", "company": self.company, "is_group": 0}, limit=1
		)[0].name
		# cash goes to the account set on the way of paying; a bank way with none falls back to
		# the company's default bank account, which this company may not have
		if not frappe.db.exists("Mode of Payment", MODE):
			frappe.get_doc({
				"doctype": "Mode of Payment", "mode_of_payment": MODE, "type": "Cash", "enabled": 1,
				"accounts": [{"company": self.company, "default_account": self.cash}],
			}).insert()
		if not frappe.db.exists("Mode of Payment", MODE + " bank"):
			frappe.get_doc({"doctype": "Mode of Payment", "mode_of_payment": MODE + " bank", "type": "Bank", "enabled": 1}).insert()
		self.customers = [self.customer(), self.customer()]
		self.unit_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": MARK + "Type", "project": self.project,
			"kind": "Apartment", "size_sqft": 600, "unit_count": 1,
		}).insert()
		self.unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": "TCOL-" + frappe.generate_hash(length=6), "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name, "list_price": 1_000_000,
		}).insert()
		self.plan = frappe.get_doc({
			"doctype": "Sale Payment Plan", "customer": self.customers[0], "property_unit": self.unit.name,
			"company": self.company, "total_price": 1_000_000, "anchor_date": today(),
			"installments": [
				{"installment_no": 1, "period_label": "On signing", "percent_of_price": 20,
				 "due_date_basis": "Calendar Month from Agreement Date"},
				{"installment_no": 2, "period_label": "Month 2", "percent_of_price": 80,
				 "due_date_basis": "Calendar Month from Agreement Date"},
			],
		}).insert()
		self.plan.resolve_due_dates()
		self.plan.reload()
		self.first, self.second = (row.name for row in self.plan.installments)

	def tearDown(self):
		frappe.set_user("Administrator")
		for customer in self.customers:
			for name in frappe.get_all("Payment Entry", filters={"party": customer}, pluck="name"):
				doc = frappe.get_doc("Payment Entry", name)
				if doc.docstatus == 1:
					doc.cancel()
				# the cancelled postings too, so the company's books are as they were
				for ledger in ("GL Entry", "Payment Ledger Entry"):
					frappe.db.delete(ledger, {"voucher_type": "Payment Entry", "voucher_no": name})
				frappe.delete_doc("Payment Entry", name, force=True, ignore_permissions=True)
		frappe.delete_doc("Sale Payment Plan", self.plan.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Property Unit", self.unit.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Unit Type", self.unit_type.name, force=True, ignore_permissions=True)
		for customer in self.customers:
			frappe.delete_doc("Customer", customer, force=True, ignore_permissions=True)
		for name in (MODE, MODE + " bank"):
			frappe.delete_doc("Mode of Payment", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("User Permission", filters={"user": USERS["finance"][0]}, pluck="name"):
			frappe.delete_doc("User Permission", name, force=True, ignore_permissions=True)
		if frappe.db.exists("Account", {"account_name": MARK + "bank", "company": self.company}):
			frappe.delete_doc(
				"Account", frappe.db.get_value("Account", {"account_name": MARK + "bank", "company": self.company}),
				force=True, ignore_permissions=True,
			)
		frappe.db.commit()

	def customer(self):
		return frappe.get_doc({
			"doctype": "Customer", "customer_name": MARK + frappe.generate_hash(length=8),
			"customer_type": "Individual",
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert().name

	def as_(self, who):
		frappe.set_user(USERS[who][0])

	def row(self, name):
		return frappe.get_doc("Payment Plan Installment Row", name)

	def receive(self, row, amount, **kwargs):
		return receive_payment(self.plan.name, row, amount, kwargs.pop("mode", MODE), **kwargs)

	def test_a_refusal_speaks_of_the_companys_own_money(self):
		self.as_("finance")
		with self.assertRaises(frappe.ValidationError) as stop:
			self.receive(self.first, 5_000_000)
		symbol = frappe.db.get_value("Currency", frappe.get_cached_value("Company", self.company, "default_currency"), "symbol")
		self.assertIn(symbol, str(stop.exception))

	def test_finance_receives_an_instalment_in_two_parts(self):
		self.as_("finance")
		self.assertTrue(can_receive())
		got = self.receive(self.first, 50_000)
		entry = frappe.get_doc("Payment Entry", got["payment_entry"])
		self.assertEqual((entry.docstatus, entry.party, entry.company), (1, self.customers[0], self.company))
		self.assertEqual((entry.paid_to, flt(entry.paid_amount)), (self.cash, 50_000))
		self.assertEqual((entry.prime_sale_payment_plan, entry.prime_installment_row), (self.plan.name, self.first))
		# the books moved with it: cash in, the customer's balance down
		ledger = frappe.get_all(
			"GL Entry", filters={"voucher_no": entry.name, "is_cancelled": 0}, fields=["account", "debit", "credit"]
		)
		self.assertEqual(sum(flt(g.debit) for g in ledger if g.account == self.cash), 50_000)
		self.assertEqual(sum(flt(g.credit) for g in ledger), 50_000)
		self.assertEqual(got["outstanding"], 150_000)
		self.assertEqual(installment_status(self.row(self.first)), "Partially Paid")

		self.receive(self.first, 150_000)
		row = self.row(self.first)
		self.assertEqual(flt(row.paid_amount), 200_000)
		self.assertEqual(installment_status(row), "Paid")
		self.assertEqual(flt(self.row(self.second).paid_amount), 0)

	def test_more_than_is_left_is_refused_and_nothing_is_posted(self):
		self.as_("finance")
		self.receive(self.first, 150_000)
		self.assertRaises(frappe.ValidationError, self.receive, self.first, 50_001)
		self.assertRaises(frappe.ValidationError, self.receive, self.first, 0)
		self.assertRaises(frappe.ValidationError, self.receive, self.first, 10, posting_date=add_days(today(), 1))
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.count("Payment Entry", {"party": self.customers[0]}), 1)
		self.assertEqual(flt(self.row(self.first).paid_amount), 150_000)

	def test_a_way_of_paying_with_no_account_says_so(self):
		frappe.set_user("Administrator")
		had = frappe.db.get_value("Company", self.company, "default_bank_account")
		frappe.db.set_value("Company", self.company, "default_bank_account", None)
		self.as_("finance")
		try:
			with self.assertRaises(frappe.ValidationError) as refused:
				self.receive(self.first, 1000, mode=MODE + " bank", reference_no="TT-1", reference_date=today())
			self.assertIn("no account", str(refused.exception))
		finally:
			frappe.db.set_value("Company", self.company, "default_bank_account", had)
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.count("Payment Entry", {"party": self.customers[0]}), 0)

	def test_sales_staff_cannot_receive_money(self):
		self.as_("sales")
		self.assertFalse(can_receive())
		self.assertRaises(frappe.PermissionError, self.receive, self.first, 1000)

	def test_finance_reads_the_plan_but_cannot_edit_it(self):
		self.as_("finance")
		doc = frappe.get_doc("Sale Payment Plan", self.plan.name)
		self.assertTrue(doc.has_permission("read"))
		self.assertFalse(doc.has_permission("write"))

	def test_a_cancelled_receipt_no_longer_counts(self):
		self.as_("finance")
		first = self.receive(self.first, 50_000)["payment_entry"]
		self.receive(self.first, 30_000)
		frappe.set_user("Administrator")
		frappe.get_doc("Payment Entry", first).cancel()
		row = self.row(self.first)
		self.assertEqual(flt(row.paid_amount), 30_000)
		self.assertNotEqual(row.linked_payment_entry, first)

	def entry(self, customer, amount=10_000):
		frappe.set_user("Administrator")
		doc = frappe.get_doc({
			"doctype": "Payment Entry", "payment_type": "Receive", "party_type": "Customer", "party": customer,
			"paid_amount": amount, "received_amount": amount, "company": self.company,
			"posting_date": today(), "paid_to": self.cash,
		}).insert()
		doc.submit()
		return doc.name

	def test_a_bank_receipt_needs_its_number(self):
		group = frappe.db.get_value("Account", {"company": self.company, "is_group": 1, "account_type": "Bank"})
		if not group:
			self.skipTest("this company's chart has no bank group")
		bank = frappe.get_doc({
			"doctype": "Account", "account_name": MARK + "bank", "parent_account": group, "company": self.company,
			"account_type": "Bank", "is_group": 0,
		}).insert().name
		mode = frappe.get_doc("Mode of Payment", MODE + " bank")
		mode.append("accounts", {"company": self.company, "default_account": bank})
		mode.save()
		self.as_("finance")
		self.assertRaises(frappe.ValidationError, self.receive, self.first, 1000, mode=MODE + " bank")
		got = self.receive(self.first, 1000, mode=MODE + " bank", reference_no="TT-1")
		entry = frappe.db.get_value(
			"Payment Entry", got["payment_entry"], ["paid_to", "reference_no", "reference_date", "remarks"], as_dict=True
		)
		self.assertEqual((entry.paid_to, entry.reference_no), (bank, "TT-1"))
		self.assertTrue(entry.reference_date)
		self.assertIn(self.plan.name, entry.remarks)

	def test_finance_does_not_get_the_general_right_to_make_payments(self):
		self.as_("finance")
		for ptype in ("create", "write", "submit", "cancel", "delete"):
			self.assertFalse(frappe.has_permission("Payment Entry", ptype), ptype)

	def test_a_user_kept_to_another_company_cannot_receive_here(self):
		other = frappe.get_all(
			"Company", filters={"name": ["not in", [self.company]], "is_group": 0}, pluck="name", order_by="creation"
		)[0]
		frappe.permissions.add_user_permission("Company", other, USERS["finance"][0])
		self.as_("finance")
		self.assertRaises(frappe.PermissionError, self.receive, self.first, 1000)
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.count("Payment Entry", {"party": self.customers[0]}), 0)

	def test_the_tie_to_an_instalment_cannot_be_forged(self):
		frappe.set_user("Administrator")
		# a payment entry saved with the tie, by hand or through the API, is refused
		forged = frappe.get_doc({
			"doctype": "Payment Entry", "payment_type": "Receive", "party_type": "Customer", "party": self.customers[1],
			"paid_amount": 199_000, "received_amount": 199_000, "company": self.company, "posting_date": today(),
			"paid_to": self.cash, "prime_sale_payment_plan": self.plan.name, "prime_installment_row": self.first,
		})
		self.assertRaises(frappe.ValidationError, forged.insert)
		# nor can it be added to a draft, or to a receipt already submitted
		theirs = frappe.get_doc("Payment Entry", self.entry(self.customers[1], 199_000))
		theirs.prime_sale_payment_plan, theirs.prime_installment_row = self.plan.name, self.first
		self.assertRaises(frappe.ValidationError, theirs.save)
		# and one tagged behind the system's back (somebody else's money) is still not counted
		frappe.db.set_value(
			"Payment Entry", theirs.name,
			{"prime_sale_payment_plan": self.plan.name, "prime_installment_row": self.first}, update_modified=False,
		)
		self.as_("finance")
		got = self.receive(self.first, 1000)
		self.assertEqual(got["paid_amount"], 1000)

	def test_an_amended_receipt_is_counted_and_capped(self):
		self.as_("finance")
		first = self.receive(self.first, 50_000)["payment_entry"]
		frappe.set_user("Administrator")
		old = frappe.get_doc("Payment Entry", first)
		old.cancel()

		def amended(amount):
			doc = frappe.copy_doc(old)
			doc.update({"amended_from": old.name, "docstatus": 0, "paid_amount": amount, "received_amount": amount})
			return doc

		self.assertEqual(
			(amended(1).prime_sale_payment_plan, amended(1).prime_installment_row), (self.plan.name, self.first)
		)
		too_much = amended(500_000)
		too_much.insert()
		# a refused submit is undone with the request; here that is done by hand
		frappe.db.savepoint("before_submit")
		self.assertRaises(frappe.ValidationError, too_much.submit)
		frappe.db.rollback(save_point="before_submit")
		self.assertEqual(flt(self.row(self.first).paid_amount), 0)
		frappe.delete_doc("Payment Entry", too_much.name, force=True)
		right = amended(120_000)
		right.insert()
		right.submit()
		self.assertEqual(flt(self.row(self.first).paid_amount), 120_000)

	def test_a_receipt_recorded_the_old_way_keeps_counting(self):
		from primeos.patches import tag_recorded_receipts

		old = self.entry(self.customers[0], 40_000)
		frappe.db.set_value(
			"Payment Plan Installment Row", self.first, {"linked_payment_entry": old, "paid_amount": 40_000}
		)
		tag_recorded_receipts.execute()
		self.assertEqual(frappe.db.get_value("Payment Entry", old, "prime_installment_row"), self.first)
		self.as_("finance")
		self.assertRaises(frappe.ValidationError, self.receive, self.first, 160_001)
		self.assertEqual(self.receive(self.first, 10_000)["paid_amount"], 50_000)

	def test_only_those_who_receive_money_tie_a_receipt_to_a_plan(self):
		ours = self.entry(self.customers[0])
		self.as_("sales")
		self.assertRaises(frappe.PermissionError, self.plan.record_payment, self.first, ours)
		frappe.set_user("Administrator")
		self.assertRaises(frappe.ValidationError, self.plan.record_payment, self.first, 1.0)
		self.assertEqual(flt(self.row(self.first).paid_amount), 0)

	def test_a_receipt_pays_one_instalment_of_its_own_customer(self):
		# somebody else's money cannot be recorded against this plan
		theirs = self.entry(self.customers[1])
		self.assertRaises(frappe.ValidationError, self.plan.record_payment, self.first, theirs)
		self.assertEqual(flt(self.row(self.first).paid_amount), 0)
		# and a receipt recorded once cannot be counted again on another instalment
		ours = self.entry(self.customers[0])
		self.plan.record_payment(self.first, ours)
		self.plan.reload()
		self.assertRaises(frappe.ValidationError, self.plan.record_payment, self.second, ours)
		self.assertEqual(flt(self.row(self.first).paid_amount), 10_000)
		self.assertEqual(flt(self.row(self.second).paid_amount), 0)
		# recording it twice against its own instalment does not double it
		self.plan.record_payment(self.first, ours)
		self.assertEqual(flt(self.row(self.first).paid_amount), 10_000)
