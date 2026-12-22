# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""Legal: a legal officer writes a contract and records its signature (primeos.prime_os.legal)."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from primeos.prime_os.forms import save_changes
from primeos.prime_os.legal import sign_contract

MARK = "Test Legal "
OFFICER = "test_legal_officer@example.com"
SALES = "test_legal_sales@example.com"


class TestLegal(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.company = frappe.get_all(
			"Company", filters={"name": ["not like", "_Test%"], "is_group": 0}, pluck="name", order_by="creation"
		)[0]
		for email, role in ((OFFICER, "Legal Officer"), (SALES, "Sales Executive")):
			if not frappe.db.exists("User", email):
				frappe.get_doc({
					"doctype": "User", "email": email, "first_name": role, "send_welcome_email": 0,
					"roles": [{"role": role}],
				}).insert(ignore_permissions=True)
		cls.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": MARK + "Customer", "customer_type": "Individual",
			"customer_group": "Individual" if frappe.db.exists("Customer Group", "Individual") else None,
		}).insert(ignore_permissions=True).name

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		for name in frappe.get_all("Contract", filters={"party_name": cls.customer}, pluck="name"):
			frappe.db.set_value("Contract", name, "docstatus", 2)
			frappe.delete_doc("Contract", name, force=1, ignore_permissions=True)
		frappe.delete_doc("Customer", cls.customer, force=1, ignore_permissions=True)
		for email in (OFFICER, SALES):
			frappe.delete_doc("User", email, force=1, ignore_permissions=True)
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user("Administrator")

	def draft(self, **more):
		"""A contract written by the legal officer, as the Legal screen sends it."""
		frappe.set_user(OFFICER)
		return frappe.get_doc({
			"doctype": "Contract", "party_type": "Customer", "party_name": self.customer,
			"company": self.company, "start_date": add_days(today(), -1), "contract_terms": "<p>Terms</p>",
			**more,
		}).insert()

	def test_the_officer_writes_a_contract_and_records_its_signature(self):
		doc = self.draft()
		self.assertEqual((doc.docstatus, doc.status), (0, "Unsigned"))
		result = sign_contract(doc.name, "  A. Customer  ")
		doc.reload()
		self.assertEqual(result, {"name": doc.name, "status": "Active"})
		self.assertEqual((doc.docstatus, doc.is_signed, doc.signee, doc.status), (1, 1, "A. Customer", "Active"))
		self.assertEqual(doc.signed_by_company, OFFICER)
		self.assertIsNotNone(doc.signed_on)

	def test_the_dates_of_an_unsigned_contract_can_be_changed_one_at_a_time(self):
		# the form sends only the date that changed: it must be compared with the stored one as a date
		doc = self.draft()
		end = add_days(today(), 30)
		save_changes("Contract", doc.name, {"end_date": end}, str(doc.modified))
		self.assertEqual(str(frappe.db.get_value("Contract", doc.name, "end_date")), end)
		# an end before the start is refused with ERPNext's own message, not a crash
		self.assertRaisesRegex(
			frappe.ValidationError, "End Date", save_changes, "Contract", doc.name, {"end_date": add_days(today(), -9)}
		)
		self.assertRaises(frappe.ValidationError, save_changes, "Contract", doc.name, {"end_date": "soon"})
		self.assertEqual(str(frappe.db.get_value("Contract", doc.name, "end_date")), end)

	def test_a_contract_that_has_ended_is_signed_as_inactive(self):
		doc = self.draft(start_date=add_days(today(), -30), end_date=add_days(today(), -1))
		self.assertEqual(sign_contract(doc.name, "A. Customer")["status"], "Inactive")

	def test_a_signature_needs_a_name_and_a_day_that_has_come(self):
		doc = self.draft()
		self.assertRaises(frappe.ValidationError, sign_contract, doc.name, "   ")
		self.assertRaises(frappe.ValidationError, sign_contract, doc.name, "x" * 141)
		self.assertRaises(frappe.ValidationError, sign_contract, doc.name, "A. Customer", add_days(today(), 1))
		for nonsense in ("not a day", "0000-00-00", "2026-13-45"):
			self.assertRaises(frappe.ValidationError, sign_contract, doc.name, "A. Customer", nonsense)
		self.assertRaises(frappe.ValidationError, sign_contract, doc.name, ["A. Customer"])
		self.assertRaises(frappe.ValidationError, sign_contract, {"name": doc.name}, "A. Customer")
		doc.reload()
		self.assertEqual((doc.docstatus, doc.is_signed), (0, 0))

	def test_the_day_given_is_the_day_kept(self):
		doc = self.draft(start_date=add_days(today(), -10))
		day = add_days(today(), -2)
		# a full timestamp, with or without a zone, is read for its day
		sign_contract(doc.name, "A. Customer", day + "T23:30:00+05:30")
		self.assertEqual(str(frappe.db.get_value("Contract", doc.name, "signed_on"))[:10], day)

	def test_a_contract_submitted_before_it_was_signed_can_still_be_signed(self):
		doc = self.draft()
		frappe.set_user("Administrator")
		frappe.get_doc("Contract", doc.name).submit()
		frappe.set_user(OFFICER)
		self.assertEqual(sign_contract(doc.name, "A. Customer")["status"], "Active")
		self.assertEqual(frappe.db.get_value("Contract", doc.name, ["docstatus", "is_signed", "signee"]), (1, 1, "A. Customer"))

	def test_a_recorded_signature_is_changed_only_by_someone_who_may_cancel(self):
		doc = self.draft()
		sign_contract(doc.name, "A. Customer")
		# the officer may submit, which lets ERPNext's open fields be saved on a submitted contract
		for change in ({"signee": "Someone Else"}, {"is_signed": 0}, {"signed_on": add_days(today(), -5)}):
			self.assertRaises(frappe.PermissionError, save_changes, "Contract", doc.name, change)
		self.assertEqual(frappe.db.get_value("Contract", doc.name, ["is_signed", "signee"]), (1, "A. Customer"))
		frappe.set_user("Administrator")
		save_changes("Contract", doc.name, {"signee": "A. B. Customer"})
		self.assertEqual(frappe.db.get_value("Contract", doc.name, "signee"), "A. B. Customer")

	def test_a_signature_cannot_be_dated_ahead_by_any_route(self):
		doc = self.draft()
		self.assertRaises(
			frappe.ValidationError, save_changes, "Contract", doc.name,
			{"is_signed": 1, "signee": "A. Customer", "signed_on": add_days(today(), 3)},
		)

	def test_an_officer_kept_to_another_company_cannot_sign_or_read_it(self):
		others = [
			c for c in frappe.get_all("Company", filters={"is_group": 0, "name": ["!=", self.company]}, pluck="name")
			if not c.startswith("_Test")
		]
		if not others:
			self.skipTest("this site has one company")
		doc = self.draft()
		frappe.set_user("Administrator")
		permission = frappe.get_doc({
			"doctype": "User Permission", "user": OFFICER, "allow": "Company", "for_value": others[0],
		}).insert()
		try:
			frappe.set_user(OFFICER)
			self.assertRaises(frappe.PermissionError, sign_contract, doc.name, "A. Customer")
			self.assertFalse(frappe.has_permission("Contract", "read", doc=frappe.get_doc("Contract", doc.name)))
			self.assertEqual(frappe.db.get_value("Contract", doc.name, "docstatus"), 0)
		finally:
			frappe.set_user("Administrator")
			frappe.delete_doc("User Permission", permission.name, force=1)

	def test_a_contract_is_signed_once(self):
		doc = self.draft()
		sign_contract(doc.name, "A. Customer")
		self.assertRaises(frappe.ValidationError, sign_contract, doc.name, "Someone Else")
		self.assertEqual(frappe.db.get_value("Contract", doc.name, "signee"), "A. Customer")

	def test_someone_who_may_not_submit_contracts_cannot_sign_one(self):
		doc = self.draft()
		frappe.set_user(SALES)
		self.assertRaises(frappe.PermissionError, sign_contract, doc.name, "A. Customer")
		self.assertEqual(frappe.db.get_value("Contract", doc.name, "docstatus"), 0)

	def test_the_officer_cannot_cancel_or_delete_a_signed_contract(self):
		doc = self.draft()
		sign_contract(doc.name, "A. Customer")
		doc.reload()
		self.assertRaises(frappe.PermissionError, doc.cancel)
		self.assertFalse(frappe.has_permission("Contract", "delete", doc=doc, user=OFFICER))

	def test_the_officer_can_pick_any_kind_of_party(self):
		frappe.set_user(OFFICER)
		for doctype in ("Customer", "Supplier", "Employee"):
			self.assertTrue(frappe.has_permission(doctype, "select"), doctype)
		# picking is not reading: the officer does not get the employee records themselves
		self.assertFalse(frappe.has_permission("Employee", "read"))
