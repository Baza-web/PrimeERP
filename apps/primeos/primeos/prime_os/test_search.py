# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""The search in the top bar: finds by name, code, phone and email, and only what the person may read."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from primeos import plans
from primeos.prime_os import search
from primeos.property.test_studio import NO_ROLE, SALES_A, SALES_B, _user


class TestSearch(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		self.company, self.other = companies[0], companies[1]
		_user(SALES_A, ["Sales Executive"], self.company)
		_user(SALES_B, ["Sales Executive"], self.other)
		_user(NO_ROLE, [])
		self.tag = frappe.generate_hash(length=8)
		self.lead = frappe.get_doc({
			"doctype": "Lead", "first_name": "Nimal", "last_name": f"Zoysa{self.tag}", "company": self.company, "mobile_no": "077 555 01 02",
			"email_id": f"n.{self.tag}@example.com",
		}).insert().name

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def names(self, query, user=SALES_A, **args):
		frappe.set_user(user)
		try:
			return [r["name"] for g in search.find(query, **args) for r in g["rows"]]
		finally:
			frappe.set_user("Administrator")

	def test_by_name_email_and_any_way_of_writing_a_number(self):
		for query in (f"zoysa{self.tag}", f"ZOYSA{self.tag} nim", f"n.{self.tag}@example", self.lead, "0775550102", "+94 77 555 0102", "(077) 555-0102", "5550102"):
			self.assertIn(self.lead, self.names(query), query)
		self.assertNotIn(self.lead, self.names(f"zoysa{self.tag} kamal"))

	def test_signs_mean_themselves(self):
		for query in ("%%", "__", "%_%", "'; drop", "\\\\"):
			self.assertNotIn(self.lead, self.names(query), query)
		self.assertEqual(self.names("z"), [])
		self.assertEqual(self.names("  "), [])

	def test_an_address_with_an_underscore(self):
		frappe.db.set_value("Lead", self.lead, "email_id", f"nimal_{self.tag}@example.com")
		self.assertIn(self.lead, self.names(f"nimal_{self.tag}@example.com"))
		self.assertNotIn(self.lead, self.names(f"nimalx{self.tag}"))

	def test_the_card_tells_the_newest_contact_and_the_leads_own_quotation(self):
		customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": f"Became {self.tag}", "customer_type": "Individual", "lead_name": self.lead,
			"customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}), "territory": frappe.db.get_value("Territory", {"is_group": 0}),
		}).insert().name
		for i, (about_type, about, note) in enumerate((("Lead", self.lead, "older"), ("Customer", customer, "newer"))):
			frappe.get_doc({
				"doctype": "Buyer Contact", "name": f"T{i}-{self.tag}", "about_type": about_type, "about": about, "company": self.company, "how": "Call", "reached": 1, "note": note,
				"contacted_on": add_days(nowdate(), i - 2), "salesperson": SALES_A,
			}).db_insert()
		frappe.get_doc({
			"doctype": "Property Quotation", "name": f"TQ-{self.tag}", "lead": self.lead, "company": self.company, "status": "Sent", "property_unit": "T-9", "final_price": 5, "valid_till": add_days(nowdate(), 2),
		}).db_insert()
		frappe.set_user(SALES_A)
		facts = {f["label"]: f["value"] for f in search.card("Lead", self.lead)["facts"]}
		self.assertIn("newer", facts["Last contact"])
		self.assertIn("T-9", facts["Quotation"])

	def test_only_what_the_person_may_read(self):
		self.assertNotIn(self.lead, self.names(f"zoysa{self.tag}", SALES_B))
		self.assertNotIn(self.lead, self.names("0775550102", SALES_B))
		self.assertEqual(self.names(f"zoysa{self.tag}", NO_ROLE), [])
		frappe.set_user(SALES_B)
		with self.assertRaises(frappe.PermissionError):
			search.card("Lead", self.lead)
		with self.assertRaises(frappe.PermissionError):
			search.find("anything", company=self.company)
		with self.assertRaises(frappe.ValidationError):
			search.card("User", "Administrator")

	def test_a_customer_known_to_another_company_only(self):
		customer = frappe.get_doc({
			"doctype": "Customer", "customer_name": f"Holder {self.tag}", "customer_type": "Individual",
			"customer_group": frappe.db.get_value("Customer Group", {"is_group": 0}), "territory": frappe.db.get_value("Territory", {"is_group": 0}),
		}).insert().name
		hold = frappe.get_doc({"doctype": "Reservation", "name": f"T-{self.tag}", "customer": customer, "company": self.company, "status": "Active", "expiry_date": add_days(nowdate(), 2), "property_unit": "T-1"})
		hold.db_insert()
		self.assertIn(customer, self.names(f"holder {self.tag}"))
		self.assertNotIn(customer, self.names(f"holder {self.tag}", SALES_B))
		frappe.set_user(SALES_A)
		self.assertIn("Reserved", [f["label"] for f in search.card("Customer", customer)["facts"]])
		frappe.set_user(SALES_B)
		with self.assertRaises(frappe.PermissionError):
			search.card("Customer", customer)

	def test_the_card_of_a_buyer(self):
		frappe.set_user(SALES_A)
		card = search.card("Lead", self.lead)
		self.assertEqual(card["mobile"], "94775550102")
		self.assertIn("Phone", [f["label"] for f in card["facts"]])

	def test_what_the_subscription_closes_is_not_found(self):
		before, frappe.conf[plans.KEY] = frappe.conf.get(plans.KEY), "House"
		frappe.local.primeos_closed = None
		try:
			kinds = {g["doctype"] for g in search.find("a1") + search.find("prime")}
			self.assertFalse(kinds & {"Reservation", "Property Quotation", "Sales Agreement", "Sales Agent", "Project", "Land Parcel"})
		finally:
			frappe.conf[plans.KEY] = before
			frappe.local.primeos_closed = None
