# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""The Management Panel (prime_os/watch.py): what counts as coming up, waiting and missed, who sees
it, and who is told, once, when work is missed."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_to_date, now_datetime, nowdate

from primeos.prime_os import watch
from primeos.property.test_studio import NO_ROLE, SALES_A, SALES_B, _user

MANAGER = "test_watch_manager@primelands.test"
ADMIN = "test_watch_admin@primelands.test"


class TestWatch(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
		self.company = companies[0]
		_user(SALES_A, ["Sales Executive"], companies[0])
		_user(SALES_B, ["Sales Executive"], companies[1])
		_user(MANAGER, ["Sales Manager"], companies[0])
		_user(ADMIN, ["System Manager"])
		_user(NO_ROLE, [])
		# only this test's records are in play
		for doctype, field in (("Site Visit", "status"), ("Lead", "status")):
			frappe.db.sql(f"update `tab{doctype}` set `{field}` = 'Cancelled' where `{field}` in ('Requested', 'Scheduled')" if doctype == "Site Visit" else "update `tabLead` set status = 'Replied' where status in ('Lead', 'Open')")
		frappe.db.delete("Watch Alert")
		frappe.db.delete("Notification Log")
		settings = frappe.get_doc("Watch Settings")
		settings.update({"quiet": 0, "escalate_after": 2, "rules": []})
		settings.save()
		tag = self.tag = frappe.generate_hash(length=6)
		self.project = frappe.get_doc({"doctype": "Project", "project_name": f"Test Watch {tag}", "company": self.company}).insert()
		self.unit = frappe.get_doc({
			"doctype": "Property Unit", "unit_code": f"TW-{tag}", "project": self.project.name, "company": self.company, "floor_no": "1",
		}).insert()
		self.agent = frappe.get_doc({
			"doctype": "Sales Agent", "agent_name": f"Agent {tag}", "user": SALES_A, "company": self.company, "is_active": 1,
			"agent_type": "Internal Executive",
		}).insert()
		self.lead = frappe.get_doc({
			"doctype": "Lead", "first_name": f"Kumari {tag}", "company": self.company, "status": "Replied",
		}).insert()

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def visit(self, status="Requested", asked_days_ago=0, on=None):
		doc = frappe.get_doc({
			"doctype": "Site Visit", "lead": self.lead.name, "property_unit": self.unit.name, "project": self.project.name,
			"scheduled_on": on or add_to_date(now_datetime(), days=5), "status": status, "conducted_by": self.agent.name,
		}).insert()
		if asked_days_ago:
			frappe.db.set_value("Site Visit", doc.name, "requested_on", add_to_date(now_datetime(), days=-asked_days_ago), update_modified=False)
		return doc

	def rule(self, key, user=SALES_A, **more):
		frappe.set_user(user)
		data = watch.panel(**more)
		frappe.set_user("Administrator")
		return next((r for d in data["departments"] for r in d["rules"] if r["key"] == key), None), data

	def told(self, user):
		return frappe.get_all("Notification Log", filters={"for_user": user}, pluck="subject")

	# ---- what counts as what

	def test_states_by_date(self):
		today = nowdate()
		day = lambda n: add_days(today, n)
		self.assertEqual(watch.state("since", day(0), 2, today=today), ("waiting", 0))
		self.assertEqual(watch.state("since", day(-2), 2, today=today), ("waiting", 2))
		self.assertEqual(watch.state("since", day(-3), 2, today=today), ("missed", 3))
		self.assertEqual(watch.state("due", day(4), 0, 3, today), (None, -4))
		self.assertEqual(watch.state("due", day(3), 0, 3, today), ("soon", -3))
		self.assertEqual(watch.state("due", day(0), 0, 3, today), ("soon", 0))
		self.assertEqual(watch.state("due", day(-1), 0, 3, today), ("missed", 1))
		self.assertEqual(watch.state("due", day(-1), 1, 3, today), ("waiting", 1))
		self.assertEqual(watch.state("due", day(-2), 1, 3, today), ("missed", 2))
		self.assertEqual(watch.state("due", None, 1, 3, today), (None, 0))

	def test_a_visit_request_waits_and_is_then_missed(self):
		fresh = self.visit()
		rule, data = self.rule("visit_requests")
		self.assertEqual((rule["waiting"], rule["missed"]), (1, 0))
		self.assertEqual([(i["name"], i["mine"], i["title"]) for i in rule["items"]], [(fresh.name, True, self.lead.lead_name)])
		self.assertIn(self.unit.unit_code, rule["items"][0]["detail"])
		self.assertEqual([i["name"] for i in data["mine"]], [fresh.name])
		old = self.visit(asked_days_ago=2)
		rule, data = self.rule("visit_requests")
		self.assertEqual((rule["waiting"], rule["missed"]), (1, 1))
		self.assertEqual(rule["items"][0]["name"], old.name)  # the missed one first
		self.assertEqual(next(d for d in data["departments"] if d["key"] == "sales")["missed"], 1)
		# asked for a day that has come already
		frappe.db.set_value("Site Visit", fresh.name, "scheduled_on", add_to_date(now_datetime(), hours=-2))
		self.assertEqual(self.rule("visit_requests")[0]["missed"], 2)

	def test_a_visit_is_coming_up_then_waits_for_its_outcome(self):
		self.visit("Scheduled", on=add_to_date(now_datetime(), days=1))
		self.visit("Scheduled", on=add_to_date(now_datetime(), days=9))
		self.visit("Scheduled", on=add_to_date(now_datetime(), days=-1))
		self.visit("Scheduled", on=add_to_date(now_datetime(), days=-4))
		rule, _data = self.rule("visit_outcomes")
		self.assertEqual((rule["soon"], rule["waiting"], rule["missed"]), (1, 1, 1))

	# ---- who sees it

	def test_each_person_sees_their_own_companies_and_what_they_may_read(self):
		self.visit(asked_days_ago=3)
		self.assertEqual(self.rule("visit_requests", MANAGER)[0]["missed"], 1)
		rule, data = self.rule("visit_requests", SALES_B)
		self.assertEqual((rule["missed"], data["mine"]), (0, []))
		rule, data = self.rule("visit_requests", NO_ROLE)
		self.assertIsNone(rule)
		self.assertEqual(data["departments"], [])
		frappe.set_user(SALES_B)
		self.assertRaises(frappe.PermissionError, watch.panel, self.company)
		self.assertEqual(watch.items("visit_requests")["items"], [])
		frappe.set_user(NO_ROLE)
		self.assertRaises(frappe.PermissionError, watch.items, "visit_requests")
		frappe.set_user(SALES_A)
		self.assertRaises(frappe.ValidationError, watch.items, "no_such")
		listed = watch.items("visit_requests")
		self.assertEqual((listed["total"], listed["days"], listed["off"]), (1, 1, False))

	def test_a_manager_is_asked_only_when_nobody_is_named(self):
		visit = self.visit(asked_days_ago=3)
		self.assertEqual(self.rule("visit_requests", MANAGER)[1]["mine"], [])
		frappe.db.set_value("Site Visit", visit.name, "conducted_by", None)
		self.assertEqual([i["name"] for i in self.rule("visit_requests", MANAGER)[1]["mine"]], [visit.name])

	# ---- who is told

	def test_the_person_responsible_is_told_once_then_their_manager(self):
		visit = self.visit(asked_days_ago=3)
		self.visit()  # waiting, not missed: nobody is told
		watch.notify()
		watch.notify()
		self.assertEqual(len(self.told(SALES_A)), 1)
		self.assertIn(self.lead.lead_name, self.told(SALES_A)[0])
		self.assertEqual(self.told(MANAGER), [])
		self.assertEqual(frappe.db.get_value("Notification Log", {"for_user": SALES_A}, ["document_type", "document_name"]), ("Site Visit", visit.name))
		# two days on and still not confirmed
		frappe.db.set_value("Watch Alert", {"reference_name": visit.name, "level": 1}, "creation", add_to_date(now_datetime(), days=-2), update_modified=False)
		watch.notify()
		watch.notify()
		self.assertEqual(len(self.told(SALES_A)), 1)
		self.assertEqual(len(self.told(MANAGER)), 1)
		self.assertTrue(self.told(MANAGER)[0].startswith("Still not done."))
		self.assertTrue(frappe.db.get_single_value("Watch Settings", "last_run"))

	def test_work_done_is_forgotten_and_a_later_miss_is_told_again(self):
		visit = self.visit(asked_days_ago=3)
		watch.notify()
		frappe.db.set_value("Site Visit", visit.name, "status", "Scheduled")
		watch.notify()
		self.assertFalse(frappe.db.exists("Watch Alert", {"reference_name": visit.name}))
		frappe.db.set_value("Site Visit", visit.name, "status", "Requested")
		watch.notify()
		self.assertEqual(len(self.told(SALES_A)), 2)

	def test_with_nobody_named_those_who_hold_the_role_in_that_company_are_told(self):
		visit = self.visit(asked_days_ago=3)
		frappe.db.set_value("Site Visit", visit.name, "conducted_by", None)
		_user("test_watch_other_manager@primelands.test", ["Sales Manager"], frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")[1])
		watch.notify()
		self.assertEqual(len(self.told(MANAGER)), 1)
		self.assertEqual(self.told("test_watch_other_manager@primelands.test"), [])
		self.assertEqual(self.told(SALES_A), [])

	def test_nobody_is_told_of_sample_records_or_when_it_is_switched_off(self):
		visit = self.visit(asked_days_ago=3)
		frappe.get_doc({"doctype": "Demo Record", "reference_doctype": "Site Visit", "reference_name": visit.name}).insert(ignore_permissions=True)
		watch.notify()
		self.assertEqual(self.told(SALES_A), [])
		rule, _data = self.rule("visit_requests")
		self.assertEqual((rule["missed"], rule["items"][0]["sample"]), (1, True))
		frappe.db.delete("Demo Record", {"reference_name": visit.name})
		frappe.set_user(ADMIN)
		watch.set_telling(quiet=1)
		watch.notify()
		self.assertEqual(self.told(SALES_A), [])
		watch.set_telling(quiet=0, escalate_after=0)
		watch.set_rule("visit_requests", off=1)
		watch.notify()
		self.assertEqual(self.told(SALES_A), [])
		self.assertIsNone(self.rule("visit_requests")[0])
		# it can be switched on again from the panel, by whoever may set it
		self.assertEqual([r["key"] for r in self.rule("visit_requests", ADMIN)[1]["off"]], ["visit_requests"])
		self.assertEqual(self.rule("visit_requests", MANAGER)[1]["off"], [])
		frappe.set_user(ADMIN)
		watch.set_rule("visit_requests", off=0)
		watch.notify()
		# with no days between, the manager hears in the same hour
		self.assertEqual((len(self.told(SALES_A)), len(self.told(MANAGER))), (1, 1))

	def test_a_manager_waits_two_days_until_the_business_sets_its_own(self):
		frappe.db.delete("Singles", {"doctype": "Watch Settings"})
		frappe.clear_document_cache("Watch Settings", "Watch Settings")
		visit = self.visit(asked_days_ago=3)
		watch.notify()  # writes the time of the check, and nothing else
		watch.notify()
		self.assertEqual((len(self.told(SALES_A)), self.told(MANAGER)), (1, []))
		frappe.set_user(ADMIN)
		self.assertEqual(watch.panel()["escalate_after"], 2)
		self.assertEqual(watch.set_rule("visit_requests", 4)["days"], 4)
		self.assertEqual(frappe.db.get_single_value("Watch Settings", "escalate_after"), 2)
		self.assertTrue(visit.name)

	def test_nobody_hears_of_a_record_they_may_not_open(self):
		visit = self.visit(asked_days_ago=3)
		# the person named has moved to another company: those who hold the role there now hear of it
		frappe.db.delete("User Permission", {"user": SALES_A})
		_user(SALES_A, ["Sales Executive"], frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")[1])
		watch.notify()
		self.assertEqual((self.told(SALES_A), len(self.told(MANAGER))), ([], 1))
		rule, row, known = watch.BY_KEY["visit_requests"], frappe._dict(name=visit.name, company=None), {}
		# a record of no company is for those who see every company
		self.assertFalse(watch._may(rule, row, MANAGER, known))
		self.assertFalse(watch._may(rule, frappe._dict(name=visit.name, company=self.company), NO_ROLE, known))

	def test_many_new_misses_come_as_one_notice(self):
		for _n in range(watch.FEW + 1):
			self.visit(asked_days_ago=3)
		watch.notify()
		watch.notify()
		self.assertEqual(len(self.told(SALES_A)), 1)
		self.assertIn(f"{watch.FEW + 1} records", self.told(SALES_A)[0])
		self.assertEqual(frappe.db.count("Watch Alert", {"rule": "visit_requests", "level": 1}), watch.FEW + 1)

	def test_switching_telling_off_and_on_does_not_tell_twice(self):
		self.visit(asked_days_ago=3)
		watch.notify()
		watch.set_telling(quiet=1)
		watch.notify()
		watch.set_telling(quiet=0)
		watch.set_rule("visit_requests", off=1)
		watch.notify()
		watch.set_rule("visit_requests", off=0)
		watch.notify()
		self.assertEqual(len(self.told(SALES_A)), 1)

	def test_a_check_that_fails_does_not_stop_the_others(self):
		self.visit(asked_days_ago=3)
		found = watch._found

		def broken(rule, *args, **kwargs):
			if rule["key"] == "new_leads":
				raise ValueError("a broken check")
			return found(rule, *args, **kwargs)

		with patch.object(watch, "_found", broken):
			watch.notify()
			self.assertEqual(len(self.told(SALES_A)), 1)
			rule, data = self.rule("visit_requests")
			self.assertEqual((rule["missed"], data["failed"]), (1, ["New enquiries to follow up"]))

	def test_a_visit_moved_to_another_day_waits_afresh(self):
		visit = self.visit(asked_days_ago=5)
		visit.reload()
		visit.scheduled_on = add_to_date(now_datetime(), days=8)
		visit.save()
		self.assertEqual(self.rule("visit_requests")[0]["missed"], 0)

	def test_a_quotation_that_led_to_a_reservation_was_answered(self):
		quotation = frappe.get_doc({
			"doctype": "Property Quotation", "property_unit": self.unit.name, "lead": self.lead.name, "status": "Sent",
			"valid_till": add_days(nowdate(), 5),
		})
		quotation.flags.ignore_mandatory = quotation.flags.ignore_validate = True
		quotation.insert()
		frappe.db.set_value("Property Quotation", quotation.name, {"company": self.company, "valid_till": add_days(nowdate(), -2)})
		names = lambda: [row.name for row in watch._found(watch.BY_KEY["quotations"], [self.company], frappe.get_all, watch._settings())]
		self.assertIn(quotation.name, names())
		held = frappe.get_doc({"doctype": "Reservation", "quotation": quotation.name, "status": "Active", "property_unit": self.unit.name})
		held.name = f"RES-{self.tag}"
		held.db_insert()
		self.assertNotIn(quotation.name, names())

	# ---- setting it

	def test_accounts_hears_of_drafts_bank_lines_and_unpaid_invoices(self):
		accountant = _user("test_watch_accounts@primelands.test", ["Accounts Manager"], self.company) or "test_watch_accounts@primelands.test"
		for doctype in ("Journal Entry", "Bank Transaction", "Sales Invoice"):
			frappe.db.delete(doctype)
		cash, other = frappe.get_all("Account", filters={"company": self.company, "is_group": 0, "root_type": "Expense", "account_type": ["not in", ["Stock Adjustment", "Depreciation"]]}, limit=2, pluck="name")
		centre = frappe.get_cached_value("Company", self.company, "cost_center")
		entry = frappe.get_doc({
			"doctype": "Journal Entry", "company": self.company, "posting_date": nowdate(), "accounts": [
				{"account": cash, "debit_in_account_currency": 500, "cost_center": centre},
				{"account": other, "credit_in_account_currency": 500, "cost_center": centre},
			],
		}).insert()
		rule, data = self.rule("draft_entries", accountant)
		self.assertEqual((rule["waiting"], rule["missed"]), (1, 0))
		self.assertIn("accounts", [d["key"] for d in data["departments"]])
		frappe.db.set_value("Journal Entry", entry.name, "creation", add_to_date(now_datetime(), days=-4), update_modified=False)
		frappe.db.set_value("Journal Entry", entry.name, "posting_date", "2026-02-14", update_modified=False)
		rule, data = self.rule("draft_entries", accountant)
		self.assertEqual(rule["missed"], 1)
		# it opens on the company and the month the record is of
		self.assertEqual(rule["items"][0]["route"].split("?")[0], "accounts/journal-entries")
		self.assertIn("from=2026-02-01", rule["items"][0]["route"])
		self.assertIsNone(self.rule("draft_entries")[0])
		watch.notify()
		self.assertTrue(any(entry.name in t for t in self.told(accountant)), self.told(accountant))
		self.assertEqual(self.told(SALES_A), [])

		line = {"company": self.company, "docstatus": 1, "date": add_days(nowdate(), -8), "description": "Cheque 001", "unallocated_amount": 250, "currency": "LKR"}
		frappe.get_doc({"doctype": "Bank Transaction", "name": f"TW-BANK-{self.tag}", **line}).db_insert()
		frappe.get_doc({"doctype": "Bank Transaction", "name": f"TW-DONE-{self.tag}", **line, "unallocated_amount": 0}).db_insert()
		self.assertEqual(self.rule("bank_lines", accountant)[0]["missed"], 1)

		bill = {"company": self.company, "docstatus": 1, "customer_name": "Test Buyer", "due_date": add_days(nowdate(), -1), "outstanding_amount": 90}
		frappe.get_doc({"doctype": "Sales Invoice", "name": f"TW-INV-{self.tag}", **bill}).db_insert()
		frappe.get_doc({"doctype": "Sales Invoice", "name": f"TW-PAID-{self.tag}", **bill, "outstanding_amount": 0}).db_insert()
		self.assertEqual(self.rule("invoices", accountant)[0]["missed"], 1)

	def test_every_check_leads_to_a_screen(self):
		for rule in watch.RULES:
			self.assertTrue(frappe.get_meta(rule["doctype"]).has_field(rule["date"]) or rule["date"] in ("creation", "modified") or rule.get("rows"), rule["key"])
			for field in () if rule.get("rows") else rule["fields"]:
				self.assertTrue(field == "modified" or frappe.get_meta(rule["doctype"]).has_field(field), (rule["key"], field))
		self.assertEqual(len(watch.BY_KEY), len(watch.RULES))

	def test_only_a_system_manager_sets_the_checks(self):
		self.visit(asked_days_ago=3)
		for user in (SALES_A, MANAGER, NO_ROLE):
			frappe.set_user(user)
			self.assertRaises(frappe.PermissionError, watch.set_rule, "visit_requests", 5)
			self.assertRaises(frappe.PermissionError, watch.set_telling, 1)
		frappe.set_user(ADMIN)
		self.assertEqual(watch.set_rule("visit_requests", 5), {"days": 5, "off": False})
		self.assertRaises(frappe.ValidationError, watch.set_rule, "visit_requests", 999)
		self.assertRaises(frappe.ValidationError, watch.set_rule, "no_such", 1)
		rule, _data = self.rule("visit_requests")
		self.assertEqual((rule["waiting"], rule["missed"]), (1, 0))
		# overdue money is counted the same way everywhere: its days stay
		frappe.set_user(ADMIN)
		self.assertEqual(watch.set_rule("instalments", 9)["days"], 0)

	# ---- the bell

	def test_the_bell_shows_a_persons_own_notices(self):
		self.visit(asked_days_ago=3)
		watch.notify()
		frappe.set_user(SALES_A)
		mine = watch.bell()
		self.assertEqual((mine["unread"], mine["rows"][0]["route"], mine["rows"][0]["read"]), (1, "sales-pipeline", False))
		frappe.set_user(SALES_B)
		self.assertEqual(watch.bell(), {"unread": 0, "rows": []})
		# another person's notice cannot be marked
		self.assertEqual(watch.seen(mine["rows"][0]["name"])["unread"], 0)
		frappe.set_user(SALES_A)
		self.assertEqual(watch.bell()["unread"], 1)
		self.assertEqual(watch.seen(mine["rows"][0]["name"])["unread"], 0)
