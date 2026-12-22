# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""Company scoping of PRIME OS's report endpoints (DATABASE_ARCHITECTURE.md §7).

A user restricted (via Company User Permission) to company A must see none of company B's records
in any report, must be refused an explicit `company=B`, and must be refused B's individual records;
an unrestricted user still sees both. Before access.py, every one of these reports read through
frappe.get_all / raw SQL, which ignore User Permissions, and leaked B's data to A's users.
"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from primeos.prime_os import (
	collections_report,
	crm_report,
	dashboard,
	finance_report,
	group_performance_report,
	hr_report,
)
from primeos.prime_os.access import allowed_companies, company_scope
from primeos.property.client_view import get_project_client_view
from primeos.sales_pipeline import sales_agent_report

RESTRICTED_USER = "test_scoped_user@primelands.test"
UNRESTRICTED_USER = "test_unscoped_user@primelands.test"
ROLES = ["System Manager", "Sales Manager", "Accounts User", "HR User", "Projects Manager"]
B_PRICE = 7_777_777


def _make_user(email):
	if not frappe.db.exists("User", email):
		frappe.get_doc({
			"doctype": "User", "email": email, "first_name": "Scope Test", "send_welcome_email": 0,
		}).insert(ignore_permissions=True)
	frappe.get_doc("User", email).add_roles(*ROLES)


