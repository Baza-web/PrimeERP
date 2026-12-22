# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import nowdate

COMPANY = "Prime Lands Public Limited"


class TestLandParcel(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		for name in ("Test LP Owner A", "Test LP Owner B"):
			if not frappe.db.exists("Landowner", name):
				frappe.get_doc({"doctype": "Landowner", "owner_name": name, "company": COMPANY}).insert()

	def tearDown(self):
		for n in frappe.get_all("Project", filters={"project_name": ["like", "Test LP %"]}, pluck="name"):
			frappe.delete_doc("Project", n, force=1, ignore_permissions=True)
		for n in frappe.get_all("Land Parcel", filters={"parcel_name": ["like", "Test LP %"]}, pluck="name"):
			frappe.delete_doc("Land Parcel", n, force=1, ignore_permissions=True)
		for name in ("Test LP Owner A", "Test LP Owner B"):
			if frappe.db.exists("Landowner", name):
				frappe.delete_doc("Landowner", name, force=1, ignore_permissions=True)

	def make_parcel(self, **kwargs):
		defaults = {
			"doctype": "Land Parcel",
			"parcel_name": "Test LP — " + frappe.generate_hash(length=8),
			"company": COMPANY,
			"owners": [{"landowner": "Test LP Owner A", "share_percent": 100}],
		}
		defaults.update(kwargs)
		return frappe.get_doc(defaults)

	def test_owner_shares_must_sum_to_100(self):
		doc = self.make_parcel(owners=[{"landowner": "Test LP Owner A", "share_percent": 60}])
		self.assertRaises(frappe.ValidationError, doc.insert)

	def test_owner_shares_can_split_across_multiple_owners(self):
		doc = self.make_parcel(
			owners=[
				{"landowner": "Test LP Owner A", "share_percent": 60},
				{"landowner": "Test LP Owner B", "share_percent": 40},
			]
		)
		doc.insert()
		self.assertEqual(doc.status, "Prospecting")

	def test_at_least_one_owner_required(self):
		doc = self.make_parcel(owners=[])
		self.assertRaises(frappe.ValidationError, doc.insert)

	def test_acquired_requires_acquisition_fields(self):
		doc = self.make_parcel(status="Acquired")
		self.assertRaises(frappe.ValidationError, doc.insert)

	def test_acquired_with_fields_succeeds(self):
		doc = self.make_parcel(
			status="Acquired",
			acquisition_price=1_000_000,
			deed_reference="DEED-UT-1",
			acquisition_date=nowdate(),
		)
		doc.insert()
		self.assertEqual(doc.status, "Acquired")

	def test_cannot_reverse_out_of_acquired(self):
		doc = self.make_parcel(
			status="Acquired",
			acquisition_price=1_000_000,
			deed_reference="DEED-UT-2",
			acquisition_date=nowdate(),
		)
		doc.insert()
		doc.status = "Prospecting"
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_create_project_requires_acquired_status(self):
		doc = self.make_parcel()
		doc.insert()
		self.assertRaises(frappe.ValidationError, doc.create_project)

	def test_create_project_from_acquired_parcel(self):
		doc = self.make_parcel(
			status="Acquired",
			acquisition_price=2_000_000,
			deed_reference="DEED-UT-3",
			acquisition_date=nowdate(),
		)
		doc.insert()
		project_name = doc.create_project()
		project = frappe.get_doc("Project", project_name)
		self.assertEqual(project.company, COMPANY)
		self.assertEqual(project.land_parcel, doc.name)

		doc.reload()
		self.assertEqual(doc.linked_project, project_name)
		self.assertRaises(frappe.ValidationError, doc.create_project)

	def test_a_new_project_can_only_take_land_that_is_acquired_and_free(self):
		def project(parcel):
			return frappe.get_doc({
				"doctype": "Project", "project_name": "Test LP " + frappe.generate_hash(length=8),
				"company": COMPANY, "land_parcel": parcel,
			})

		not_bought = self.make_parcel().insert()
		self.assertRaises(frappe.ValidationError, project(not_bought.name).insert)

		bought = self.make_parcel(
			status="Acquired", acquisition_price=2_000_000, deed_reference="DEED-UT-4", acquisition_date=nowdate(),
		).insert()
		first = project(bought.name).insert()
		# the parcel remembers its project, so neither the form nor "Register as project" reuses it
		self.assertEqual(frappe.db.get_value("Land Parcel", bought.name, "linked_project"), first.name)
		self.assertRaises(frappe.ValidationError, project(bought.name).insert)
		bought.reload()
		self.assertRaises(frappe.ValidationError, bought.create_project)
		# saving the project again is not refused by its own parcel
		first.reload()
		first.notes = "saved again"
		first.save()

	def test_a_parcel_a_project_leaves_is_free_again(self):
		def bought(deed):
			return self.make_parcel(
				status="Acquired", acquisition_price=2_000_000, deed_reference=deed, acquisition_date=nowdate(),
			).insert()

		one, two = bought("DEED-UT-5"), bought("DEED-UT-6")
		project = frappe.get_doc({
			"doctype": "Project", "project_name": "Test LP " + frappe.generate_hash(length=8),
			"company": COMPANY, "land_parcel": one.name,
		}).insert()
		project.land_parcel = two.name
		project.save()
		self.assertIsNone(frappe.db.get_value("Land Parcel", one.name, "linked_project"))
		self.assertEqual(frappe.db.get_value("Land Parcel", two.name, "linked_project"), project.name)
		one.reload()
		self.assertTrue(one.create_project())
