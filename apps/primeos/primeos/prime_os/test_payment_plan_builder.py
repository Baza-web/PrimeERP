# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_months, getdate, today

from primeos.prime_os.payment_plan_builder import list_plans, new_template, save_as_template, save_rows

CAL = "Calendar Month from Agreement Date"


def _row(label, pct, name=None, basis=CAL, milestone=None):
	return {"name": name, "period_label": label, "percent_of_price": pct, "due_date_basis": basis,
		"milestone": milestone}


class TestPaymentPlanBuilder(FrappeTestCase):
	def setUp(self):
		self.company = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, limit=1)[0].name
		self.project = frappe.get_all("Project", filters={"company": ["not like", "_Test%"]}, limit=1)[0].name
		self.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test Builder Customer", "customer_type": "Individual",
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert()
		self.unit_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": "Test Builder Type", "project": self.project,
			"kind": "Apartment", "size_sqft": 600, "unit_count": 1,
		}).insert()
		self.unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TBLD-{frappe.generate_hash(length=6)}",
			"project": self.project, "company": self.company, "unit_type": self.unit_type.name,
			"list_price": 1_000_000,
		}).insert()
		self.template = frappe.get_doc({
			"doctype": "Payment Plan Template", "template_name": f"Test Builder {frappe.generate_hash(length=6)}",
			"installments": [
				{"installment_no": 1, "period_label": "A", "percent_of_price": 40, "due_date_basis": CAL},
				{"installment_no": 2, "period_label": "B", "percent_of_price": 60, "due_date_basis": CAL},
			],
		}).insert()
		self.plan = frappe.get_doc({
			"doctype": "Sale Payment Plan", "customer": self.customer.name, "property_unit": self.unit.name,
			"company": self.company, "total_price": 1_000_000, "template": self.template.name,
			"installments": [
				{"installment_no": 1, "period_label": "Booking", "percent_of_price": 20, "due_date_basis": CAL},
				{"installment_no": 2, "period_label": "Month 2", "percent_of_price": 30, "due_date_basis": CAL},
				{"installment_no": 3, "period_label": "Month 3", "percent_of_price": 50, "due_date_basis": CAL},
			],
		}).insert()
		self.created_templates = [self.template.name]
		self.noise_user = "test_builder_noise@primelands.lk"
		if not frappe.db.exists("User", self.noise_user):
			frappe.get_doc({
				"doctype": "User", "email": self.noise_user, "first_name": "Noise", "send_welcome_email": 0,
			}).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.delete_doc("Sale Payment Plan", self.plan.name, force=True, ignore_permissions=True)
		for name in self.created_templates:
			frappe.delete_doc("Payment Plan Template", name, force=True, ignore_permissions=True)
		frappe.delete_doc("Property Unit", self.unit.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Unit Type", self.unit_type.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Customer", self.customer.name, force=True, ignore_permissions=True)
		frappe.delete_doc("User", self.noise_user, force=True, ignore_permissions=True)
		frappe.db.commit()

	def rows_of(self, doc):
		return [(r.installment_no, r.period_label, r.percent_of_price) for r in doc.installments]

	def mark_paid(self, row_index):
		row = self.plan.installments[row_index]
		frappe.db.set_value("Payment Plan Installment Row", row.name, "paid_amount", 100_000)
		self.plan.reload()
		return self.plan.installments[row_index]

	def test_template_rows_are_reordered_added_and_renumbered(self):
		a, b = self.template.installments
		save_rows("Payment Plan Template", self.template.name, [
			_row("B", 60, b.name), _row("A", 30, a.name), _row("New", 10),
		])
		self.template.reload()
		self.assertEqual(self.rows_of(self.template), [(1, "B", 60), (2, "A", 30), (3, "New", 10)])

	def test_rows_not_summing_to_100_are_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			save_rows("Payment Plan Template", self.template.name, [_row("Only", 90)])

	def test_sale_plan_amounts_computed_without_anchor_date(self):
		rows = [_row(r.period_label, r.percent_of_price, r.name) for r in self.plan.installments]
		rows[0]["percent_of_price"], rows[1]["percent_of_price"] = 25, 25
		save_rows("Sale Payment Plan", self.plan.name, rows)
		self.plan.reload()
		self.assertEqual([r.amount for r in self.plan.installments], [250_000, 250_000, 500_000])
		self.assertTrue(all(r.due_date is None for r in self.plan.installments))

	def test_sale_plan_due_dates_resolved_when_anchored(self):
		self.plan.db_set("anchor_date", today())
		rows = [_row(r.period_label, r.percent_of_price, r.name) for r in self.plan.installments]
		save_rows("Sale Payment Plan", self.plan.name, rows)
		self.plan.reload()
		self.assertEqual(
			[getdate(r.due_date) for r in self.plan.installments],
			[getdate(add_months(today(), offset)) for offset in range(3)],
		)

	def test_editing_sale_plan_leaves_its_template_untouched(self):
		before = self.rows_of(self.template)
		save_rows("Sale Payment Plan", self.plan.name, [_row("All at once", 100)])
		self.template.reload()
		self.assertEqual(self.rows_of(self.template), before)

	def test_paid_row_cannot_be_removed(self):
		self.mark_paid(0)
		with self.assertRaisesRegex(frappe.ValidationError, "cannot be removed"):
			save_rows("Sale Payment Plan", self.plan.name, [
				_row("Month 2", 50, self.plan.installments[1].name), _row("Month 3", 50, self.plan.installments[2].name),
			])

	def test_paid_row_terms_cannot_change(self):
		self.mark_paid(0)
		rows = [_row(r.period_label, r.percent_of_price, r.name) for r in self.plan.installments]
		rows[0]["percent_of_price"], rows[2]["percent_of_price"] = 10, 60
		with self.assertRaisesRegex(frappe.ValidationError, "cannot be changed"):
			save_rows("Sale Payment Plan", self.plan.name, rows)

	def test_paid_row_cannot_be_renumbered_by_inserting_before_it(self):
		self.mark_paid(1)
		rows = [_row(r.period_label, r.percent_of_price, r.name) for r in self.plan.installments]
		rows[0]["percent_of_price"] = 10
		rows.insert(0, _row("Deposit", 10))
		with self.assertRaisesRegex(frappe.ValidationError, "cannot be changed"):
			save_rows("Sale Payment Plan", self.plan.name, rows)

	def test_unpaid_rows_stay_editable_and_payment_survives_the_save(self):
		paid = self.mark_paid(0)
		rows = [_row(r.period_label, r.percent_of_price, r.name) for r in self.plan.installments]
		rows[1]["percent_of_price"], rows[2]["percent_of_price"] = 40, 40
		rows[1]["period_label"] = "Renamed"
		save_rows("Sale Payment Plan", self.plan.name, rows)
		self.plan.reload()
		self.assertEqual(self.plan.installments[0].name, paid.name)
		self.assertEqual(self.plan.installments[0].paid_amount, 100_000)
		self.assertEqual(self.rows_of(self.plan), [(1, "Booking", 20), (2, "Renamed", 40), (3, "Month 3", 40)])

	def test_save_as_template_creates_new_template_from_plan(self):
		name = save_as_template(self.plan.name, f"From Plan {frappe.generate_hash(length=6)}")
		self.created_templates.append(name)
		template = frappe.get_doc("Payment Plan Template", name)
		self.assertEqual(template.project, self.project)
		self.assertEqual(template.is_default, 0)
		self.assertEqual(self.rows_of(template), self.rows_of(self.plan))

	def test_a_template_is_made_from_two_numbers(self):
		for first, months, shares in ((20, 3, [20, 26.66, 26.66, 26.68]), (0, 2, [50, 50]), (100, 0, [100]), (10, 1, [10, 90])):
			with self.subTest(first=first, months=months):
				name = new_template(f"Two Numbers {frappe.generate_hash(length=6)}", first, months, self.project)
				self.created_templates.append(name)
				template = frappe.get_doc("Payment Plan Template", name)
				self.assertEqual([r.percent_of_price for r in template.installments], shares)
				self.assertEqual([r.installment_no for r in template.installments], list(range(1 if first else 2, len(shares) + (1 if first else 2))))
				self.assertEqual((template.project, template.is_default), (self.project, 0))
		long = new_template(f"Two Numbers {frappe.generate_hash(length=6)}", 0, 240, self.project)
		self.created_templates.append(long)
		shares = [r.percent_of_price for r in frappe.get_doc("Payment Plan Template", long).installments]
		self.assertEqual((len(shares), round(sum(shares), 2)), (240, 100))
		self.assertGreater(min(shares), 0)
		for name, first, months in (("", 20, 12), ("X", -1, 12), ("X", 101, 12), ("X", 20, 0), ("X", 20, 361)):
			with self.subTest(name=name, first=first, months=months), self.assertRaises(frappe.ValidationError):
				new_template(name, first, months)
		frappe.set_user(self.noise_user)
		with self.assertRaises(frappe.PermissionError):
			new_template("Not mine to make", 20, 12)

	def test_list_plans_includes_unit_project(self):
		plan = next(p for p in list_plans()["plans"] if p.name == self.plan.name)
		self.assertEqual(plan.project, self.project)

	def test_other_doctypes_are_refused(self):
		with self.assertRaises(frappe.ValidationError):
			save_rows("Customer", self.customer.name, [])

	def test_user_without_write_permission_is_refused(self):
		frappe.set_user(self.noise_user)
		with self.assertRaises(frappe.PermissionError):
			save_rows("Payment Plan Template", self.template.name, [_row("All", 100)])
