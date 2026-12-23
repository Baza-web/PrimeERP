# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_months, getdate, today

from primeos.prime_os.payment_plan_utils import installment_status


class TestSalePaymentPlan(FrappeTestCase):
	def setUp(self):
		self.company = frappe.get_all("Company", limit=1)[0].name
		self.project = frappe.get_all("Project", limit=1)[0].name
		self.milestone = frappe.get_doc({
			"doctype": "Construction Milestone", "project": self.project,
			"milestone_name": "Test SPP Milestone — " + frappe.generate_hash(length=6),
			"sequence": 1, "target_date": add_days(today(), 60),
		}).insert()
		self.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test SPP Customer", "customer_type": "Individual",
			# Explicit, not left to the site's global "customer_group" default: that default can
			# point at the group-type tree root ("All Customer Groups") rather than a leaf, which
			# ERPNext's own Customer.validate_customer_group() rejects.
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert()
		self.unit_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": "Test SPP Type", "project": self.project,
			"kind": "Apartment", "size_sqft": 600, "unit_count": 1,
		}).insert()
		self.unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TSPP-{frappe.generate_hash(length=6)}", "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name, "list_price": 1_000_000,
		}).insert()
		self.cash_account = frappe.get_all(
			"Account", filters={"account_type": "Cash", "company": self.company, "is_group": 0}, limit=1
		)[0].name

	def tearDown(self):
		for name in frappe.get_all("Payment Entry", filters={"party": self.customer.name}, pluck="name"):
			doc = frappe.get_doc("Payment Entry", name)
			if doc.docstatus == 1:
				doc.cancel()
			frappe.delete_doc("Payment Entry", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Sale Payment Plan", filters={"customer": self.customer.name}, pluck="name"):
			frappe.delete_doc("Sale Payment Plan", name, force=True, ignore_permissions=True)
		frappe.delete_doc("Property Unit", self.unit.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Unit Type", self.unit_type.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Customer", self.customer.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Construction Milestone", self.milestone.name, force=True, ignore_permissions=True)
		frappe.db.commit()

	def make_plan(self, **kwargs):
		data = {
			"doctype": "Sale Payment Plan",
			"customer": self.customer.name,
			"property_unit": self.unit.name,
			"company": self.company,
			"total_price": 1_000_000,
			"anchor_date": today(),
			"installments": [
				{"installment_no": 1, "period_label": "Booking", "percent_of_price": 20,
					"due_date_basis": "Calendar Month from Agreement Date"},
				{"installment_no": 2, "period_label": "Month 2", "percent_of_price": 30,
					"due_date_basis": "Calendar Month from Agreement Date"},
				{"installment_no": 3, "period_label": "Milestone", "percent_of_price": 50,
					"due_date_basis": "Construction Milestone", "milestone": self.milestone.name},
			],
		}
		data.update(kwargs)
		return frappe.get_doc(data).insert()

	def test_resolve_due_dates_requires_anchor_date(self):
		plan = self.make_plan(anchor_date=None)
		with self.assertRaises(frappe.ValidationError):
			plan.resolve_due_dates()

	def test_resolve_due_dates_computes_amount_and_calendar_month_dates(self):
		plan = self.make_plan()
		plan.resolve_due_dates()
		plan.reload()

		self.assertEqual(plan.installments[0].amount, 200_000)
		self.assertEqual(plan.installments[0].due_date, plan.anchor_date)
		self.assertEqual(plan.installments[1].amount, 300_000)
		self.assertEqual(plan.installments[1].due_date, add_months(plan.anchor_date, 1))

	def test_resolve_due_dates_requires_milestone_when_basis_is_construction_milestone(self):
		plan = self.make_plan()
		plan.installments[2].milestone = None
		with self.assertRaises(frappe.ValidationError):
			plan.resolve_due_dates()

	def test_construction_milestone_due_date_resolves_from_target_date_when_not_complete(self):
		plan = self.make_plan()
		plan.resolve_due_dates()
		plan.reload()

		self.assertEqual(plan.installments[2].amount, 500_000)
		self.assertEqual(getdate(plan.installments[2].due_date), getdate(self.milestone.target_date))

	def test_construction_milestone_due_date_resolves_from_actual_completion_when_complete(self):
		self.milestone.status = "Completed"
		self.milestone.actual_completion_date = add_days(today(), 10)
		self.milestone.save()

		plan = self.make_plan()
		plan.resolve_due_dates()
		plan.reload()

		self.assertEqual(getdate(plan.installments[2].due_date), getdate(self.milestone.actual_completion_date))
		self.assertNotEqual(getdate(plan.installments[2].due_date), getdate(self.milestone.target_date))

	def test_the_due_date_follows_the_stage_until_it_is_paid(self):
		plan = self.make_plan(anchor_date=getdate("2026-01-10"))
		plan.resolve_due_dates()
		row = next(r.name for r in plan.installments if r.milestone)
		due = lambda: frappe.db.get_value("Payment Plan Installment Row", row, "due_date")  # noqa: E731
		self.milestone.reload()
		self.milestone.target_date = "2027-03-01"
		self.milestone.save()
		self.assertEqual(due(), getdate("2027-03-01"))
		amount = frappe.db.get_value("Payment Plan Installment Row", row, "amount")
		frappe.db.set_value("Payment Plan Installment Row", row, "paid_amount", amount)
		self.milestone.target_date = "2027-05-01"
		self.milestone.save()
		self.assertEqual(due(), getdate("2027-03-01"))  # what is paid keeps the date it was due

	def test_shares_that_do_not_divide_still_make_the_whole_price(self):
		from primeos.prime_os.payment_plan_utils import split_total

		for total, percents in ((9_600_000, [33.33, 33.33, 33.34]), (100, [33.33] * 3), (1_000_001.01, [12.5] * 8), (7, [100])):
			shares = split_total(total, percents)
			self.assertEqual(round(sum(shares), 2), total)
			self.assertEqual([round(s, 2) for s in shares], shares)

	def test_record_payment_requires_submitted_payment_entry(self):
		plan = self.make_plan()
		plan.resolve_due_dates()
		plan.reload()

		pe = frappe.get_doc({
			"doctype": "Payment Entry", "payment_type": "Receive", "party_type": "Customer",
			"party": self.customer.name, "paid_amount": 200_000, "received_amount": 200_000,
			"company": self.company, "posting_date": today(), "paid_to": self.cash_account,
		}).insert()
		with self.assertRaises(frappe.ValidationError):
			plan.record_payment(plan.installments[0].name, pe.name)

	def test_record_payment_reconciles_row_from_payment_entry_amount(self):
		plan = self.make_plan()
		plan.resolve_due_dates()
		plan.reload()
		row_name = plan.installments[0].name

		pe = frappe.get_doc({
			"doctype": "Payment Entry", "payment_type": "Receive", "party_type": "Customer",
			"party": self.customer.name, "paid_amount": 200_000, "received_amount": 200_000,
			"company": self.company, "posting_date": today(), "paid_to": self.cash_account,
		}).insert()
		pe.submit()

		plan.record_payment(row_name, pe.name)
		plan.reload()
		row = next(r for r in plan.installments if r.name == row_name)
		self.assertEqual(row.paid_amount, 200_000)
		self.assertEqual(row.linked_payment_entry, pe.name)

	def test_amounts_and_payments_are_not_taken_from_what_is_posted(self):
		"""Amount is the row's percentage of the total, and a payment only comes from record_payment."""
		plan = self.make_plan()
		plan.installments[0].amount = 1  # read-only in the form; the API takes any value
		plan.save()
		self.assertEqual(
			[row.amount for row in frappe.get_doc("Sale Payment Plan", plan.name).installments],
			[200_000, 300_000, 500_000],
		)
		plan.reload()
		plan.installments[0].paid_amount = 200_000
		with self.assertRaises(frappe.ValidationError):
			plan.save()
		plan.reload()
		plan.installments[1].linked_payment_entry = "ACC-PAY-NOT-REAL"
		with self.assertRaises(frappe.ValidationError):
			plan.save()
		with self.assertRaises(frappe.ValidationError):
			self.make_plan(installments=[
				{"installment_no": 1, "period_label": "All", "percent_of_price": 100, "paid_amount": 1_000_000,
					"due_date_basis": "Calendar Month from Agreement Date"},
			])
		self.assertEqual(frappe.db.get_value("Payment Plan Installment Row", plan.installments[0].name, "paid_amount"), 0)

	def test_installment_status_transitions(self):
		plan = self.make_plan()
		plan.resolve_due_dates()
		plan.reload()

		# Booking row's amount is fully paid, nothing pending.
		plan.installments[0].paid_amount = plan.installments[0].amount
		self.assertEqual(installment_status(plan.installments[0]), "Paid")

		# Partial payment against the same row.
		plan.installments[0].paid_amount = 100_000
		self.assertEqual(installment_status(plan.installments[0]), "Partially Paid")

		# Unpaid Month 2 row, due in the future, is Pending not Overdue.
		self.assertEqual(installment_status(plan.installments[1]), "Pending")

		# Backdate it to force Overdue.
		plan.installments[1].due_date = add_months(today(), -1)
		self.assertEqual(installment_status(plan.installments[1]), "Overdue")

		# Milestone row's due_date comes from the milestone's (future) target_date — Pending, not Overdue.
		self.assertEqual(installment_status(plan.installments[2]), "Pending")
