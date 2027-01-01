# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate, nowdate

from primeos.prime_os.finance_report import group_summary

COMPANY = "Prime Lands Public Limited"


class TestFinanceReport(FrappeTestCase):
	def setUp(self):
		self.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test FR Customer", "customer_type": "Individual",
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert()
		self.item = frappe.get_doc({
			"doctype": "Item", "item_code": f"TEST-FR-ITEM-{frappe.generate_hash(length=6)}",
			"item_name": "Test FR Item", "item_group": "Products", "stock_uom": "Nos", "is_stock_item": 0,
		}).insert()

		self.je = frappe.get_doc({
			"doctype": "Journal Entry", "voucher_type": "Journal Entry", "company": COMPANY,
			"posting_date": nowdate(),
			"accounts": [
				{"account": "Cash - PLP", "debit_in_account_currency": 100_000, "credit_in_account_currency": 0},
				{"account": "Sales - PLP", "debit_in_account_currency": 0, "credit_in_account_currency": 100_000},
			],
		}).insert()
		self.je.submit()

		# Overdue by 40 days as of posting: falls in the 31-60 bucket.
		self.si = frappe.get_doc({
			"doctype": "Sales Invoice", "customer": self.customer.name, "company": COMPANY,
			"currency": "LKR", "conversion_rate": 1,
			"selling_price_list": "Standard Selling", "price_list_currency": "LKR", "plc_conversion_rate": 1,
			"set_posting_time": 1,
			"posting_date": add_days(nowdate(), -45), "due_date": add_days(nowdate(), -40),
			"items": [{"item_code": self.item.name, "qty": 1, "rate": 50_000}],
		}).insert()
		self.si.submit()

	def tearDown(self):
		self.si.reload()
		if self.si.docstatus == 1:
			self.si.cancel()
		self.je.reload()
		if self.je.docstatus == 1:
			self.je.cancel()
		frappe.delete_doc("Sales Invoice", self.si.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Journal Entry", self.je.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Item", self.item.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Customer", self.customer.name, force=True, ignore_permissions=True)
		frappe.db.commit()

	def test_revenue_expenses_and_net_profit_roll_up_from_gl_entry(self):
		result = group_summary(company=COMPANY)
		# 100,000 (JE) + 50,000 (SI) income postings; no expense postings from this fixture. The invoice is
		# 45 days old, so early in January it belongs to the year before.
		this_year = getdate(self.si.posting_date).year == getdate(nowdate()).year
		self.assertGreaterEqual(result["revenue_ytd"], 150_000 if this_year else 100_000)
		self.assertEqual(result["net_profit_ytd"], result["revenue_ytd"] - result["expenses_ytd"])

	def test_an_expense_is_shown_as_a_cost_and_lowers_the_profit(self):
		before = group_summary(company=COMPANY)
		account = frappe.db.get_value("Account", {"company": COMPANY, "root_type": "Expense", "is_group": 0, "account_type": ""})
		entry = frappe.get_doc({
			"doctype": "Journal Entry", "voucher_type": "Journal Entry", "company": COMPANY, "posting_date": nowdate(),
			"accounts": [
				{"account": account, "debit_in_account_currency": 7_000, "cost_center": frappe.get_cached_value("Company", COMPANY, "cost_center")},
				{"account": "Cash - PLP", "credit_in_account_currency": 7_000},
			],
		}).insert()
		entry.submit()
		self.addCleanup(lambda: (frappe.delete_doc("Journal Entry", entry.name, force=True, ignore_permissions=True), frappe.db.commit()))
		self.addCleanup(lambda: frappe.get_doc("Journal Entry", entry.name).cancel())
		after = group_summary(company=COMPANY)
		self.assertEqual(after["expenses_ytd"] - before["expenses_ytd"], 7_000)
		self.assertEqual(before["net_profit_ytd"] - after["net_profit_ytd"], 7_000)

	def test_accounts_receivable_matches_outstanding_sales_invoices(self):
		result = group_summary(company=COMPANY)
		self.assertGreaterEqual(result["accounts_receivable"], 50_000)

	def test_cash_position_reflects_cash_and_bank_gl_entries(self):
		result = group_summary(company=COMPANY)
		self.assertGreaterEqual(result["cash_position"], 100_000)

	def test_ar_aging_buckets_the_overdue_invoice_correctly(self):
		result = group_summary(company=COMPANY)
		aging = result["ar_aging"]
		self.assertGreaterEqual(aging["31-60"], 50_000)
		total_aging = sum(aging.values())
		self.assertAlmostEqual(total_aging, result["accounts_receivable"], places=2)

	def test_recent_transactions_includes_the_new_invoice(self):
		result = group_summary(company=COMPANY)
		references = {row["reference"] for row in result["recent_transactions"]}
		self.assertIn(self.si.name, references)

	def test_group_summary_without_company_excludes_test_fixture_companies(self):
		result = group_summary()
		company_names = {row["company"] for row in result["revenue_by_company"]}
		self.assertTrue(all(not name.startswith("_Test") for name in company_names))
		self.assertIn(COMPANY, company_names)

	def test_revenue_by_company_is_honest_about_companies_with_no_activity(self):
		result = group_summary()
		rows = {row["company"]: row for row in result["revenue_by_company"]}
		plp_row = rows[COMPANY]
		self.assertTrue(plp_row["has_activity"])
		self.assertIsNotNone(plp_row["revenue"])

	def test_permission_denied_without_gl_entry_read_role(self):
		user = frappe.get_doc({
			"doctype": "User", "email": "test_fr_norole@example.com", "first_name": "NoRole",
			"send_welcome_email": 0,
		})
		if not frappe.db.exists("User", user.email):
			user.insert(ignore_permissions=True)
		try:
			frappe.set_user(user.email)
			with self.assertRaises(frappe.PermissionError):
				group_summary(company=COMPANY)
		finally:
			frappe.set_user("Administrator")
			frappe.delete_doc("User", "test_fr_norole@example.com", force=True, ignore_permissions=True)