class TestCompanyScoping(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		if len(companies) < 2:
			raise unittest_skip("needs two real companies")
		project_a = frappe.get_all("Project", filters={"company": ["in", companies]}, fields=["name", "company"], limit=1)
		cls.company_a = project_a[0].company if project_a else companies[0]
		cls.company_b = next(c for c in companies if c != cls.company_a)

	def setUp(self):
		frappe.set_user("Administrator")
		_make_user(RESTRICTED_USER)
		_make_user(UNRESTRICTED_USER)
		for name in frappe.get_all("User Permission", filters={"user": RESTRICTED_USER}, pluck="name"):
			frappe.delete_doc("User Permission", name, force=True, ignore_permissions=True)
		self.user_permission = frappe.get_doc({
			"doctype": "User Permission", "user": RESTRICTED_USER, "allow": "Company", "for_value": self.company_a,
		}).insert(ignore_permissions=True)

		self.project_a = frappe.get_doc({
			"doctype": "Project", "project_name": "Test Scope A " + frappe.generate_hash(length=6),
			"company": self.company_a,
		}).insert()
		self.project_b = frappe.get_doc({
			"doctype": "Project", "project_name": "Test Scope B " + frappe.generate_hash(length=6),
			"company": self.company_b,
		}).insert()
		self.unit_type_b = frappe.get_doc({
			"doctype": "Unit Type", "type_name": "Test Scope Type B", "project": self.project_b.name,
			"kind": "Apartment", "size_sqft": 700, "unit_count": 1,
		}).insert()
		self.unit_b = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TSC-{frappe.generate_hash(length=6)}",
			"project": self.project_b.name, "company": self.company_b, "unit_type": self.unit_type_b.name,
			"list_price": B_PRICE,
		}).insert()
		self.customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": "Test Scope Customer " + frappe.generate_hash(length=6),
			"customer_type": "Individual",
			"customer_group": frappe.get_all("Customer Group", filters={"is_group": 0}, pluck="name", limit=1)[0],
		}).insert()
		self.reservation_b = frappe.get_doc({
			"doctype": "Reservation", "property_unit": self.unit_b.name, "customer": self.customer.name,
			"reserved_on": today(), "expiry_date": add_days(today(), 14),
		}).insert()
		self.plan_b = frappe.get_doc({
			"doctype": "Sale Payment Plan", "customer": self.customer.name, "property_unit": self.unit_b.name,
			"company": self.company_b, "total_price": B_PRICE, "anchor_date": today(),
			"installments": [
				{"installment_no": 1, "period_label": "Booking", "percent_of_price": 100,
					"due_date_basis": "Calendar Month from Agreement Date"},
			],
		}).insert()
		self.plan_b.resolve_due_dates()
		self.lead_b = frappe.get_doc({
			"doctype": "Lead", "lead_name": "Test Scope Lead B", "company": self.company_b,
		}).insert(ignore_permissions=True)
		self.agent_b = frappe.get_doc({
			"doctype": "Sales Agent", "agent_name": "Test Scope Agent B", "agent_type": "Internal Executive",
			"company": self.company_b,
		}).insert()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.delete_doc("Sales Agent", self.agent_b.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Lead", self.lead_b.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Sale Payment Plan", self.plan_b.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Reservation", self.reservation_b.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Property Unit", self.unit_b.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Unit Type", self.unit_type_b.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Customer", self.customer.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Project", self.project_b.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Project", self.project_a.name, force=True, ignore_permissions=True)
		frappe.delete_doc("User Permission", self.user_permission.name, force=True, ignore_permissions=True)

	def as_user(self, user, fn, *args, **kwargs):
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	# --- writes across companies ---

	def test_restricted_user_cannot_convert_another_companys_lead(self):
		from primeos.prime_os.crm_report import convert_lead

		# With Sales User the restricted user may create Customers, so the refusal below can only
		# come from the lead belonging to a company they are not assigned to.
		frappe.get_doc("User", RESTRICTED_USER).add_roles("Sales User")
		try:
			with self.assertRaises(frappe.PermissionError):
				self.as_user(RESTRICTED_USER, convert_lead, self.lead_b.name, "Individual")
			self.assertEqual(frappe.db.count("Customer", {"lead_name": self.lead_b.name}), 0)
			self.assertNotEqual(frappe.db.get_value("Lead", self.lead_b.name, "status"), "Converted")
		finally:
			frappe.get_doc("User", RESTRICTED_USER).remove_roles("Sales User")

	def test_restricted_user_cannot_convert_a_lead_with_no_company(self):
		from primeos.prime_os.crm_report import convert_lead

		blank = frappe.get_doc({"doctype": "Lead", "lead_name": "Test Scope Lead Blank"}).insert(ignore_permissions=True)
		frappe.db.set_value("Lead", blank.name, "company", None)
		frappe.get_doc("User", RESTRICTED_USER).add_roles("Sales User")
		try:
			with self.assertRaises(frappe.PermissionError):
				self.as_user(RESTRICTED_USER, convert_lead, blank.name, "Individual")
			self.assertEqual(frappe.db.count("Customer", {"lead_name": blank.name}), 0)
		finally:
			frappe.get_doc("User", RESTRICTED_USER).remove_roles("Sales User")
			frappe.delete_doc("Lead", blank.name, force=True, ignore_permissions=True)

	def test_restricted_user_cannot_take_over_another_companys_record(self):
		# Frappe checks write permission against the values being saved; without the validate hook
		# this save succeeds and moves company B's lead into company A.
		def steal():
			lead = frappe.get_doc("Lead", self.lead_b.name)
			lead.company = self.company_a
			lead.save()

		with self.assertRaises(frappe.PermissionError):
			self.as_user(RESTRICTED_USER, steal)
		self.assertEqual(frappe.db.get_value("Lead", self.lead_b.name, "company"), self.company_b)

	def _quotation_b(self):
		quote = frappe.get_doc({
			"doctype": "Property Quotation", "customer": self.customer.name, "property_unit": self.unit_b.name,
		}).insert()
		self.addCleanup(frappe.delete_doc, "Property Quotation", quote.name, force=True, ignore_permissions=True)
		self.addCleanup(frappe.set_user, "Administrator")
		return quote

	def test_restricted_user_cannot_edit_a_record_whose_company_is_fetched(self):
		"""A quotation's company is fetched from its unit after Frappe's permission check, so
		submitting one's own company used to pass the check and still write to the other company."""
		quote = self._quotation_b()
		self.assertEqual(quote.company, self.company_b)

		def takeover():
			return frappe.client.set_value(
				"Property Quotation", quote.name, {"company": self.company_a, "status": "Rejected"}
			)

		with self.assertRaises(frappe.PermissionError):
			self.as_user(RESTRICTED_USER, takeover)
		self.assertEqual(frappe.db.get_value("Property Quotation", quote.name, "status"), "Draft")
		self.as_user(UNRESTRICTED_USER, frappe.client.set_value, "Property Quotation", quote.name, "status", "Sent")

	def test_restricted_user_cannot_create_records_in_another_company(self):
		def quote_on_b():
			return frappe.get_doc({
				"doctype": "Property Quotation", "customer": self.customer.name,
				"property_unit": self.unit_b.name, "company": self.company_a,
			}).insert()

		def agreement_on_b():
			return frappe.get_doc({
				"doctype": "Sales Agreement", "reservation": self.reservation_b.name,
				"company": self.company_a, "sale_price": 1,
			}).insert()

		for attempt in (quote_on_b, agreement_on_b):
			with self.subTest(attempt=attempt.__name__):
				with self.assertRaises(frappe.PermissionError) as raised:
					self.as_user(RESTRICTED_USER, attempt)
				# refused as "no access to the company", not by a business rule that names the
				# unit's price or status
				self.assertIn("You do not have access to company", str(raised.exception))
		self.assertFalse(frappe.db.exists("Sales Agreement", {"reservation": self.reservation_b.name}))

	def test_restricted_user_cannot_sign_an_agreement_onto_another_companys_reservation(self):
		"""A draft in the user's own company, signed with a posted copy that names company B's
		reservation and unit. On submit Frappe does not re-fetch the company, so its own checks pass."""
		from primeos.prime_os.testing import call_doc_method_as_api

		unit_a = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TSC-{frappe.generate_hash(length=6)}",
			"project": self.project_a.name, "company": self.company_a, "list_price": 1_000_000,
		}).insert()
		reservation_a = frappe.get_doc({
			"doctype": "Reservation", "property_unit": unit_a.name, "customer": self.customer.name,
			"reserved_on": today(), "expiry_date": add_days(today(), 14),
		}).insert()
		agreement = frappe.get_doc({
			"doctype": "Sales Agreement", "reservation": reservation_a.name, "sale_price": 1_000_000,
		}).insert()
		try:
			with self.assertRaises(frappe.PermissionError):
				self.as_user(
					RESTRICTED_USER, call_doc_method_as_api, agreement, "submit",
					{"reservation": self.reservation_b.name, "property_unit": self.unit_b.name},
				)
			self.assertEqual(frappe.db.get_value("Property Unit", self.unit_b.name, "status"), "Reserved")
			self.assertEqual(frappe.db.get_value("Reservation", self.reservation_b.name, "status"), "Active")
			self.assertEqual(frappe.db.get_value("Sales Agreement", agreement.name, "docstatus"), 0)
			# the same user signing their own company's agreement honestly still works
			self.as_user(RESTRICTED_USER, call_doc_method_as_api, agreement, "submit")
			self.assertEqual(frappe.db.get_value("Property Unit", unit_a.name, "status"), "Sold")
		finally:
			frappe.set_user("Administrator")
			doc = frappe.get_doc("Sales Agreement", agreement.name)
			if doc.docstatus == 1:
				doc.cancel()
			frappe.delete_doc("Sales Agreement", agreement.name, force=True, ignore_permissions=True)
			frappe.get_doc("Property Unit", unit_a.name).release(reservation_a.name)
			frappe.delete_doc("Reservation", reservation_a.name, force=True, ignore_permissions=True)
			frappe.delete_doc("Property Unit", unit_a.name, force=True, ignore_permissions=True)

	def test_restricted_user_cannot_act_on_another_companys_reservation(self):
		with self.assertRaises(frappe.PermissionError):
			self.as_user(RESTRICTED_USER, self.reservation_b.cancel_reservation)
		self.assertEqual(frappe.db.get_value("Reservation", self.reservation_b.name, "status"), "Active")

	def test_unrestricted_user_can_still_move_a_record_between_companies(self):
		def move():
			lead = frappe.get_doc("Lead", self.lead_b.name)
			lead.company = self.company_a
			lead.save()

		self.as_user(UNRESTRICTED_USER, move)
		self.assertEqual(frappe.db.get_value("Lead", self.lead_b.name, "company"), self.company_a)

	def test_lead_project_must_belong_to_the_leads_company(self):
		lead = frappe.get_doc("Lead", self.lead_b.name)
		lead.prime_project = self.project_a.name
		with self.assertRaises(frappe.ValidationError):
			lead.save()
		lead.reload()
		lead.prime_project = self.project_b.name
		lead.save()

	# --- the helper itself ---

	def test_allowed_companies(self):
		self.assertEqual(self.as_user(RESTRICTED_USER, allowed_companies), [self.company_a])
		self.assertIsNone(self.as_user(UNRESTRICTED_USER, allowed_companies))
		self.assertIsNone(allowed_companies())  # Administrator

	def test_company_scope_refuses_an_unassigned_company(self):
		self.assertEqual(self.as_user(RESTRICTED_USER, company_scope), [self.company_a])
		self.assertEqual(self.as_user(RESTRICTED_USER, company_scope, self.company_a), [self.company_a])
		with self.assertRaises(frappe.PermissionError):
			self.as_user(RESTRICTED_USER, company_scope, self.company_b)
		self.assertEqual(self.as_user(UNRESTRICTED_USER, company_scope, self.company_b), [self.company_b])

	# --- every report endpoint refuses an explicit other company ---

	def test_explicit_other_company_is_refused_everywhere(self):
		for fn in (
			dashboard.executive_summary,
			group_performance_report.summary,
			finance_report.group_summary,
			hr_report.headcount,
			hr_report.employee_directory,
			hr_report.pending_leave_applications,
			sales_agent_report.list_agents,
		):
			with self.subTest(fn=fn.__qualname__):
				with self.assertRaises(frappe.PermissionError):
					self.as_user(RESTRICTED_USER, fn, company=self.company_b)

	# --- the all-companies view contains only the user's own companies ---

	def test_dashboard_excludes_other_company(self):
		scoped = self.as_user(RESTRICTED_USER, dashboard.executive_summary)
		own = dashboard.executive_summary(company=self.company_a)
		for key in ("total_projects", "units_reserved", "unsold_inventory_value", "sales_pipeline_value"):
			self.assertEqual(scoped[key], own[key], key)
		everything = self.as_user(UNRESTRICTED_USER, dashboard.executive_summary)
		self.assertGreaterEqual(everything["unsold_inventory_value"] - scoped["unsold_inventory_value"], B_PRICE)

	def test_collections_exclude_other_company(self):
		pending = self.as_user(RESTRICTED_USER, collections_report.pending)
		self.assertFalse([r for r in pending if r["company"] != self.company_a])
		self.assertNotIn(self.plan_b.name, {r["plan"] for r in pending})
		monthly = self.as_user(RESTRICTED_USER, collections_report.monthly_commitments)
		self.assertNotIn(self.plan_b.name, {r["plan"] for r in monthly["rows"]})
		# an unrestricted user still sees it
		self.assertIn(self.plan_b.name, {r["plan"] for r in self.as_user(UNRESTRICTED_USER, collections_report.pending)})

	def test_group_performance_matches_own_company(self):
		scoped = self.as_user(RESTRICTED_USER, group_performance_report.summary)
		own = group_performance_report.summary(company=self.company_a)
		for key in ("sales_funnel", "collections", "construction", "headcount"):
			self.assertEqual(scoped[key], own[key], key)

	def test_finance_and_hr_breakdowns_list_only_own_company(self):
		finance = self.as_user(RESTRICTED_USER, finance_report.group_summary)
		self.assertEqual([r["company"] for r in finance["revenue_by_company"]], [self.company_a])
		hr = self.as_user(RESTRICTED_USER, hr_report.headcount)
		self.assertEqual([r["company"] for r in hr["headcount_by_company"]], [self.company_a])
		unrestricted = self.as_user(UNRESTRICTED_USER, hr_report.headcount)
		self.assertIn(self.company_b, [r["company"] for r in unrestricted["headcount_by_company"]])

	def test_crm_excludes_other_company(self):
		leads = self.as_user(RESTRICTED_USER, crm_report.list_leads)
		self.assertNotIn(self.lead_b.name, {r["name"] for r in leads})
		self.assertIn(self.lead_b.name, {r["name"] for r in self.as_user(UNRESTRICTED_USER, crm_report.list_leads)})

		# Customer is a group-wide master, so it stays listed, but not its other-company unit.
		def linked_units(user):
			rows = self.as_user(user, crm_report.list_customers)
			return next(r for r in rows if r["name"] == self.customer.name)["linked_units"]

		self.assertEqual(linked_units(RESTRICTED_USER), [])
		self.assertEqual(linked_units(UNRESTRICTED_USER), [self.unit_b.name])

	def test_sales_pipeline_summary_excludes_other_company(self):
		from primeos.sales_pipeline.pipeline import summary

		everything = self.as_user(UNRESTRICTED_USER, summary)
		own = self.as_user(RESTRICTED_USER, summary)
		# reservation_b is Active in company B: counted for the group, not for company A's user
		self.assertGreaterEqual(everything["active_reservations"], own["active_reservations"] + 1)
		self.assertGreaterEqual(
			self.as_user(UNRESTRICTED_USER, summary, company=self.company_b)["active_reservations"], 1
		)
		# a restricted user's figures are exactly their own company's
		self.assertEqual(own, {
			**self.as_user(UNRESTRICTED_USER, summary, company=self.company_a),
			"max_discount_percent": own["max_discount_percent"],
		})
		with self.assertRaises(frappe.PermissionError):
			self.as_user(RESTRICTED_USER, summary, company=self.company_b)
		self.assertEqual(self.as_user("Guest", summary)["active_reservations"], 0)

	def test_sales_agents_exclude_other_company(self):
		agents = self.as_user(RESTRICTED_USER, sales_agent_report.list_agents)
		self.assertNotIn(self.agent_b.name, {a["name"] for a in agents})
		with self.assertRaises(frappe.PermissionError):
			self.as_user(RESTRICTED_USER, sales_agent_report.agent_detail, self.agent_b.name)
		detail = self.as_user(UNRESTRICTED_USER, sales_agent_report.agent_detail, self.agent_b.name)
		self.assertEqual(detail["company"], self.company_b)

	def test_project_client_view_checks_the_record(self):
		with self.assertRaises(frappe.PermissionError):
			self.as_user(RESTRICTED_USER, get_project_client_view, self.project_b.name)
		view = self.as_user(RESTRICTED_USER, get_project_client_view, self.project_a.name)
		self.assertEqual(view["company"], self.company_a)


