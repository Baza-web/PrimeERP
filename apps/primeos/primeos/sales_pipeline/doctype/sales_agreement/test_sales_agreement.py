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
		for name in frappe.get_all("Property Quotation", filters={"customer": ["like", "Test AGR Customer%"]}, pluck="name"):
			frappe.delete_doc("Property Quotation", name, force=True, ignore_permissions=True)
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

	def test_a_sale_whose_commission_was_paid_is_settled_before_it_is_cancelled(self):
		agreement = self.make_agreement()
		agreement.submit()
		commission = frappe.get_doc("Commission Entry", {"sales_agreement": agreement.name})
		commission.mark_paid()
		with self.assertRaisesRegex(frappe.ValidationError, "has been paid"):
			frappe.get_doc("Sales Agreement", agreement.name).cancel()
		commission.reload().mark_unpaid()
		frappe.get_doc("Sales Agreement", agreement.name).cancel()
		self.assertEqual(frappe.db.get_value("Commission Entry", commission.name, "docstatus"), 2)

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

	def test_create_payment_plan_needs_a_template(self):
		agreement = self.make_agreement()
		agreement.submit()
		with self.assertRaises(frappe.ValidationError) as ctx:
			agreement.create_payment_plan()
		self.assertIn("template", str(ctx.exception))
		self.assertFalse(frappe.db.get_value("Sales Agreement", agreement.name, "sale_payment_plan"))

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

	def test_sale_price_below_list_price_is_refused(self):
		# Otherwise a lower Sale Price would be a discount that never meets the approval gate.
		with self.assertRaises(frappe.ValidationError):
			self.make_agreement(sale_price=9_000_000)

	def test_sale_price_at_or_above_list_price_is_fine(self):
		self.assertEqual(self.make_agreement(sale_price=10_500_000).sale_price, 10_500_000)

	def _reservation_with_approved_quote(self, discount):
		"""A second unit, quoted with a discount that an authorised approver signed off, reserved."""
		unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TAGR-{frappe.generate_hash(length=6)}", "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name, "list_price": 10_000_000,
		}).insert()
		quote = frappe.get_doc({
			"doctype": "Property Quotation", "customer": self.customer.name, "property_unit": unit.name,
			"discount_amount": discount,
		}).insert()
		frappe.get_doc({
			"doctype": "Discount Approval Threshold", "role": "System Manager", "max_discount_percent": 10,
		}).insert()
		try:
			quote.approve_discount()
		finally:
			# Removed again so the person saving the agreement below has no authority of their own.
			frappe.delete_doc("Discount Approval Threshold", "System Manager", force=True, ignore_permissions=True)
		return frappe.get_doc({
			"doctype": "Reservation", "property_unit": unit.name, "customer": self.customer.name,
			"quotation": quote.name, "reserved_on": today(), "expiry_date": add_days(today(), 14),
		}).insert()

	def test_discount_approved_on_the_quotation_carries_into_the_agreement(self):
		reservation = self._reservation_with_approved_quote(500_000)
		agreement = self.make_agreement(reservation=reservation.name, discount_amount=500_000, sales_agent=None)
		self.assertEqual(agreement.discount_amount, 500_000)

	def test_discount_beyond_the_approved_quotation_still_needs_authority(self):
		reservation = self._reservation_with_approved_quote(500_000)
		with self.assertRaises(frappe.ValidationError):
			self.make_agreement(reservation=reservation.name, discount_amount=600_000, sales_agent=None)

	def test_agreement_defaults_come_from_the_unit_and_the_approved_quote(self):
		from primeos.sales_pipeline.pipeline import agreement_defaults

		plain = agreement_defaults(self.reservation.name)
		self.assertEqual(plain["sale_price"], 10_000_000)
		self.assertEqual(plain["discount_amount"], 0)
		self.assertEqual(plain["customer"], self.customer.name)

		reservation = self._reservation_with_approved_quote(500_000)
		self.assertEqual(agreement_defaults(reservation.name)["discount_amount"], 500_000)

		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				agreement_defaults(self.reservation.name)
		finally:
			frappe.set_user("Administrator")

	# --- the price floor and the approval hold under pressure ---

	def test_approved_discount_cannot_be_stretched_by_rebasing_the_price(self):
		"""The approval was for a net price of 9.5M. The same 500,000 on a higher sale price is fine;
		a net price under 9.5M is not, whatever the figures are called."""
		reservation = self._reservation_with_approved_quote(500_000)
		ok = self.make_agreement(reservation=reservation.name, sale_price=10_200_000, discount_amount=500_000, sales_agent=None)
		self.assertEqual(ok.discount_amount, 500_000)
		frappe.delete_doc("Sales Agreement", ok.name, force=True, ignore_permissions=True)
		# A quotation edited after approval no longer carries its discount.
		quote = frappe.get_doc("Property Quotation", reservation.quotation)
		quote.discount_amount = 400_000
		quote.save()
		self.assertEqual(quote.discount_status, "Pending Approval")
		with self.assertRaises(frappe.ValidationError):
			self.make_agreement(reservation=reservation.name, discount_amount=400_000, sales_agent=None)

	def test_unit_without_a_list_price_cannot_be_sold(self):
		unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TAGR-{frappe.generate_hash(length=6)}", "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name,
		}).insert()
		reservation = frappe.get_doc({
			"doctype": "Reservation", "property_unit": unit.name, "customer": self.customer.name,
			"reserved_on": today(), "expiry_date": add_days(today(), 14),
		}).insert()
		with self.assertRaises(frappe.ValidationError):
			self.make_agreement(reservation=reservation.name, sale_price=1, sales_agent=None)

	def test_agreement_cannot_be_pointed_at_a_cheaper_unit(self):
		"""The unit comes from the reservation; naming a cheaper one does not lower the price floor."""
		other_unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TAGR-{frappe.generate_hash(length=6)}", "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name, "list_price": 1_000,
		}).insert()
		with self.assertRaises(frappe.ValidationError):
			self.make_agreement(property_unit=other_unit.name, sale_price=1_000)
		agreement = self.make_agreement(property_unit=other_unit.name)
		self.assertEqual(agreement.property_unit, self.unit.name)
		# and by the controller itself, not only by the form's fetch
		agreement.property_unit = other_unit.name
		agreement.customer = "Someone Else"
		agreement.validate()
		self.assertEqual((agreement.property_unit, agreement.customer), (self.unit.name, self.customer.name))

	# --- signing and cancelling act on the stored agreement, not on a posted copy ---

	def _other_unit(self, **kwargs):
		data = {
			"doctype": "Property Unit", "unit_code": f"TAGR-{frappe.generate_hash(length=6)}", "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name, "list_price": 10_000_000,
		}
		data.update(kwargs)
		return frappe.get_doc(data).insert()

	def test_signing_a_tampered_copy_sells_the_reserved_unit_only(self):
		from primeos.prime_os.testing import call_doc_method_as_api

		other_unit = self._other_unit()
		agreement = self.make_agreement()
		call_doc_method_as_api(agreement, "submit", {"property_unit": other_unit.name})
		try:
			stored = frappe.db.get_value(
				"Sales Agreement", agreement.name, ["docstatus", "property_unit", "customer"], as_dict=True
			)
			self.assertEqual(
				(stored.docstatus, stored.property_unit, stored.customer), (1, self.unit.name, self.customer.name)
			)
			self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Sold")
			self.assertEqual(frappe.db.get_value("Property Unit", other_unit.name, "status"), "Available")
		finally:
			frappe.get_doc("Sales Agreement", agreement.name).cancel()

	def test_cancelling_a_tampered_copy_is_refused(self):
		"""Cancel runs no validation in Frappe, so a posted copy naming another unit or reservation
		would otherwise have that unit set to Reserved and that reservation reopened."""
		from primeos.prime_os.testing import call_doc_method_as_api

		other_unit = self._other_unit()
		agreement = self.make_agreement()
		agreement.submit()
		try:
			# Numbers in a Link field too: a float used as a filter matches every row, so a loose
			# "0 equals any name" comparison here would reopen every reservation in the system.
			for tampered in (
				{"property_unit": other_unit.name}, {"reservation": "RES-DOES-NOT-EXIST"}, {"sale_price": 1},
				{"reservation": 0.0}, {"reservation": 0}, {"property_unit": 0.0}, {"property_unit": False},
				{"customer": 0.0}, {"company": 0},
			):
				with self.subTest(tampered=tampered):
					with self.assertRaises(frappe.PermissionError):
						call_doc_method_as_api(agreement, "cancel", tampered)
					self.assertEqual(frappe.db.get_value("Sales Agreement", agreement.name, "docstatus"), 1)
			self.assertEqual(frappe.db.get_value("Property Unit", other_unit.name, "status"), "Available")
			self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Sold")
		finally:
			frappe.get_doc("Sales Agreement", agreement.name).cancel()
		# an honest cancel still puts the unit and reservation back
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Reserved")
		self.assertEqual(frappe.db.get_value("Reservation", self.reservation.name, "status"), "Active")

	def test_an_agreement_inserted_already_signed_still_meets_every_rule(self):
		self.make_agreement()
		with self.assertRaises(frappe.ValidationError):
			self.make_agreement(docstatus=1)
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Reserved")

	def test_a_number_is_not_a_reservation(self):
		before = frappe.db.count("Reservation", {"status": "Active"})
		# 0, 0.0 and false skip Frappe's own link check, and as a filter a float matches every row
		for value in (0.0, 0, False):
			with self.subTest(value=value), self.assertRaises(frappe.ValidationError):
				self.make_agreement(reservation=value)
		self.assertEqual(frappe.db.count("Reservation", {"status": "Active"}), before)
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Reserved")

	def test_a_posted_payment_plan_link_is_ignored(self):
		someone_elses = frappe.db.get_value("Sale Payment Plan", {}, "name") or "SPP-NOT-REAL"
		agreement = self.make_agreement(sale_payment_plan=someone_elses)
		self.assertIsNone(frappe.db.get_value("Sales Agreement", agreement.name, "sale_payment_plan"))
		agreement.sale_payment_plan = someone_elses
		agreement.save()
		self.assertIsNone(frappe.db.get_value("Sales Agreement", agreement.name, "sale_payment_plan"))

	def test_negative_discount_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			self.make_agreement(discount_amount=-500_000)

	def test_approved_discount_does_not_cover_a_lower_net_price(self):
		"""Approved: 500,000 off 10M, a net price of 9.5M. If the list price is later lowered, the
		same 500,000 would give a net price under the one approved, so it needs authority again."""
		unit = self._other_unit()
		quote = frappe.get_doc({
			"doctype": "Property Quotation", "customer": self.customer.name, "property_unit": unit.name,
			"discount_amount": 500_000,
		}).insert()
		frappe.get_doc({
			"doctype": "Discount Approval Threshold", "role": "System Manager", "max_discount_percent": 10,
		}).insert()
		try:
			quote.approve_discount()
			unit.list_price = 9_000_000  # a 10% reduction, within the approver's authority
			unit.save()
		finally:
			frappe.delete_doc("Discount Approval Threshold", "System Manager", force=True, ignore_permissions=True)
		reservation = frappe.get_doc({
			"doctype": "Reservation", "property_unit": unit.name, "customer": self.customer.name,
			"quotation": quote.name, "reserved_on": today(), "expiry_date": add_days(today(), 14),
		}).insert()
		with self.assertRaises(frappe.ValidationError) as raised:
			self.make_agreement(reservation=reservation.name, sale_price=9_000_000, discount_amount=500_000, sales_agent=None)
		self.assertIn("authorized", str(raised.exception))

	def test_a_draft_can_be_discarded_but_a_signed_agreement_cannot(self):
		from primeos.prime_os.testing import call_doc_method_as_api

		draft = self.make_agreement()
		call_doc_method_as_api(draft, "discard_draft")
		self.assertFalse(frappe.db.exists("Sales Agreement", draft.name))
		self.assertEqual(frappe.db.get_value("Reservation", self.reservation.name, "status"), "Active")

		signed = self.make_agreement()
		signed.submit()
		try:
			with self.assertRaises(frappe.ValidationError):
				# a posted copy that claims to be a draft is not believed
				call_doc_method_as_api(signed, "discard_draft", {"docstatus": 0})
			self.assertTrue(frappe.db.exists("Sales Agreement", signed.name))
		finally:
			frappe.get_doc("Sales Agreement", signed.name).cancel()

	def test_a_plan_made_from_an_agreement_keeps_the_agreements_price(self):
		template = frappe.get_doc({
			"doctype": "Payment Plan Template", "template_name": "Test AGR Template",
			"installments": [{"installment_no": 1, "period_label": "Month 1", "percent_of_price": 100}],
		}).insert()
		agreement = self.make_agreement()
		agreement.submit()
		try:
			plan = frappe.get_doc("Sale Payment Plan", agreement.create_payment_plan(template=template.name))
			plan.total_price = 1
			with self.assertRaises(frappe.ValidationError):
				plan.save()
			self.assertEqual(frappe.db.get_value("Sale Payment Plan", plan.name, "total_price"), 10_000_000)
		finally:
			agreement.reload()
			frappe.db.set_value("Sales Agreement", agreement.name, "sale_payment_plan", None)
			agreement.reload()
			agreement.cancel()
			frappe.delete_doc("Payment Plan Template", template.name, force=True, ignore_permissions=True)

	def test_only_one_agreement_per_reservation(self):
		self.make_agreement()
		with self.assertRaises(frappe.ValidationError):
			self.make_agreement()

	def test_payment_plan_is_created_from_the_stored_agreement(self):
		"""A posted copy with the plan link blanked must not produce a second plan."""
		from primeos.prime_os.testing import call_doc_method_as_api

		template = frappe.get_doc({
			"doctype": "Payment Plan Template", "template_name": "Test AGR Template",
			"installments": [{"installment_no": 1, "period_label": "Month 1", "percent_of_price": 100}],
		}).insert()
		agreement = self.make_agreement()
		agreement.submit()
		try:
			first = agreement.create_payment_plan(template=template.name)
			with self.assertRaises(frappe.ValidationError):
				call_doc_method_as_api(
					agreement, "create_payment_plan", {"sale_payment_plan": None, "sale_price": 1},
					template=template.name,
				)
			plans = frappe.get_all("Sale Payment Plan", filters={"customer": self.customer.name}, pluck="name")
			self.assertEqual(plans, [first])
			self.assertEqual(frappe.db.get_value("Sale Payment Plan", first, "total_price"), 10_000_000)
		finally:
			agreement.reload()
			agreement.cancel()
			frappe.delete_doc("Payment Plan Template", template.name, force=True, ignore_permissions=True)


