# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today


class TestPropertyHandover(FrappeTestCase):
	def setUp(self):
		self.project = frappe.get_all("Project", limit=1)[0].name
		self.company = frappe.get_all("Company", limit=1)[0].name
		self.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test PH Customer", "customer_type": "Individual",
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert()
		self.unit_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": "Test PH Type", "project": self.project,
			"kind": "Apartment", "size_sqft": 600, "unit_count": 3,
		}).insert()
		self.unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TPH-{frappe.generate_hash(length=6)}", "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name, "list_price": 10_000_000,
		}).insert()
		self.reservation = frappe.get_doc({
			"doctype": "Reservation", "property_unit": self.unit.name, "customer": self.customer.name,
			"reserved_on": today(), "expiry_date": add_days(today(), 14),
		}).insert()
		self.agreement = frappe.get_doc({
			"doctype": "Sales Agreement", "reservation": self.reservation.name, "sale_price": 10_000_000,
			"discount_amount": 0,
		}).insert()

	def tearDown(self):
		for name in frappe.get_all("Property Handover", filters={"sales_agreement": self.agreement.name}, pluck="name"):
			frappe.delete_doc("Property Handover", name, force=True, ignore_permissions=True)
		if frappe.db.get_value("Sales Agreement", self.agreement.name, "docstatus") == 1:
			self.agreement.reload()
			self.agreement.cancel()
		frappe.delete_doc("Sales Agreement", self.agreement.name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Reservation", filters={"customer": self.customer.name}, pluck="name"):
			doc = frappe.get_doc("Reservation", name)
			if doc.status == "Active":
				frappe.get_doc("Property Unit", doc.property_unit).release(doc.name)
			frappe.delete_doc("Reservation", name, force=True, ignore_permissions=True)
		frappe.delete_doc("Property Unit", self.unit.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Unit Type", self.unit_type.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Customer", self.customer.name, force=True, ignore_permissions=True)
		frappe.db.commit()

	def make_handover(self, **kwargs):
		data = {"doctype": "Property Handover", "sales_agreement": self.agreement.name}
		data.update(kwargs)
		return frappe.get_doc(data).insert()

	def test_handover_requires_submitted_sales_agreement(self):
		with self.assertRaises(frappe.ValidationError):
			self.make_handover()

	def test_fetches_unit_customer_company_from_agreement(self):
		self.agreement.submit()
		handover = self.make_handover()
		self.assertEqual(handover.property_unit, self.unit.name)
		self.assertEqual(handover.customer, self.customer.name)
		self.assertEqual(handover.company, self.company)

	def test_duplicate_handover_blocked(self):
		self.agreement.submit()
		self.make_handover()
		with self.assertRaises(frappe.ValidationError):
			self.make_handover()

	def test_cannot_mark_handed_over_with_open_defects(self):
		self.agreement.submit()
		with self.assertRaises(frappe.ValidationError):
			self.make_handover(
				status="Handed Over", keys_issued=1,
				defects=[{"description": "Leaking tap in kitchen", "severity": "Minor", "status": "Open"}],
			)

	def test_cannot_mark_handed_over_without_keys_issued(self):
		self.agreement.submit()
		with self.assertRaises(frappe.ValidationError):
			self.make_handover(status="Handed Over", keys_issued=0)

	def test_marking_handed_over_sets_handover_date_and_unit_status(self):
		self.agreement.submit()
		handover = self.make_handover(
			status="Handed Over", keys_issued=1,
			defects=[{"description": "Leaking tap in kitchen", "severity": "Minor", "status": "Rectified",
				  "rectified_date": today()}],
		)
		self.assertEqual(frappe.utils.getdate(handover.handover_date), frappe.utils.getdate(today()))
		unit = frappe.get_doc("Property Unit", self.unit.name)
		self.assertEqual(unit.status, "Handed Over")

	def test_agreement_cannot_be_cancelled_after_handover(self):
		self.agreement.submit()
		self.make_handover(status="Handed Over", keys_issued=1)
		self.agreement.reload()
		with self.assertRaises(frappe.ValidationError) as ctx:
			self.agreement.cancel()
		self.assertIn("has been handed over", str(ctx.exception))
		self.assertEqual(frappe.db.get_value("Sales Agreement", self.agreement.name, "docstatus"), 1)
		self.assertEqual(frappe.db.get_value("Property Unit", self.unit.name, "status"), "Handed Over")

	def test_permission_denied_without_role(self):
		self.agreement.submit()
		user = frappe.get_doc({
			"doctype": "User", "email": "test_ph_norole@example.com", "first_name": "NoRole",
			"send_welcome_email": 0,
		})
		if not frappe.db.exists("User", user.email):
			user.insert(ignore_permissions=True)
		try:
			frappe.set_user(user.email)
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc({"doctype": "Property Handover", "sales_agreement": self.agreement.name}).insert()
		finally:
			frappe.set_user("Administrator")
			frappe.delete_doc("User", "test_ph_norole@example.com", force=True, ignore_permissions=True)
