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

	def test_cancel_reservation_needs_write(self):
		reservation = frappe.new_doc("Reservation")
		reservation.name = "TEST-SCOPE-NO-SUCH-RESERVATION"
		reservation.status = "Active"
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				reservation.cancel_reservation()
		finally:
			frappe.set_user("Administrator")


def unittest_skip(reason):
	import unittest

	return unittest.SkipTest(reason)
