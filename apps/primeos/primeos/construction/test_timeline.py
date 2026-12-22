# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""A project's timeline (construction/timeline.py): overall progress, stage dates, who may see it."""

import json

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from primeos.construction import timeline
from primeos.property import studio
from primeos.property.test_studio import _user

READER_A = "test_timeline_reader_a@primelands.test"
READER_B = "test_timeline_reader_b@primelands.test"
SALES_A = "test_timeline_sales_a@primelands.test"
ENGINEER_A = "test_timeline_engineer_a@primelands.test"
NO_ROLE = "test_timeline_norole@primelands.test"


class TestTimeline(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		cls.company_a, cls.company_b = companies[0], companies[1]

	def setUp(self):
		frappe.set_user("Administrator")
		_user(READER_A, ["Projects User"], self.company_a)
		_user(READER_B, ["Projects User"], self.company_b)
		_user(SALES_A, ["Sales Executive"], self.company_a)
		_user(ENGINEER_A, ["Site Engineer"], self.company_a)
		_user(NO_ROLE, [])
		tag = frappe.generate_hash(length=6)
		self.made = []
		self.project = self.make({"doctype": "Project", "project_name": f"Test Timeline {tag}", "company": self.company_a})
		self.empty = self.make({"doctype": "Project", "project_name": f"Test Timeline Empty {tag}", "company": self.company_a})
		self.other = self.make({"doctype": "Project", "project_name": f"Test Timeline Other {tag}", "company": self.company_b})

	def tearDown(self):
		frappe.set_user("Administrator")
		for doc in reversed(self.made):
			if frappe.db.exists(doc.doctype, doc.name):
				frappe.delete_doc(doc.doctype, doc.name, force=True, ignore_permissions=True)

	def make(self, data):
		doc = frappe.get_doc(data).insert(ignore_permissions=True)
		self.made.append(doc)
		return doc

	def stage(self, sequence, title, **fields):
		return self.make({
			"doctype": "Construction Milestone", "project": self.project.name, "milestone_name": title,
			"sequence": sequence, **fields,
		})

	def as_user(self, user, fn, *args, **kwargs):
		frappe.set_user(user)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def test_stages_in_order_with_their_dates_and_state(self):
		late_target = add_days(nowdate(), -10)
		self.stage(2, "Structure", status="In Progress", percent_complete=40, target_date=late_target)
		self.stage(1, "Piling", status="Completed", percent_complete=60, target_date="2025-01-31", actual_completion_date="2025-02-10")
		self.stage(3, "Handover", target_date=add_days(nowdate(), 400))
		result = timeline.timeline(self.project.name)
		steps = result["milestones"]
		self.assertEqual([m["title"] for m in steps], ["Piling", "Structure", "Handover"])
		self.assertEqual(steps[0]["percent"], 100)  # a completed stage counts as all done
		self.assertEqual(steps[0]["completed_on"], "2025-02-10")
		self.assertEqual([m["overdue"] for m in steps], [False, True, False])
		self.assertEqual(result["current"], steps[1]["name"])
		self.assertEqual(result["completed"], 1)
		self.assertEqual(result["overdue"], 1)
		self.assertEqual(result["expected_completion"], add_days(nowdate(), 400))
		self.assertEqual(result["percent_complete"], round((100 + 40 + 0) / 3, 1))  # counted equally
		self.assertFalse(result["weighted"])
		self.assertFalse(result["is_sample_data"])

	def test_shares_of_the_project_weight_the_overall_progress(self):
		self.stage(1, "Structure", status="Completed", actual_completion_date=nowdate(), weight=60)
		self.stage(2, "Finishes", status="In Progress", percent_complete=50, weight=40)
		result = timeline.timeline(self.project.name)
		self.assertTrue(result["weighted"])
		self.assertEqual(result["percent_complete"], 80.0)  # 60% done + half of 40%
		# One stage without a share: every stage counts equally again.
		self.stage(3, "Handover")
		self.assertEqual(timeline.timeline(self.project.name)["percent_complete"], 50.0)

	def test_a_finished_project_shows_when_it_finished(self):
		self.stage(1, "Piling", status="Completed", target_date="2025-01-31", actual_completion_date="2025-02-10")
		self.stage(2, "Handover", status="Completed", target_date="2025-12-31", actual_completion_date="2025-11-30")
		result = timeline.timeline(self.project.name)
		self.assertTrue(result["finished"])
		self.assertEqual((result["expected_completion"], result["current"]), ("2025-11-30", None))

	def test_share_of_the_project_must_be_a_real_share(self):
		for weight in (-10, 101):
			with self.subTest(weight=weight), self.assertRaises(frappe.ValidationError):
				self.stage(1, "Piling", weight=weight)

	def test_a_sample_stage_becomes_real_once_staff_update_it(self):
		sample = self.stage(1, "Piling", status="In Progress", percent_complete=20, is_sample_data=1)
		sample.reload()
		self.assertTrue(sample.is_sample_data)
		sample.notes = "a note only"
		sample.save(ignore_permissions=True)
		self.assertTrue(frappe.db.get_value("Construction Milestone", sample.name, "is_sample_data"))
		sample.reload()
		sample.percent_complete = 45
		sample.save(ignore_permissions=True)
		self.assertFalse(frappe.db.get_value("Construction Milestone", sample.name, "is_sample_data"))

	def test_sample_stages_raise_no_overdue_alerts(self):
		from primeos import automation

		self.stage(1, "Piling", target_date=add_days(nowdate(), -5), is_sample_data=1)
		automation._alert_overdue_milestones()
		names = frappe.get_all(
			"Notification Log", filters={"document_type": "Construction Milestone"}, pluck="document_name"
		)
		self.assertNotIn(self.made[-1].name, names)

	def test_site_engineers_update_their_own_companys_stages_only(self):
		from frappe.client import set_value

		own = self.stage(1, "Piling", status="In Progress", percent_complete=10)
		other = self.make({
			"doctype": "Construction Milestone", "project": self.other.name, "milestone_name": "Elsewhere", "sequence": 1,
		})
		set_value_as = lambda user, name, values: self.as_user(  # noqa: E731
			user, set_value, "Construction Milestone", name, values
		)
		set_value_as(ENGINEER_A, own.name, {"percent_complete": 40})
		self.assertEqual(frappe.db.get_value("Construction Milestone", own.name, "percent_complete"), 40)
		with self.assertRaises(frappe.PermissionError):
			set_value_as(ENGINEER_A, other.name, {"percent_complete": 40})
		# A project reader sees the stages but cannot change them.
		with self.assertRaises(frappe.PermissionError):
			set_value_as(READER_A, own.name, {"percent_complete": 90})

		# Progress stays within 0 to 100, and only the sample loader may mark a stage as sample.
		with self.assertRaises(frappe.ValidationError):
			set_value_as(ENGINEER_A, own.name, {"percent_complete": 150})
		set_value_as(ENGINEER_A, own.name, {"is_sample_data": 1})
		self.assertFalse(frappe.db.get_value("Construction Milestone", own.name, "is_sample_data"))

		# Completing records the date; a completed stage cannot be reopened.
		set_value_as(ENGINEER_A, own.name, {"status": "Completed", "actual_completion_date": nowdate()})
		self.assertEqual(frappe.db.get_value("Construction Milestone", own.name, "percent_complete"), 100)
		with self.assertRaises(frappe.ValidationError):
			set_value_as(ENGINEER_A, own.name, {"status": "In Progress"})

	def test_site_engineers_see_their_own_companys_projects(self):
		"""The Construction screen reads the project's name and timeline as the engineer."""
		self.stage(1, "Piling", status="In Progress", percent_complete=30)
		self.assertEqual(
			self.as_user(ENGINEER_A, timeline.project_timeline, self.project.name)["percent_complete"], 30.0
		)
		names = self.as_user(ENGINEER_A, frappe.get_list, "Project", pluck="name", limit_page_length=0)
		self.assertIn(self.project.name, names)
		self.assertNotIn(self.other.name, names)
		with self.assertRaises(frappe.PermissionError):
			self.as_user(ENGINEER_A, timeline.project_timeline, self.other.name)
		self.assertFalse(self.as_user(ENGINEER_A, frappe.has_permission, "Project", "write", self.project.name))

	def test_site_engineers_file_progress_reports_for_their_company(self):
		report = {"doctype": "Site Progress Report", "report_date": nowdate(), "overall_percent_complete": 20}
		filed = self.as_user(
			ENGINEER_A,
			lambda: frappe.get_doc({**report, "project": self.project.name, "submitted_by": READER_A}).insert(),
		)
		self.made.append(filed)
		self.assertEqual(filed.submitted_by, ENGINEER_A)  # whoever filed it, not the name sent
		with self.assertRaises(frappe.PermissionError):
			self.as_user(ENGINEER_A, lambda: frappe.get_doc({**report, "project": self.other.name}).insert())

	def test_a_project_without_milestones_has_no_progress(self):
		result = timeline.timeline(self.empty.name)
		self.assertEqual((result["milestones"], result["percent_complete"], result["expected_completion"]), ([], None, None))

	def test_only_readers_of_the_project_see_its_timeline(self):
		self.stage(1, "Piling", status="In Progress", percent_complete=30)
		self.assertEqual(self.as_user(READER_A, timeline.project_timeline, self.project.name)["percent_complete"], 30.0)
		for user in (READER_B, NO_ROLE):
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				self.as_user(user, timeline.project_timeline, self.project.name)
		with self.assertRaises(frappe.DoesNotExistError):
			self.as_user(READER_A, timeline.project_timeline, "no such project")

	def test_progress_lists_only_projects_the_caller_may_read(self):
		self.stage(1, "Piling", status="In Progress", percent_complete=30)
		names = json.dumps([self.project.name, self.empty.name, "no such project"])
		self.assertEqual(
			self.as_user(READER_A, timeline.progress, names),
			{
				self.project.name: {"percent_complete": 30.0, "expected_completion": None, "is_sample_data": False},
				self.empty.name: {"percent_complete": None, "expected_completion": None, "is_sample_data": False},
			},
		)
		self.assertEqual(self.as_user(READER_B, timeline.progress, names), {})
		with self.assertRaises(frappe.ValidationError):
			timeline.progress("not a list")

	def test_buyers_see_the_progress_in_the_studio(self):
		# Sales staff see the project's progress through the Studio, without Construction access.
		self.stage(1, "Piling", status="In Progress", percent_complete=30, is_sample_data=1)
		result = self.as_user(SALES_A, studio.building, self.project.name)["timeline"]
		self.assertEqual((result["percent_complete"], result["is_sample_data"]), (30.0, True))
		self.assertEqual(self.as_user(SALES_A, studio.building, self.empty.name)["timeline"]["milestones"], [])