class TestDocMethodGates(FrappeTestCase):
	"""Frappe's run_doc_method only checks *read* on the document, so a whitelisted controller
	method that changes state must gate itself, or not be whitelisted at all."""

	def test_internal_unit_transitions_are_not_whitelisted(self):
		from primeos.property.doctype.property_unit.property_unit import PropertyUnit
		from primeos.sales_pipeline.doctype.reservation.reservation import Reservation

		for method in (PropertyUnit.reserve, PropertyUnit.release, PropertyUnit.mark_sold, Reservation.mark_converted):
			with self.subTest(method=method.__qualname__):
				with self.assertRaises(frappe.PermissionError):
					frappe.is_whitelisted(method)

	def test_user_facing_transitions_stay_whitelisted(self):
		from primeos.sales_pipeline.doctype.reservation.reservation import Reservation

		frappe.is_whitelisted(Reservation.cancel_reservation)
		frappe.is_whitelisted(Reservation.mark_expired)


def unittest_skip(reason):
	import unittest

	return unittest.SkipTest(reason)


class TestMyPermissions(FrappeTestCase):
	"""The UI asks this before showing an action button, so it must mirror Frappe's own answer."""

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_mirrors_role_permissions(self):
		from primeos.prime_os.access import my_permissions

		user = "test_perm_hint@primelands.test"
		if not frappe.db.exists("User", user):
			frappe.get_doc({
				"doctype": "User", "email": user, "first_name": "Perm Hint", "send_welcome_email": 0,
			}).insert(ignore_permissions=True)
		frappe.get_doc("User", user).add_roles("Sales Manager")
		frappe.set_user(user)
		out = my_permissions(frappe.as_json(["Lead", "Customer", "No Such Doctype"]))

		# ERPNext: a Sales Manager may create Leads but only read Customers.
		self.assertTrue(out["Lead"]["create"])
		self.assertTrue(out["Customer"]["read"])
		self.assertFalse(out["Customer"]["create"])
		self.assertFalse(out["Customer"]["write"])
		self.assertNotIn("No Such Doctype", out)

	def test_guest_gets_nothing(self):
		from primeos.prime_os.access import my_permissions

		frappe.set_user("Guest")
		out = my_permissions(frappe.as_json(["Lead"]))
		self.assertFalse(any(out["Lead"].values()))
