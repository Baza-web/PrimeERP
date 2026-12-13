# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

COMPANY = "Prime Lands Public Limited"


class TestConstructionMilestone(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.project = frappe.get_doc(
			{"doctype": "Project", "project_name": "Test CM Project — " + frappe.generate_hash(length=8), "company": COMPANY}
		).insert()

	def tearDown(self):
		for n in frappe.get_all(
			"Construction Milestone", filters={"milestone_name": ["like", "Test CM %"]}, pluck="name"
		):
			frappe.delete_doc("Construction Milestone", n, force=1, ignore_permissions=True)
		frappe.delete_doc("Project", self.project.name, force=1, ignore_permissions=True)

	def make_milestone(self, **kwargs):
		defaults = {
			"doctype": "Construction Milestone",
			"project": self.project.name,
			"milestone_name": "Test CM — " + frappe.generate_hash(length=8),
			"sequence": 1,
			"target_date": add_days(nowdate(), 30),
		}
		defaults.update(kwargs)
		return frappe.get_doc(defaults)

	def test_default_status_is_pending(self):
		doc = self.make_milestone()
		doc.insert()
		self.assertEqual(doc.status, "Pending")

	def test_completed_requires_actual_completion_date(self):
		doc = self.make_milestone(status="Completed")
		self.assertRaises(frappe.ValidationError, doc.insert)

	def test_completed_with_date_succeeds(self):
		doc = self.make_milestone(status="Completed", actual_completion_date=nowdate())
		doc.insert()
		self.assertEqual(doc.status, "Completed")

	def test_cannot_reverse_out_of_completed(self):
		doc = self.make_milestone(status="Completed", actual_completion_date=nowdate())
		doc.insert()
		doc.status = "In Progress"
		self.assertRaises(frappe.ValidationError, doc.save)