class TestInteriorCustomisation(FrappeTestCase):
	"""Customisation: duplexes and penthouses only, for a buyer of two or more homes in the project.
	Uses TestSalesAgreement's fixtures without inheriting (and so re-running) its tests."""

	make_agreement = TestSalesAgreement.make_agreement
	_test_agent_names = staticmethod(TestSalesAgreement._test_agent_names)

	def setUp(self):
		TestSalesAgreement.setUp(self)
		self.penthouse_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": "Test AGR Type Penthouse", "project": self.project,
			"kind": "Apartment", "size_sqft": 5800, "bedrooms": 5, "unit_count": 2,
			"residence_class": "Penthouse",
		}).insert()
		self.penthouse = self._unit(self.penthouse_type.name)
		self.penthouse_reservation = self._reserve(self.penthouse)

	def tearDown(self):
		# customised agreements first: the others cannot be cancelled while they stand
		for name in frappe.get_all("Sales Agreement", filters={
			"customer": ["like", "Test AGR Customer%"], "docstatus": 1, "customisation_requested": 1,
		}, pluck="name"):
			frappe.get_doc("Sales Agreement", name).cancel()
		TestSalesAgreement.tearDown(self)
		for name in frappe.get_all("Project", filters={"project_name": "Test AGR Other Project"}, pluck="name"):
			frappe.delete_doc("Project", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Customer", filters={"customer_name": ["like", "Test AGR Customer %"]}, pluck="name"):
			frappe.delete_doc("Customer", name, force=True, ignore_permissions=True)
		frappe.db.commit()

	def _unit(self, unit_type, project=None):
		return frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TAGR-{frappe.generate_hash(length=6)}",
			"project": project or self.project, "company": self.company, "unit_type": unit_type,
			"list_price": 10_000_000,
		}).insert()

	def _reserve(self, unit):
		return frappe.get_doc({
			"doctype": "Reservation", "property_unit": unit.name, "customer": self.customer.name,
			"sales_agent": self.agent.name, "reserved_on": today(), "expiry_date": add_days(today(), 14),
		}).insert()

	def _penthouse_agreement(self, **kwargs):
		data = {
			"doctype": "Sales Agreement", "reservation": self.penthouse_reservation.name,
			"sale_price": 10_000_000, "discount_amount": 0, "sales_agent": self.agent.name,
			"customisation_requested": 1, "customisation_notes": "Open-plan kitchen",
		}
		data.update(kwargs)
		return frappe.get_doc(data).insert()

	def test_customisable_follows_the_residence_class(self):
		self.assertEqual(self.penthouse_type.customisable, 1)
		duplex = frappe.get_doc({
			"doctype": "Unit Type", "type_name": "Test AGR Type Duplex", "project": self.project,
			"kind": "Apartment", "size_sqft": 4200, "unit_count": 1, "residence_class": "Duplex",
		}).insert()
		self.assertEqual(duplex.customisable, 1)
		self.unit_type.reload()
		self.unit_type.customisable = 1  # posted by hand on an ordinary apartment
		self.unit_type.save()
		self.assertEqual(self.unit_type.customisable, 0)

	def _sign_first_home(self):
		agreement = self.make_agreement()
		agreement.submit()
		return agreement

	def test_single_home_buyer_cannot_customise(self):
		self.reservation.cancel_reservation()
		with self.assertRaisesRegex(frappe.ValidationError, "2 or more homes"):
			self._penthouse_agreement()

	def test_an_open_reservation_is_not_yet_a_purchase(self):
		# self.reservation is Active, not signed: it could be cancelled the moment the penthouse is.
		with self.assertRaisesRegex(frappe.ValidationError, "2 or more homes"):
			self._penthouse_agreement()

	def test_buyer_of_two_homes_in_the_project_can_customise_a_penthouse(self):
		self._sign_first_home()
		agreement = self._penthouse_agreement()
		self.assertEqual(agreement.customisation_requested, 1)
		self.assertEqual(agreement.customisation_notes, "Open-plan kitchen")
		agreement.submit()

	def test_cancelling_the_other_home_cannot_strand_a_signed_customisation(self):
		first = self._sign_first_home()
		penthouse = self._penthouse_agreement()
		penthouse.submit()
		with self.assertRaisesRegex(frappe.ValidationError, "Cancel or amend that agreement"):
			first.reload().cancel()
		# the customised one can go first, and then the other is free to go too
		penthouse.reload().cancel()
		first.reload().cancel()

	def test_ordinary_apartment_cannot_be_customised_even_for_a_multi_home_buyer(self):
		with self.assertRaisesRegex(frappe.ValidationError, "only offered on duplexes and penthouses"):
			self.make_agreement(customisation_requested=1)

	def test_the_residence_class_decides_not_a_stale_flag(self):
		self._sign_first_home()
		frappe.db.set_value("Unit Type", self.penthouse_type.name, "customisable", 0)
		self.assertEqual(self._penthouse_agreement().customisation_requested, 1)
		frappe.db.set_value("Unit Type", self.penthouse_type.name, {"customisable": 1, "residence_class": "Standard"})
		with self.assertRaisesRegex(frappe.ValidationError, "only offered on duplexes and penthouses"):
			self._penthouse_agreement(reservation=self._reserve(self._unit(self.penthouse_type.name)).name)

	def test_a_home_in_another_project_does_not_count(self):
		self.reservation.cancel_reservation()
		other = frappe.get_doc({
			"doctype": "Project", "project_name": "Test AGR Other Project", "company": self.company,
		}).insert()
		other_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": "Test AGR Type Other", "project": other.name,
			"kind": "Apartment", "size_sqft": 600, "unit_count": 1,
		}).insert()
		self.reservation = self._reserve(self._unit(other_type.name, project=other.name))
		self._sign_first_home()
		with self.assertRaisesRegex(frappe.ValidationError, "2 or more homes"):
			self._penthouse_agreement()

	def test_another_customers_purchase_does_not_count(self):
		self.reservation.cancel_reservation()
		someone = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test AGR Customer Other", "customer_type": "Individual",
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert()
		self.reservation = frappe.get_doc({
			"doctype": "Reservation", "property_unit": self._unit(self.unit_type.name).name,
			"customer": someone.name, "sales_agent": self.agent.name, "reserved_on": today(),
			"expiry_date": add_days(today(), 14),
		}).insert()
		self._sign_first_home()
		with self.assertRaisesRegex(frappe.ValidationError, "2 or more homes"):
			self._penthouse_agreement()

	def test_a_reservation_cannot_be_moved_to_another_customer(self):
		someone = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test AGR Customer Moved", "customer_type": "Individual",
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert()
		self.reservation.reload()
		self.reservation.customer = someone.name
		with self.assertRaisesRegex(frappe.ValidationError, "Customer cannot be changed"):
			self.reservation.save()

	def test_notes_are_cleared_when_customisation_is_not_requested(self):
		agreement = self._penthouse_agreement(customisation_requested=0)
		self.assertFalse(agreement.customisation_notes)
