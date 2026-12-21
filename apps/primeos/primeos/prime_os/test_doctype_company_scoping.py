# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""Company scoping of doctypes that have no company of their own (DATABASE_ARCHITECTURE.md §7).

Reservation, Site Visit, Construction Milestone, Site Progress Report, Unit Type, Sales Target and
Payment Plan Template used to carry no Company link, so Frappe's User Permissions had nothing to
match on: a user restricted to company A could list and open company B's bookings, visits,
milestones and targets through the ordinary list API the screens use. Each now stores a `company`
derived from its unit / project / agent. ERPNext's Contract had the same gap and now carries a
mandatory, user-entered Company.
"""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from primeos.patches.backfill_derived_company import execute as backfill
from primeos.prime_os.test_company_scoping import RESTRICTED_USER, UNRESTRICTED_USER, _make_user

CAL = "Calendar Month from Agreement Date"


class TestDoctypeCompanyScoping(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		cls.company_a, cls.company_b = companies[0], companies[1]

	def setUp(self):
		frappe.set_user("Administrator")
		_make_user(RESTRICTED_USER)
		_make_user(UNRESTRICTED_USER)
		for name in frappe.get_all("User Permission", filters={"user": RESTRICTED_USER}, pluck="name"):
			frappe.delete_doc("User Permission", name, force=True, ignore_permissions=True)
		self.made = []
		self.make({
			"doctype": "User Permission", "user": RESTRICTED_USER, "allow": "Company", "for_value": self.company_a,
		}, ignore_permissions=True)

		tag = frappe.generate_hash(length=6)
		self.project_a = self.make({"doctype": "Project", "project_name": f"Test DCS A {tag}", "company": self.company_a})
		self.project_b = self.make({"doctype": "Project", "project_name": f"Test DCS B {tag}", "company": self.company_b})
		self.unit_type_b = self.make({
			"doctype": "Unit Type", "type_name": f"Test DCS Type {tag}", "project": self.project_b.name,
			"kind": "Apartment", "size_sqft": 700, "unit_count": 1,
		})
		self.unit_b = self.make({
			"doctype": "Property Unit", "unit_code": f"TDCS-{tag}", "project": self.project_b.name,
			"company": self.company_b, "unit_type": self.unit_type_b.name, "list_price": 5_000_000,
		})
		self.customer = self.make({
			"doctype": "Customer", "customer_name": f"Test DCS Customer {tag}", "customer_type": "Individual",
			"customer_group": frappe.get_all("Customer Group", filters={"is_group": 0}, pluck="name", limit=1)[0],
		})
		self.lead = self.make({"doctype": "Lead", "lead_name": f"Test DCS Lead {tag}"}, ignore_permissions=True)
		self.agent_b = self.make({
			"doctype": "Sales Agent", "agent_name": f"Test DCS Agent {tag}", "agent_type": "Internal Executive",
			"company": self.company_b,
		})

		# One record of each newly scoped doctype, all belonging to company B.
		self.b_records = {
			"Unit Type": self.unit_type_b,
			"Reservation": self.make({
				"doctype": "Reservation", "property_unit": self.unit_b.name, "customer": self.customer.name,
				"reserved_on": today(), "expiry_date": add_days(today(), 14),
			}),
			"Site Visit": self.make({
				"doctype": "Site Visit", "lead": self.lead.name, "project": self.project_b.name,
				"scheduled_on": today(),
			}),
			"Construction Milestone": self.make({
				"doctype": "Construction Milestone", "project": self.project_b.name,
				"milestone_name": f"Test DCS Milestone {tag}", "sequence": 1,
			}),
			"Site Progress Report": self.make({
				"doctype": "Site Progress Report", "project": self.project_b.name, "report_date": today(),
			}),
			"Sales Target": self.make({
				"doctype": "Sales Target", "sales_agent": self.agent_b.name, "period_start": today(),
				"period_end": add_days(today(), 30), "target_units": 1,
			}),
			"Payment Plan Template": self.make({
				"doctype": "Payment Plan Template", "template_name": f"Test DCS Template B {tag}",
				"project": self.project_b.name,
				"installments": [{"installment_no": 1, "period_label": "All", "percent_of_price": 100, "due_date_basis": CAL}],
			}),
			"Contract": self.make({
				"doctype": "Contract", "party_type": "Customer", "party_name": self.customer.name,
				"company": self.company_b, "contract_terms": "Test DCS terms",
			}),
		}
		self.group_template = self.make({
			"doctype": "Payment Plan Template", "template_name": f"Test DCS Template Group {tag}",
			"installments": [{"installment_no": 1, "period_label": "All", "percent_of_price": 100, "due_date_basis": CAL}],
		})

	def make(self, data, **insert_kwargs):
		doc = frappe.get_doc(data).insert(**insert_kwargs)
		self.made.append(doc)
		return doc

	def tearDown(self):
		frappe.set_user("Administrator")
		for doc in reversed(self.made):
			frappe.delete_doc(doc.doctype, doc.name, force=True, ignore_permissions=True)

	def as_user(self, user, fn, *args, **kwargs):
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def test_company_is_derived_from_the_parent_record(self):
		for doctype, doc in self.b_records.items():
			with self.subTest(doctype=doctype):
				self.assertEqual(frappe.db.get_value(doctype, doc.name, "company"), self.company_b)

	def test_restricted_user_cannot_list_other_company_records(self):
		for doctype, doc in self.b_records.items():
			with self.subTest(doctype=doctype):
				scoped = self.as_user(RESTRICTED_USER, frappe.get_list, doctype, pluck="name", limit_page_length=0)
				self.assertNotIn(doc.name, scoped)
				everything = self.as_user(UNRESTRICTED_USER, frappe.get_list, doctype, pluck="name", limit_page_length=0)
				self.assertIn(doc.name, everything)

	def test_restricted_user_cannot_open_other_company_records(self):
		for doctype, doc in self.b_records.items():
			with self.subTest(doctype=doctype):
				self.assertFalse(self.as_user(RESTRICTED_USER, frappe.has_permission, doctype, "read", doc.name))
				self.assertTrue(self.as_user(UNRESTRICTED_USER, frappe.has_permission, doctype, "read", doc.name))

	def test_restricted_user_cannot_create_into_another_company(self):
		attempts = [
			{"doctype": "Construction Milestone", "project": self.project_b.name, "milestone_name": "Test DCS X", "sequence": 9},
			{"doctype": "Site Progress Report", "project": self.project_b.name, "report_date": today()},
			{"doctype": "Site Visit", "lead": self.lead.name, "project": self.project_b.name, "scheduled_on": today()},
			{"doctype": "Sales Target", "sales_agent": self.agent_b.name, "period_start": today(),
				"period_end": add_days(today(), 30), "target_units": 1},
		]
		for data in attempts:
			with self.subTest(doctype=data["doctype"]):
				with self.assertRaises(frappe.PermissionError):
					self.as_user(RESTRICTED_USER, lambda: frappe.get_doc(data).insert())

	def test_caller_cannot_choose_the_company(self):
		def create(**extra):
			return frappe.get_doc({
				"doctype": "Construction Milestone", "project": self.project_a.name,
				"milestone_name": "Test DCS Own " + frappe.generate_hash(length=4), "sequence": 1, **extra,
			}).insert()

		# A restricted user saving into their own company works, with the company filled in...
		own = self.as_user(RESTRICTED_USER, create)
		self.made.append(own)
		self.assertEqual(own.company, self.company_a)
		# ...naming another company is refused outright...
		with self.assertRaises(frappe.PermissionError):
			self.as_user(RESTRICTED_USER, create, company=self.company_b)
		# ...and even an unrestricted caller's value is replaced by the project's, so the field
		# can never be used to file a record under the wrong company.
		overwritten = self.as_user(UNRESTRICTED_USER, create, company=self.company_b)
		self.made.append(overwritten)
		self.assertEqual(overwritten.company, self.company_a)

	def test_contract_requires_a_company(self):
		with self.assertRaises(frappe.MandatoryError):
			frappe.get_doc({
				"doctype": "Contract", "party_type": "Customer", "party_name": self.customer.name,
				"contract_terms": "Test DCS terms",
			}).insert()

	def test_group_wide_template_stays_visible_to_everyone(self):
		self.assertFalse(self.group_template.company)
		scoped = self.as_user(RESTRICTED_USER, frappe.get_list, "Payment Plan Template", pluck="name", limit_page_length=0)
		self.assertIn(self.group_template.name, scoped)
		self.assertNotIn(self.b_records["Payment Plan Template"].name, scoped)

	def test_backfill_patch_fills_blank_companies(self):
		derived = {dt: doc for dt, doc in self.b_records.items() if dt != "Contract"}  # Contract's is entered
		for doctype, doc in derived.items():
			frappe.db.set_value(doctype, doc.name, "company", None, update_modified=False)
		backfill()
		for doctype, doc in derived.items():
			with self.subTest(doctype=doctype):
				self.assertEqual(frappe.db.get_value(doctype, doc.name, "company"), self.company_b)
		self.assertFalse(frappe.db.get_value("Payment Plan Template", self.group_template.name, "company"))
