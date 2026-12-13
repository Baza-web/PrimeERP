# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_months, getdate, today


class TestSalesAgreement(FrappeTestCase):
	def setUp(self):
		self.project = frappe.get_all("Project", limit=1)[0].name
		self.company = frappe.get_all("Company", limit=1)[0].name
		self.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test AGR Customer", "customer_type": "Individual",
			# Explicit, not left to the site's global "customer_group" default: that default can
			# point at the group-type tree root ("All Customer Groups") rather than a leaf, which
			# ERPNext's own Customer.validate_customer_group() rejects.
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert()
		self.unit_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": "Test AGR Type", "project": self.project,
			"kind": "Apartment", "size_sqft": 600, "unit_count": 3,
		}).insert()
		self.unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TAGR-{frappe.generate_hash(length=6)}", "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name, "list_price": 10_000_000,
		}).insert()
		self.agent = frappe.get_doc({
			"doctype": "Sales Agent", "agent_name": "Test AGR Agent", "agent_type": "Internal Executive",
			"company": self.company, "commission_structure": [{"tier": "Standard", "rate_percent": 3}],
		}).insert()
		self.reservation = frappe.get_doc({
			"doctype": "Reservation", "property_unit": self.unit.name, "customer": self.customer.name,
			"sales_agent": self.agent.name, "reserved_on": today(), "expiry_date": add_days(today(), 14),
		}).insert()

	def tearDown(self):
		# Pattern-based, not instance-exact — self-healing against any "Test AGR Customer - N"
		# duplicate Frappe's own auto-rename-on-collision could leave behind across separate
		# test-runner invocations.
		for name in frappe.get_all("Commission Entry", filters={"sales_agent": ["like", "SA-%"],
					"sales_agreement": ["like", "AGR-%"]}, pluck="name"):
			doc = frappe.get_doc("Commission Entry", name)
			if doc.sales_agent not in self._test_agent_names():
				continue
			if doc.docstatus == 1:
				doc.cancel()
			frappe.delete_doc("Commission Entry", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Sale Payment Plan", filters={"customer": ["like", "Test AGR Customer%"]}, pluck="name"):
			frappe.delete_doc("Sale Payment Plan", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Sales Agreement", filters={"customer": ["like", "Test AGR Customer%"]}, pluck="name"):
			doc = frappe.get_doc("Sales Agreement", name)
			if doc.docstatus == 1:
				doc.cancel()
			frappe.delete_doc("Sales Agreement", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Reservation", filters={"customer": ["like", "Test AGR Customer%"]}, pluck="name"):
			doc = frappe.get_doc("Reservation", name)
			if doc.status == "Active":
				frappe.get_doc("Property Unit", doc.property_unit).release(doc.name)
			frappe.delete_doc("Reservation", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Sales Agent", filters={"agent_name": "Test AGR Agent"}, pluck="name"):
			frappe.delete_doc("Sales Agent", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Property Unit", filters={"unit_code": ["like", "TAGR-%"]}, pluck="name"):
			frappe.delete_doc("Property Unit", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Unit Type", filters={"type_name": ["like", "Test AGR Type%"]}, pluck="name"):
			frappe.delete_doc("Unit Type", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Customer", filters={"customer_name": "Test AGR Customer"}, pluck="name"):
			frappe.delete_doc("Customer", name, force=True, ignore_permissions=True)
		frappe.db.commit()

	@staticmethod
	def _test_agent_names():
		return frappe.get_all("Sales Agent", filters={"agent_name": "Test AGR Agent"}, pluck="name")
		frappe.delete_doc("Customer", self.customer.name, force=True, ignore_permissions=True)

	def make_agreement(self, **kwargs):
		data = {
			"doctype": "Sales Agreement", "reservation": self.reservation.name, "sale_price": 10_000_000,
			"discount_amount": 0, "sales_agent": self.agent.name,
		}
		data.update(kwargs)
		return frappe.get_doc(data).insert()

	def test_agreement_requires_active_reservation(self):
		agreement = self.make_agreement()
		agreement.submit()  # reservation now Converted
		try:
			with self.assertRaises(frappe.ValidationError):
				self.make_agreement()
		finally:
			agreement.cancel()

	def test_submit_marks_unit_sold_and_reservation_converted(self):
		agreement = self.make_agreement()
		agreement.submit()
		try:
			unit = frappe.get_doc("Property Unit", self.unit.name)
			res = frappe.get_doc("Reservation", self.reservation.name)
			self.assertEqual(unit.status, "Sold")
			self.assertEqual(res.status, "Converted")
		finally:
			agreement.cancel()

	def test_submit_creates_submitted_commission_entry_with_correct_amount(self):
		frappe.get_doc({
			"doctype": "Discount Approval Threshold", "role": "System Manager", "max_discount_percent": 10,
		}).insert()
		try:
			agreement = self.make_agreement(discount_amount=500_000)  # net 9.5M * 3% = 285,000
			agreement.submit()
			try:
				commission = frappe.get_doc("Commission Entry", {"sales_agreement": agreement.name})
				self.assertEqual(commission.docstatus, 1)
				self.assertEqual(commission.commission_amount, 285_000)
				self.assertEqual(commission.commission_tier, "Standard")
			finally:
				agreement.cancel()
		finally:
			frappe.delete_doc("Discount Approval Threshold", "System Manager", force=True, ignore_permissions=True)

	def test_cancel_reverses_unit_reservation_and_commission(self):
		agreement = self.make_agreement()
		agreement.submit()
		commission_name = frappe.db.get_value("Commission Entry", {"sales_agreement": agreement.name})
		agreement.cancel()

		unit = frappe.get_doc("Property Unit", self.unit.name)
		res = frappe.get_doc("Reservation", self.reservation.name)
		commission = frappe.get_doc("Commission Entry", commission_name)
		self.assertEqual(unit.status, "Reserved")
		self.assertEqual(res.status, "Active")
		self.assertEqual(commission.docstatus, 2)

	def test_discount_above_threshold_blocks_at_save_time(self):
		# Sales Agreement is the binding sale record, so its own discount_amount is gated by the
		# same authority check as soon as it's saved — not deferred until submission.
		with self.assertRaises(frappe.ValidationError):
			self.make_agreement(discount_amount=900_000)  # 9%, no threshold configured

	def test_create_payment_plan_requires_submitted_agreement(self):
		agreement = self.make_agreement()
		with self.assertRaises(frappe.ValidationError):
			agreement.create_payment_plan()

	def test_create_payment_plan_from_template(self):
		template = frappe.get_doc({
			"doctype": "Payment Plan Template", "template_name": "Test AGR Template",
			"installments": [
				{"installment_no": 1, "period_label": "Month 1", "percent_of_price": 50},
				{"installment_no": 2, "period_label": "Month 2", "percent_of_price": 50},
			],
		}).insert()
		agreement = self.make_agreement()
		agreement.submit()
		try:
			plan_name = agreement.create_payment_plan(template=template.name)
			plan = frappe.get_doc("Sale Payment Plan", plan_name)
			self.assertEqual(plan.customer, self.customer.name)
			self.assertEqual(plan.total_price, 10_000_000)
			self.assertEqual(len(plan.installments), 2)
			# create_payment_plan() anchors and resolves due dates automatically for a
			# template-sourced plan (BRD.md item 13), rather than leaving that to a separate call.
			self.assertEqual(plan.anchor_date, getdate(agreement.agreement_date))
			self.assertEqual(plan.installments[0].amount, 5_000_000)
			self.assertEqual(plan.installments[1].due_date, add_months(getdate(agreement.agreement_date), 1))

			agreement.reload()
			self.assertEqual(agreement.sale_payment_plan, plan_name)
			with self.assertRaises(frappe.ValidationError):
				agreement.create_payment_plan(template=template.name)
		finally:
			agreement.cancel()
			frappe.delete_doc("Payment Plan Template", template.name, force=True, ignore_permissions=True)
