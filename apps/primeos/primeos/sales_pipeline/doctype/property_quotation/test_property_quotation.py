# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase


class TestPropertyQuotation(FrappeTestCase):
	def setUp(self):
		self.project = frappe.get_all("Project", limit=1)[0].name
		self.company = frappe.get_all("Company", limit=1)[0].name
		self.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test PQ Customer", "customer_type": "Individual",
			# Explicit, not left to the site's global "customer_group" default: that default can
			# point at the group-type tree root ("All Customer Groups") rather than a leaf, which
			# ERPNext's own Customer.validate_customer_group() rejects.
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert()
		self.unit_type = frappe.get_doc({
			"doctype": "Unit Type", "type_name": "Test PQ Type", "project": self.project,
			"kind": "Apartment", "size_sqft": 600, "unit_count": 3,
		}).insert()
		self.unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TPQ-{frappe.generate_hash(length=6)}", "project": self.project,
			"company": self.company, "unit_type": self.unit_type.name, "list_price": 10_000_000,
		}).insert()

	def tearDown(self):
		for name in frappe.get_all("Property Quotation", filters={"customer": ["like", "Test PQ Customer%"]}, pluck="name"):
			frappe.delete_doc("Property Quotation", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Discount Approval Threshold", filters={"role": "Test PQ Role"}, pluck="name"):
			frappe.delete_doc("Discount Approval Threshold", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Property Unit", filters={"unit_code": ["like", "TPQ-%"]}, pluck="name"):
			frappe.delete_doc("Property Unit", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Unit Type", filters={"type_name": ["like", "Test PQ Type%"]}, pluck="name"):
			frappe.delete_doc("Unit Type", name, force=True, ignore_permissions=True)
		for name in frappe.get_all("Customer", filters={"customer_name": "Test PQ Customer"}, pluck="name"):
			frappe.delete_doc("Customer", name, force=True, ignore_permissions=True)
		frappe.db.commit()

	def make(self, **kwargs):
		data = {
			"doctype": "Property Quotation", "customer": self.customer.name, "property_unit": self.unit.name,
			"company": self.company, "quoted_price": 10_000_000, "discount_amount": 0,
		}
		data.update(kwargs)
		return frappe.get_doc(data).insert()

	def test_final_price_computed(self):
		q = self.make(discount_amount=500_000)
		self.assertEqual(q.final_price, 9_500_000)

	def test_discount_exceeding_price_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.make(discount_amount=20_000_000)

	def test_no_discount_status_is_no_discount(self):
		q = self.make()
		self.assertEqual(q.discount_status, "No Discount")

	def test_discount_status_defaults_pending_approval(self):
		q = self.make(discount_amount=500_000)
		self.assertEqual(q.discount_status, "Pending Approval")

	def test_approve_discount_fails_with_zero_authority(self):
		q = self.make(discount_amount=500_000)
		with self.assertRaises(frappe.ValidationError):
			q.approve_discount()

	def test_reject_discount_needs_the_same_authority_as_approving(self):
		q = self.make(discount_amount=500_000)
		with self.assertRaises(frappe.ValidationError):
			q.reject_discount()
		frappe.get_doc({
			"doctype": "Discount Approval Threshold", "role": "System Manager", "max_discount_percent": 10,
		}).insert()
		try:
			q.reject_discount()
			q.reload()
			self.assertEqual(q.discount_status, "Rejected")
		finally:
			frappe.delete_doc("Discount Approval Threshold", "System Manager", force=True, ignore_permissions=True)

	def test_approve_discount_succeeds_once_role_has_threshold(self):
		frappe.get_doc({
			"doctype": "Discount Approval Threshold", "role": "System Manager", "max_discount_percent": 10,
		}).insert()
		try:
			q = self.make(discount_amount=500_000)
			q.approve_discount()
			q.reload()
			self.assertEqual(q.discount_status, "Approved")
			self.assertEqual(q.discount_approved_by, frappe.session.user)
		finally:
			frappe.delete_doc("Discount Approval Threshold", "System Manager", force=True, ignore_permissions=True)

	def test_approve_discount_fails_above_threshold(self):
		frappe.get_doc({
			"doctype": "Discount Approval Threshold", "role": "System Manager", "max_discount_percent": 2,
		}).insert()
		try:
			q = self.make(discount_amount=500_000)  # 5%, threshold is 2%
			with self.assertRaises(frappe.ValidationError):
				q.approve_discount()
		finally:
			frappe.delete_doc("Discount Approval Threshold", "System Manager", force=True, ignore_permissions=True)

	def test_editing_approved_discount_amount_requires_reapproval(self):
		frappe.get_doc({
			"doctype": "Discount Approval Threshold", "role": "System Manager", "max_discount_percent": 10,
		}).insert()
		try:
			q = self.make(discount_amount=500_000)
			q.approve_discount()
			q.reload()
			q.discount_amount = 600_000
			q.save()
			self.assertEqual(q.discount_status, "Pending Approval")
			self.assertFalse(q.discount_approved_by)
		finally:
			frappe.delete_doc("Discount Approval Threshold", "System Manager", force=True, ignore_permissions=True)
