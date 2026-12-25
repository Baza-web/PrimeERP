import json
import os
import re

import frappe
from frappe.tests.utils import FrappeTestCase

from primeos import plans
from primeos.prime_os.access import my_permissions

PERSON = "plans.owner.test@example.com"


class _Request:
	def __init__(self, path):
		self.path = path


class TestPlans(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.kept = frappe.conf.get(plans.KEY)
		self.request = getattr(frappe.local, "request", None)
		self.addCleanup(self._back)
		if not frappe.db.exists("User", PERSON):
			user = frappe.get_doc({
				"doctype": "User", "email": PERSON, "first_name": "Owner", "send_welcome_email": 0, "user_type": "System User",
			})
			user.flags.no_welcome_mail = True
			user.insert(ignore_permissions=True)
			user.add_roles("System Manager", "Sales Manager", "Land Manager", "Projects Manager")

	def _back(self):
		frappe.set_user("Administrator")
		frappe.conf[plans.KEY] = self.kept
		frappe.local.request = self.request
		frappe.form_dict.pop("cmd", None)
		frappe.db.rollback()

	def on(self, plan):
		frappe.conf[plans.KEY] = plan
		frappe.set_user(PERSON)

	def ask(self, path="", cmd=None):
		frappe.local.request = _Request(path)
		frappe.form_dict.cmd = cmd
		plans.check_request()

	def test_a_site_without_a_plan_has_everything(self):
		for none in (None, "", "Yearly"):
			self.on(none)
			self.assertEqual(plans.closed(), {"plan": None, "routes": [], "doctypes": [], "features": []})
			self.ask("/api/method/primeos.property.studio.projects")
			self.assertEqual(plans.query_conditions(PERSON, "Land Parcel"), "")

	def test_each_plan_has_what_the_smaller_one_has_and_more(self):
		off = [{f["key"] for f in plans.closed_features(p)} for p in plans.names()]
		for smaller, larger in zip(off, off[1:]):
			self.assertLess(larger, smaller)
		self.assertEqual(off[-1], set())
		self.assertIn("studio", off[-2])  # the Studio is in the largest plan only

	def test_the_calls_behind_a_closed_screen_are_refused_however_they_are_addressed(self):
		self.on("Tower")
		for path, cmd in (
			("/api/method/primeos.property.studio.projects", None), ("/api/v1/method/primeos.property.studio.building", None),
			("/", "primeos.property.studio.projects"), ("/api/method/primeos.prime_os.group_performance_report.summary", None),
		):
			self.assertRaises(plans.NotInPlan, self.ask, path, cmd)
		self.ask("/api/method/primeos.prime_os.collections_report.pending")
		always = "/api/method/primeos.prime_os.project_budget.is_cost_approver"
		self.assertRaises(plans.NotInPlan, self.ask, always, "primeos.property.studio.projects")
		self.on("House")
		self.assertRaises(plans.NotInPlan, self.ask, "/api/method/primeos.prime_os.collections.receive_payment")
		self.assertRaises(plans.NotInPlan, self.ask, "/api/method/primeos.prime_os.reminders.today")
		self.ask("/api/method/primeos.sales_pipeline.pipeline.summary")
		self.ask("/api/method/primeos.prime_os.project_budget.is_cost_approver")
		self.ask("/api/method/frappe.client.get_list")
		# the server's own work is not held
		frappe.set_user("Administrator")
		self.ask("/api/method/primeos.property.studio.projects")

	def test_the_records_of_a_closed_feature_are_out_of_reach_and_kept(self):
		company = frappe.db.get_value("Company", {"name": ["not like", "_Test%"]})
		owner = frappe.get_doc({"doctype": "Landowner", "owner_name": "Plans Test Owner", "company": company}).insert(ignore_permissions=True)
		self.on("Skyline")
		self.assertTrue(frappe.has_permission("Landowner", "read", owner))
		self.assertIn(owner.name, frappe.get_list("Landowner", pluck="name", limit=0))
		self.assertTrue(my_permissions(["Landowner"])["Landowner"]["create"])
		self.on("Tower")
		self.assertFalse(frappe.has_permission("Landowner", "read", owner))
		self.assertEqual(frappe.get_list("Landowner", pluck="name", limit=0), [])
		self.assertFalse(any(my_permissions(["Landowner"])["Landowner"].values()))
		self.assertRaises(
			frappe.PermissionError, frappe.get_doc({"doctype": "Landowner", "owner_name": "Another", "company": company}).insert,
		)
		self.assertTrue(frappe.db.exists("Landowner", owner.name))
		self.assertTrue(frappe.has_permission("Lead", "read"))  # what the plan has is untouched

	def test_a_second_company_needs_the_largest_plan(self):
		doc = frappe.new_doc("Company")
		self.on("Tower")
		self.assertRaises(plans.NotInPlan, plans.one_company, doc)
		self.on("Skyline")
		plans.one_company(doc)

	def test_the_plan_is_kept_in_the_sites_settings_file(self):
		path = frappe.get_site_path("site_config.json")
		with open(path) as f:
			before = f.read()
		try:
			self.assertEqual(plans.set_plan("Street"), {"plan": "Street"})
			with open(path) as f:
				self.assertEqual(json.load(f)[plans.KEY], "Street")
			self.assertRaises(frappe.ValidationError, plans.set_plan, "Palace")
			self.assertEqual(plans.set_plan(""), {"plan": None})
			with open(path) as f:
				self.assertNotIn(plans.KEY, json.load(f))
		finally:
			with open(path, "w") as f:
				f.write(before)
		self.assertNotIn(plans.set_plan, frappe.whitelisted)

	def test_the_list_names_only_things_that_exist(self):
		app = frappe.get_app_path("primeos")
		with open(os.path.join(app, "..", "frontend", "src", "router", "index.ts")) as f:
			routes = set(re.findall(r"path: '/prime-os/([a-z-]+)", f.read()))
		keys = set()
		for f in plans.listed()["features"]:
			keys.add(f["key"])
			self.assertIn(f["from"], plans.names())
			for route in f["routes"]:
				self.assertIn(route, routes)
			for doctype in f.get("doctypes") or []:
				self.assertTrue(frappe.db.exists("DocType", doctype), doctype)
		self.assertLessEqual(set(plans.METHODS), keys)
		for start in [m for ms in plans.METHODS.values() for m in ms] + list(plans.ALWAYS):
			module, _, name = start.rpartition(".")
			loaded = frappe.get_module(module)
			if name:
				self.assertTrue(hasattr(loaded, name), start)
