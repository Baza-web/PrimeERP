# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""Loading the sample data and taking it away again (primeos.demo). Everything happens in the
test's own transaction, which is rolled back: sample data really on this site stays as it is."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from primeos import automation, demo
from primeos.demo import data, registry
from primeos.prime_os import branding


def table_counts():
	"""How many rows each table of the site has. Not the framework's own logs, which other
	processes of the site write to meanwhile."""
	tables = frappe.db.sql_list(
		"select table_name from information_schema.tables where table_schema = database() and table_type = 'BASE TABLE'"
	)
	skip = {"tabError Log", "tabScheduled Job Log", "tabRQ Job", "__global_search", "tabSessions", "tabActivity Log"}
	return {t: frappe.db.sql(f"select count(*) from `{t}`")[0][0] for t in tables if t not in skip}


def series():
	"""Where each numbering stands. Not the nameless one, which all "format:" names (RES-2026-…,
	QTN-2026-…) share: Frappe never takes that one back, whatever is deleted."""
	return dict(frappe.db.sql("select name, current from `tabSeries` where name != ''"))


def states_of_email():
	return set(frappe.get_all("Employee", filters={"name": ["in", list(demo.names("Employee"))], "personal_email": ["is", "set"]}, pluck="personal_email"))


class TestDemo(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.site = frappe.local.site
		off = patch("primeos.tenant_setup.is_platform_site", return_value=False)
		off.start()
		self.addCleanup(off.stop)

	def test_it_goes_on_once_and_comes_off_without_a_trace(self):
		if registry.loaded():
			demo.remove(confirm=self.site, discard_edits=1)
		for job in data.EMPLOYEES:  # job titles are kept when the sample goes
			if not frappe.db.exists("Designation", job[5]):
				frappe.get_doc({"doctype": "Designation", "designation_name": job[5]}).insert()
		reminders = frappe.db.get_single_value("HR Settings", "send_birthday_reminders")
		rows, numbers = table_counts(), series()
		mails = frappe.db.count("Email Queue")

		self.assertRaises(frappe.ValidationError, demo.load)
		self.assertRaises(frappe.ValidationError, demo.load, confirm="another.site")
		got = demo.load(confirm=self.site)
		self.assertGreater(got["records"], 250)
		self.assertRaises(frappe.ValidationError, demo.load, confirm=self.site)
		self.assertTrue(branding.get()["sample_data"])
		self.assertEqual(frappe.db.count("Email Queue"), mails)

		self._the_states_are_varied()
		self._nobody_is_chased_for_a_sample_payment()
		self._what_people_did_since_is_not_thrown_away()
		self._a_real_record_with_a_sample_number_is_left_alone()
		self.assertFalse(frappe.utils.cint(frappe.db.get_single_value("HR Settings", "send_birthday_reminders")))
		self.assertEqual(states_of_email(), set())

		self.assertRaises(frappe.ValidationError, demo.remove, confirm="another.site")
		demo.remove(confirm=self.site)
		left = {t: n - rows.get(t, 0) for t, n in table_counts().items() if n != rows.get(t, 0)}
		# Frappe takes a deleted record's versions with it, also one left by an older record of the same number
		if left.get("tabVersion", 0) < 0:
			del left["tabVersion"]
		self.assertEqual(left, {})
		self.assertEqual(series(), numbers)
		self.assertEqual(frappe.db.get_single_value("HR Settings", "send_birthday_reminders"), reminders)
		self.assertFalse(branding.get()["sample_data"])
		self.assertRaises(frappe.ValidationError, demo.remove, confirm=self.site)

	def _the_states_are_varied(self):
		from primeos.prime_os.payment_plan_utils import installment_status

		def states(doctype, field):
			return set(frappe.get_all(doctype, filters={"name": ["in", list(demo.names(doctype))]}, pluck=field))

		self.assertLessEqual({"Active", "Expired", "Cancelled", "Converted"}, states("Reservation", "status"))
		self.assertLessEqual({"Available", "Reserved", "Sold", "Handed Over"}, states("Property Unit", "status"))
		self.assertLessEqual({1, 2}, states("Sales Agreement", "docstatus"))
		self.assertEqual({None}, states("Employee", "user_id"))
		due = {
			installment_status(r) for r in frappe.get_all(
				"Payment Plan Installment Row", filters={"parent": ["in", list(demo.names("Sale Payment Plan"))]},
				fields=["amount", "paid_amount", "due_date"],
			)
		}
		self.assertLessEqual({"Paid", "Partially Paid", "Overdue"}, due)
		for lead in frappe.get_all("Lead", filters={"name": ["in", list(demo.names("Lead"))]}, fields=["email_id", "mobile_no"]):
			self.assertTrue((lead.email_id or "@example.com").endswith("@example.com"))
			self.assertTrue((lead.mobile_no or "077 000").startswith("077 000"))
		used = {c for d in ("Project", "Property Unit", "Employee") for c in states(d, "company")}
		self.assertFalse([c for c in used if c.startswith("_Test")])

	def _nobody_is_chased_for_a_sample_payment(self):
		plans, told = demo.names("Sale Payment Plan"), []
		with patch.object(automation, "enqueue_create_notification", lambda users, doc, **kw: told.append(doc)), \
				patch.object(automation, "get_users_with_role", return_value=["someone@example.test"]):
			automation.run_daily_alerts()
		rows = set(frappe.get_all("Payment Plan Installment Row", filters={"parent": ["in", list(plans)]}, pluck="name"))
		self.assertFalse(rows & {d["document_name"] for d in told})
		self.assertFalse(demo.names("Construction Milestone") & {d["document_name"] for d in told})

	def _a_real_record_with_a_sample_number_is_left_alone(self):
		"""The last sample one is deleted by hand, and the next real one is given its number."""
		rows = registry.records()
		row = next(r for r in rows if r.reference_doctype == "Lead")
		there = registry.still_there(rows)[0]
		self.assertEqual(len(there), len(rows))
		made = frappe.db.get_value("Lead", row.reference_name, "creation")
		frappe.db.set_value("Lead", row.reference_name, "creation", "2031-01-01 00:00:00", update_modified=False)
		have, gone = registry.still_there(registry.records())
		self.assertNotIn(row.reference_name, [r.reference_name for r in have if r.reference_doctype == "Lead"])
		self.assertEqual(gone, [f"Lead {row.reference_name}"])
		frappe.db.set_value("Lead", row.reference_name, "creation", made, update_modified=False)
		self.assertEqual(registry.still_there(registry.records())[1], [])

	def _what_people_did_since_is_not_thrown_away(self):
		"""A sample record a person has changed, or tied a record of their own to, stops it."""
		agent = sorted(demo.names("Sales Agent"))[0]
		kept = frappe.db.get_value("Sales Agent", agent, ["modified", "modified_by"])
		frappe.db.set_value(
			"Sales Agent", agent, {"modified": frappe.utils.now(), "modified_by": "someone@example.test"}, update_modified=False
		)
		with self.assertRaises(frappe.ValidationError) as stop:
			demo.remove(confirm=self.site)
		self.assertIn(agent, str(stop.exception))
		frappe.db.set_value("Sales Agent", agent, {"modified": kept[0], "modified_by": kept[1]}, update_modified=False)

		target = frappe.get_doc({
			"doctype": "Sales Target", "sales_agent": agent, "period_start": "2031-01-01", "period_end": "2031-01-31",
			"target_units": 1,
		}).insert()
		with self.assertRaises(frappe.ValidationError) as stop:
			demo.remove(confirm=self.site, discard_edits=1)  # a real record is never let go
		self.assertIn(target.name, str(stop.exception))
		target.delete()
		frappe.db.delete("Deleted Document", {"deleted_name": target.name, "deleted_doctype": "Sales Target"})
		# the framework's own "Deleted" note, which carries no record name
		frappe.db.delete("Comment", {"reference_doctype": "Sales Target", "creation": [">=", target.creation]})

		# leave or attendance tried out on somebody made up goes with them, and holds nothing up
		person = sorted(demo.names("Employee"))[0]
		tried = frappe.get_doc({
			"doctype": "Attendance", "name": "Tried out", "employee": person, "status": "Present", "docstatus": 1,
			"attendance_date": frappe.utils.nowdate(), "company": frappe.db.get_value("Employee", person, "company"),
		})
		tried.db_insert()

	def test_it_stays_off_the_platforms_site_and_needs_the_server(self):
		with patch("primeos.tenant_setup.is_platform_site", return_value=True):
			self.assertRaises(frappe.ValidationError, demo.load, confirm=self.site)
		frappe.set_user("Guest")
		self.assertRaises(frappe.PermissionError, demo.load, confirm=self.site)
		self.assertRaises(frappe.PermissionError, demo.remove, confirm=self.site)
		frappe.set_user("Administrator")
		for fn in (demo.load, demo.remove, demo.status):
			self.assertNotIn(fn, frappe.whitelisted)

	def test_every_name_in_it_is_made_up_and_every_address_goes_nowhere(self):
		text = open(data.__file__).read()
		self.assertNotRegex(text, r"@(?!example\.(com|test))[a-z]")
