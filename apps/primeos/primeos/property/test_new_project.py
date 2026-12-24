# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""Hiding a project (hidden.py) and entering the homes of a new one in one go (add_homes.py)."""

import json

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from primeos import automation
from primeos.prime_os import dashboard, documents_report, search
from primeos.property import add_homes, hidden, studio
from primeos.property.test_studio import SALES_A, SALES_B, _user
from primeos.sales_pipeline import answers

MANAGER = "np.manager@primeerp.test"


class TestNewProject(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		self.company, self.other = companies[0], companies[1]
		_user(SALES_A, ["Sales Executive"], self.company)
		_user(SALES_B, ["Sales Executive"], self.other)
		_user(MANAGER, ["Sales Manager"], self.company)
		self.tag = frappe.generate_hash(length=5).upper()
		self.project = frappe.get_doc({"doctype": "Project", "project_name": f"Ocean View {self.tag}", "company": self.company, "status": "Open"}).insert().name
		self.type = frappe.get_doc({"doctype": "Unit Type", "type_name": "2BR", "project": self.project, "kind": "Apartment", "size_sqft": 950, "bedrooms": 2, "unit_count": 1}).insert().name

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def add(self, user=MANAGER, apply=1, lines=None, **more):
		frappe.set_user(user)
		try:
			return add_homes.add(self.project, json.dumps(lines or [{"unit_type": self.type, "count": 2, "view": "Sea", "price": 100}, {"unit_type": self.type, "count": 1}]), prefix=self.tag, apply=apply, **more)
		finally:
			frappe.set_user("Administrator")

	def test_the_same_homes_on_each_floor(self):
		seen = self.add(apply=0, tower="Tower A", floor_from=0, floor_to=2)
		self.assertEqual((seen["homes"], seen["each"], seen["floors"], seen["added"], seen["first"], seen["last"]), (9, 3, 3, 0, f"{self.tag}-0001", f"{self.tag}-0203"))
		self.assertEqual(frappe.db.count("Property Unit", {"project": self.project}), 0)
		self.assertEqual(self.add(tower="Tower A", floor_from=0, floor_to=2)["added"], 9)
		home = frappe.get_doc("Property Unit", f"{self.tag}-0201")
		self.assertEqual((home.tower, home.floor_no, home.view, home.size_sqft, home.list_price, home.status, home.company), ("Tower A", "2", "Sea", 950, 100, "Available", self.company))
		self.assertFalse(home.is_sample_data or home.price_is_demo)
		self.assertEqual(frappe.db.get_value("Unit Type", self.type, "unit_count"), 9)
		# once more on a floor that has homes: it says so, and no code is used twice
		again = self.add(tower="tower a", floor_from=2)
		self.assertEqual((again["already"], again["first"], again["last"]), (3, f"{self.tag}-0204", f"{self.tag}-0206"))

	def test_houses_have_no_floor(self):
		done = self.add(lines=[{"unit_type": self.type, "count": 3}])
		self.assertEqual((done["added"], done["floors"], done["last"]), (3, 0, f"{self.tag}-003"))

	def test_a_sales_manager_can_finish_a_new_project(self):
		def sees(user):
			frappe.set_user(user)
			try:
				return self.project in [p["name"] for p in studio.projects()]
			finally:
				frappe.set_user("Administrator")

		# no homes yet: seen by who enters them, not by who only sells them
		self.assertEqual((sees(MANAGER), sees(SALES_A)), (True, False))
		frappe.set_user(MANAGER)
		look = studio.building(self.project)
		frappe.set_user("Administrator")
		self.assertEqual((look["units"], look["can_manage"]["unit"]), ([], True))
		self.add(floor_from=1)
		self.assertTrue(sees(SALES_A))

	def test_a_code_is_suggested_from_the_names(self):
		self.assertEqual(add_homes._prefix("\u0db4\u0dca", "", "PROJ-0009"), "PROJ0009")
		self.assertEqual(add_homes._prefix("Ocean View", "Tower A"), "OV-A")
		self.assertEqual(add_homes._prefix("Marina", ""), "MAR")

	def test_what_cannot_be_is_refused(self):
		for wrong in ({"floor_from": 3, "floor_to": 1}, {"floor_from": "x"}, {"lines": [{"unit_type": "nothing", "count": 1}]}, {"lines": [{"unit_type": self.type, "count": 5000}]}, {"lines": [{"unit_type": self.type, "count": 1, "price": -4}]}, {"lines": [{"unit_type": self.type, "count": 0}]}):
			with self.assertRaises(frappe.ValidationError, msg=str(wrong)):
				self.add(**wrong)
		for user in (SALES_A, SALES_B):
			with self.assertRaises(frappe.PermissionError):
				self.add(user)

	def test_a_hidden_project_and_its_homes_are_out_of_sight(self):
		self.add(floor_from=1)
		home, before = f"{self.tag}-0101", dashboard.executive_summary(self.company)

		def seen():
			frappe.set_user(SALES_A)
			try:
				return (
					self.project in [p["name"] for p in studio.projects()], home in frappe.get_list("Property Unit", pluck="name", limit_page_length=0),
					bool(search.find(self.tag)), bool(frappe.get_list("Unit Type", filters={"name": self.type})),
				)
			finally:
				frappe.set_user("Administrator")

		self.assertEqual(seen(), (True, True, True, True))
		frappe.set_user(SALES_A)
		with self.assertRaises(frappe.PermissionError):
			hidden.set_hidden(self.project, 1)
		self.assertEqual(hidden.listed(), [])
		frappe.set_user("Administrator")
		hidden.set_hidden(self.project, 1)
		self.assertEqual(seen(), (False, False, False, False))
		self.assertNotIn(self.project, frappe.get_list("Project", pluck="name", limit_page_length=0))
		self.assertIn(self.project, [p.name for p in hidden.listed()])
		self.assertIn(self.project, [p.name for p in hidden.project_names()])
		after = dashboard.executive_summary(self.company)
		self.assertEqual((after["total_projects"], after["units_available"], after["unsold_inventory_value"]), (before["total_projects"] - 1, before["units_available"] - 3, before["unsold_inventory_value"] - 200))
		# nothing is gone, and it comes back
		self.assertTrue(frappe.db.exists("Property Unit", home))
		hidden.set_hidden(self.project, 0)
		self.assertEqual(seen(), (True, True, True, True))

	def test_hidden_stages_raise_no_alert_but_stay_on_a_payment_plan(self):
		self.add(floor_from=1)
		stage = frappe.get_doc({"doctype": "Construction Milestone", "milestone_name": "Roof", "project": self.project, "company": self.company, "sequence": 1, "status": "In Progress", "target_date": "2020-01-01"}).insert().name
		file = frappe.get_doc({"doctype": "File", "file_name": f"{self.tag}.txt", "content": "x", "attached_to_doctype": "Construction Milestone", "attached_to_name": stage}).insert().name

		def told():
			with patch.object(automation, "enqueue_create_notification") as tell, patch.object(automation, "get_users_with_role", return_value=["Administrator"]):
				automation._alert_overdue_milestones()
			return (
				stage in [c.args[1]["document_name"] for c in tell.call_args_list], self.project in [p.name for p in answers.projects()],
				file in [d.name for d in documents_report.list_documents()],
			)

		self.assertEqual(told(), (True, True, True))
		hidden.set_hidden(self.project, 1)
		self.assertEqual(told(), (False, False, False))
		self.assertIn(stage, [s.name for s in hidden.stages()])

	def test_a_project_that_never_said_is_shown(self):
		frappe.db.set_value("Project", self.project, "is_active", None)
		self.assertIn(self.project, frappe.get_list("Project", pluck="name", limit_page_length=0))
