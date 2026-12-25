# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, getdate, nowdate

from primeos.prime_os import hr_report, leave, leave_desk, staff
from primeos.prime_os.leave import answer, ask, call_back, count, mine, withdraw

ASKER, BOSS, HR, OTHER = (f"test.leave.{n}@primeos.invalid" for n in ("asker", "boss", "hr", "other"))
ANNUAL = "Test Annual Leave"


def workday(ahead=1):
	"""A Monday some weeks ahead, inside the years the tests' calendar covers."""
	d = getdate(add_days(nowdate(), ahead * 7))
	return getdate(add_days(d, (7 - d.weekday()) % 7))


class TestLeave(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.company = frappe.get_all("Company", filters={"name": ["not like", "_Test%"], "default_holiday_list": ["is", "not set"]}, limit=1, pluck="name")[0]
		for email, role in ((ASKER, "Sales Executive"), (BOSS, "Sales Manager"), (HR, "HR Manager"), (OTHER, "Sales Executive")):
			if not frappe.db.exists("User", email):
				frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split(".")[2].split("@")[0].title(), "send_welcome_email": 0, "user_type": "System User"}).insert()
			frappe.get_doc("User", email).add_roles(role)
		if not frappe.db.exists("Leave Type", ANNUAL):
			frappe.get_doc({"doctype": "Leave Type", "leave_type_name": ANNUAL}).insert()
		self.asker, self.other = self.person("Leave Asker"), self.person("Leave Other")
		self.day = workday()
		self.year = self.day.year
		frappe.set_user(HR)
		leave_desk.set_person(self.asker, ASKER, BOSS)
		leave_desk.set_person(self.other, OTHER, BOSS)
		for year in sorted({getdate(nowdate()).year, self.year, workday(6).year}):
			leave_desk.set_calendar(self.company, year, [5, 6], [])
			leave_desk.give_days(year, ANNUAL, 5, frappe.as_json([self.asker, self.other]))
		frappe.set_user(ASKER)

	def tearDown(self):
		# each test begins with two new people on the staff
		frappe.set_user("Administrator")
		frappe.db.rollback()
		frappe.clear_cache()

	def person(self, name):
		return frappe.get_doc({
			"doctype": "Employee", "first_name": name, "gender": frappe.db.get_value("Gender", {}), "date_of_birth": "1990-01-01",
			"date_of_joining": add_days(nowdate(), -900), "company": self.company, "status": "Active",
		}).insert().name

	def left(self, employee=None):
		return next(b.left for b in leave.balances([employee or self.asker], self.day, self.day)[employee or self.asker] if b.type == ANNUAL)

	def test_weekends_and_holidays_are_not_counted(self):
		frappe.set_user(HR)
		week = workday(5)
		leave_desk.set_calendar(self.company, week.year, [5, 6], frappe.as_json([{"day": str(add_days(week, 1)), "what": "Poya Day"}]))
		frappe.set_user(ASKER)
		seen = count(ANNUAL, week, add_days(week, 6))
		self.assertEqual((seen["days"], seen["left"], seen["problem"]), (4, 1, ""))
		self.assertEqual([o["what"] for o in seen["off"]], ["Poya Day", "", ""])

	def test_asked_answered_and_taken_off(self):
		made = ask(ANNUAL, self.day, add_days(self.day, 1), note="A wedding")
		self.assertEqual((made["days"], made["approver"]), (2, "Boss"))
		self.assertEqual(self.left(), 3)
		self.assertFalse([a for a in mine()["away"] if a["employee"] == self.asker], "nobody is away before the yes")
		frappe.set_user(BOSS)
		row = next(r for r in mine()["to_answer"] if r["name"] == made["name"])
		self.assertEqual((row["left"], row["note"], row["mine_to_answer"]), (3, "A wedding", True))
		answer(made["name"], 1, "Enjoy it")
		self.assertRaises(frappe.ValidationError, answer, made["name"], 0, "Changed my mind")
		frappe.set_user(OTHER)
		away = next(a for a in mine()["away"] if a["employee"] == self.asker)
		self.assertNotIn("type", away)
		self.assertNotIn(ANNUAL, str(away))
		self.assertEqual(count(ANNUAL, self.day)["away"], ["Leave Asker"])
		frappe.set_user(ASKER)
		mine_now = next(r for r in mine()["requests"] if r["name"] == made["name"])
		self.assertEqual((mine_now["status"], mine_now["answer"], mine_now["answered_by"]), ("Approved", "Enjoy it", "Boss"))
		self.assertEqual(self.left(), 3)
		withdraw(made["name"])
		self.assertEqual(self.left(), 5)

	def test_a_no_needs_a_reason_and_gives_the_days_back(self):
		made = ask(ANNUAL, self.day)
		frappe.set_user(BOSS)
		self.assertRaises(frappe.ValidationError, answer, made["name"], 0)
		answer(made["name"], 0, "We hand over that day")
		frappe.set_user(ASKER)
		self.assertEqual(self.left(), 5)
		self.assertEqual(ask(ANNUAL, self.day)["days"], 1)

	def test_nobody_answers_for_themselves(self):
		made = ask(ANNUAL, self.day)
		self.assertRaises(frappe.PermissionError, answer, made["name"], 1)
		frappe.set_user(OTHER)
		self.assertRaises(frappe.PermissionError, answer, made["name"], 1)
		self.assertRaises(frappe.PermissionError, withdraw, made["name"])
		# nor past the screen, through the framework's own calls
		self.as_staff(ASKER)
		frappe.set_user(ASKER)
		doc = frappe.get_doc("Leave Application", made["name"])
		doc.leave_approver = OTHER
		doc.save()
		self.assertEqual(doc.leave_approver, BOSS)
		doc.status = "Approved"
		try:
			doc.save()
		except frappe.PermissionError:
			pass
		self.assertEqual(frappe.db.get_value("Leave Application", made["name"], "status"), "Open")

	def test_hr_chooses_whether_days_off_inside_a_leave_count(self):
		friday = add_days(self.day, 4)
		frappe.set_user(HR)
		for counted, days in ((1, 4), (0, 2)):
			leave_desk.count_days_off(ANNUAL, counted)
			frappe.set_user(ASKER)
			self.assertEqual(count(ANNUAL, friday, add_days(friday, 3))["days"], days)
			self.assertRaises(frappe.PermissionError, leave_desk.count_days_off, ANNUAL, 1)
			frappe.set_user(HR)

	def test_the_ready_kinds_begin_without_counting_sundays_once(self):
		frappe.set_user("Administrator")
		kept = frappe.db.get_global(leave_desk.STARTED)
		try:
			frappe.db.set_global(leave_desk.STARTED, None)
			frappe.db.set_value("Leave Type", ANNUAL, "include_holiday", 1)
			leave_desk.begin()
			self.assertEqual(frappe.db.get_value("Leave Type", ANNUAL, "include_holiday"), 1, "days were given already: HR's choice stands")
			self.assertTrue(frappe.db.get_global(leave_desk.STARTED))
		finally:
			frappe.db.set_global(leave_desk.STARTED, kept)

	def test_more_than_is_left_is_refused_with_what_waits_counted(self):
		ask(ANNUAL, self.day, add_days(self.day, 3))
		later = workday(2)
		self.assertIn("1 days", count(ANNUAL, later, add_days(later, 1))["problem"])
		self.assertRaises(frappe.ValidationError, ask, ANNUAL, later, add_days(later, 1))
		self.assertEqual(ask("Leave Without Pay", later, add_days(later, 1))["days"], 2)

	def test_the_same_day_is_asked_once(self):
		ask(ANNUAL, self.day)
		self.assertTrue(count(ANNUAL, self.day)["problem"])
		self.assertRaises(frappe.ValidationError, ask, ANNUAL, self.day)

	def test_half_a_day(self):
		self.assertEqual(ask(ANNUAL, self.day, half_day=1)["days"], .5)
		self.assertTrue(count(ANNUAL, workday(2), add_days(workday(2), 1), 1)["problem"])

	def test_wrong_days(self):
		for start, end in ((None, None), ("nonsense", None), (self.day, add_days(self.day, -1)), (add_days(nowdate(), -200), None), (add_days(self.day, 5), None)):
			self.assertTrue(count(ANNUAL, start, end)["problem"], (start, end))
		self.assertRaises(frappe.ValidationError, ask, "No such leave", self.day)

	def test_a_year_nobody_entered_is_said_so(self):
		frappe.db.set_value("Company", self.company, "default_holiday_list", None)
		self.assertIn(str(self.year), count(ANNUAL, self.day)["problem"])

	def test_without_somebody_to_answer_it_goes_to_hr(self):
		frappe.set_user(HR)
		leave_desk.set_person(self.asker, ASKER, None)
		frappe.set_user(ASKER)
		made = ask(ANNUAL, self.day)
		self.assertIsNone(made["approver"])
		frappe.set_user(BOSS)
		self.assertRaises(frappe.PermissionError, answer, made["name"], 1)
		frappe.set_user(HR)
		self.assertIn(made["name"], [r["name"] for r in mine()["to_answer"]])
		answer(made["name"], 1)
		call_back(made["name"], "The audit moved")
		self.assertEqual(self.left(), 5)

	def test_a_new_answerer_gets_what_waits(self):
		made = ask(ANNUAL, self.day)
		frappe.set_user(HR)
		leave_desk.set_person(self.asker, ASKER, OTHER)
		self.assertFalse(frappe.db.exists("DocShare", {"share_name": made["name"], "user": BOSS}))
		frappe.set_user(BOSS)
		self.assertRaises(frappe.PermissionError, answer, made["name"], 1)
		frappe.set_user(OTHER)
		answer(made["name"], 1)

	def test_joining_a_sign_in_gives_no_role(self):
		self.assertNotIn("Employee", frappe.get_roles(ASKER))
		# one given by hand stays
		frappe.set_user("Administrator")
		frappe.get_doc("User", ASKER).add_roles("Employee")
		frappe.get_doc("Employee", self.asker).save()
		self.assertIn("Employee", frappe.get_roles(ASKER))

	def as_staff(self, *users):
		"""The role ERPNext would have given, by hand."""
		before = frappe.session.user
		frappe.set_user("Administrator")
		for user in users:
			frappe.get_doc("User", user).add_roles("Employee")
		frappe.set_user(before)

	def test_a_colleagues_request_is_not_taken_over(self):
		made = ask(ANNUAL, self.day, note="Private")
		self.as_staff(OTHER)
		frappe.set_user(OTHER)
		for change in ({"leave_approver": OTHER, "leave_type": "Leave Without Pay"}, {"employee": self.other}, {"description": "x"}):
			doc = frappe.get_doc("Leave Application", made["name"])
			doc.update(change)
			self.assertRaises(frappe.PermissionError, doc.save)
		new = frappe.get_doc({"doctype": "Leave Application", "employee": self.asker, "company": self.company, "leave_type": "Leave Without Pay",
			"from_date": add_days(self.day, 7), "to_date": add_days(self.day, 7), "leave_approver": OTHER, "status": "Open"})
		self.assertRaises(frappe.PermissionError, new.insert)
		# nor by the one who answers for them: they answer, they do not write requests
		frappe.set_user(BOSS)
		doc = frappe.get_doc("Leave Application", made["name"])
		doc.leave_approver = OTHER
		self.assertRaises(frappe.PermissionError, doc.save)

	def test_hr_does_not_approve_its_own_leave(self):
		frappe.set_user("Administrator")
		person = self.person("Leave Hr")
		frappe.set_user(HR)
		leave_desk.set_person(person, HR, None)
		made = ask("Leave Without Pay", self.day)
		doc = frappe.get_doc("Leave Application", made["name"])
		doc.status = "Approved"
		self.assertRaises(frappe.PermissionError, doc.submit)
		if [u for u in leave.hr_people(self.company) if u != HR]:
			self.assertRaises(frappe.PermissionError, answer, made["name"], 1)

	def test_the_frameworks_other_doors_are_closed(self):
		from primeos.prime_os.staff import chart, pick, search, whole_chart

		self.as_staff(ASKER)
		self.assertRaises(frappe.PermissionError, chart)
		self.assertRaises(frappe.PermissionError, whole_chart, "hrms.hr.page.organizational_chart.organizational_chart.get_children", self.company)
		got = pick("Employee", "", "name", 0, 50, None, reference_doctype="Employee", ignore_user_permissions=True)
		self.assertEqual([r[0] for r in got], [self.asker])
		self.assertFalse([r for r in search("Leave") if r.doctype == "Employee" and r.name != self.asker])
		staff.close_reports()
		for report in ("Employee Birthday", "Appraisal Overview", "Employee Advance Summary", "Shift Attendance"):
			self.assertFalse(frappe.get_doc("Report", report).is_permitted(), report)

	def test_a_shared_calendar_is_split_with_its_years(self):
		frappe.set_user(HR)
		now = getdate(nowdate()).year
		leave_desk.set_calendar(self.company, now, [6], frappe.as_json([{"day": f"{now}-02-04", "what": "National Day"}]))
		shared = frappe.db.get_value("Company", self.company, "default_holiday_list")
		second = frappe.get_all("Company", filters={"name": ["not in", [self.company]], "default_holiday_list": ["is", "not set"]}, limit=1, pluck="name")[0]
		frappe.db.set_value("Company", second, "default_holiday_list", shared)
		leave_desk.set_calendar(self.company, now + 1, [5, 6], "[]")
		self.assertNotEqual(frappe.db.get_value("Company", self.company, "default_holiday_list"), shared)
		first = leave_desk.calendar(self.company, now)["companies"][0]
		self.assertEqual((first["entered"], first["week"], first["holidays"][0]["what"]), (True, [6], "National Day"))

	def test_being_on_the_staff_opens_only_ones_own_record(self):
		self.as_staff(ASKER, BOSS)
		for doctype in ("Employee", "Leave Application", "Attendance", "Leave Allocation"):
			rows = frappe.get_list(doctype, pluck="name", limit_page_length=0) if frappe.has_permission(doctype, "read") else []
			whose = rows if doctype == "Employee" else frappe.get_all(doctype, filters={"name": ["in", rows or [""]]}, pluck="employee")
			self.assertLessEqual(set(whose), {self.asker}, doctype)
		self.assertEqual(frappe.get_list("Employee", pluck="name"), [self.asker])
		self.assertRaises(frappe.PermissionError, frappe.get_doc("Employee", self.other).check_permission, "read")
		frappe.get_doc("Employee", self.asker).check_permission("read")
		for closed in (hr_report.headcount, hr_report.employee_directory, leave_desk.people, leave_desk.sign_ins, leave_desk.day, leave_desk.calendar):
			self.assertRaises(frappe.PermissionError, closed)
		# who answers for people sees their requests, not their records
		made = ask(ANNUAL, self.day)
		frappe.set_user(BOSS)
		self.assertIn(made["name"], frappe.get_list("Leave Application", pluck="name"))
		self.assertFalse(frappe.db.get_value("Employee", {"user_id": BOSS}))
		if frappe.has_permission("Employee", "read"):
			self.assertEqual(frappe.get_list("Employee", pluck="name"), [])
		frappe.set_user(HR)
		self.assertFalse(staff.own_only("Employee"))
		self.assertIn(self.other, frappe.get_list("Employee", pluck="name", limit_page_length=0))

	def test_a_sign_in_does_not_shut_a_person_into_one_company(self):
		self.assertFalse(frappe.db.exists("User Permission", {"user": ASKER}))
		frappe.set_user(HR)
		self.assertRaises(frappe.ValidationError, leave_desk.set_person, self.other, ASKER, BOSS)
		self.assertRaises(frappe.ValidationError, leave_desk.set_person, self.asker, ASKER, ASKER)

	def test_days_are_changed_not_given_twice(self):
		frappe.set_user(HR)
		people = frappe.as_json([self.asker])
		self.assertEqual(leave_desk.give_days(self.year, ANNUAL, 5, people)["same"], 1)
		self.assertEqual(leave_desk.give_days(self.year, ANNUAL, 7.5, people)["done"], 1)
		self.assertEqual(self.left(), 7.5)
		frappe.set_user(ASKER)
		made = ask(ANNUAL, self.day, add_days(self.day, 2))
		frappe.set_user(HR)
		answer(made["name"], 1)
		refused = leave_desk.give_days(self.year, ANNUAL, 2, people)["refused"]
		self.assertEqual(refused[0]["person"], "Leave Asker")
		row = next(p for p in leave_desk.people(year=self.year)["people"] if p["name"] == self.asker)
		self.assertEqual((row["days"][ANNUAL]["given"], row["days"][ANNUAL]["left"], row["signs_in"], row["answers"]), (7.5, 4.5, True, "Boss"))
		self.assertRaises(frappe.ValidationError, leave_desk.give_days, self.year, ANNUAL, 5.3, people)

	def test_the_calendar_keeps_the_other_years(self):
		frappe.set_user(HR)
		now = getdate(nowdate()).year
		for year in (now, now + 1):
			leave_desk.set_calendar(self.company, year, [6], frappe.as_json([{"day": f"{year}-02-04", "what": "National Day"}]))
		leave_desk.set_calendar(self.company, now + 1, [5, 6], "[]")
		first, second = (next(c for c in leave_desk.calendar(self.company, y)["companies"]) for y in (now, now + 1))
		self.assertEqual((first["week"], [h["what"] for h in first["holidays"]]), ([6], ["National Day"]))
		self.assertEqual((second["week"], second["holidays"]), ([5, 6], []))
		self.assertRaises(frappe.ValidationError, leave_desk.set_calendar, self.company, now, [6], frappe.as_json([{"day": f"{now + 1}-02-04", "what": "Wrong year"}]))
		self.assertRaises(frappe.ValidationError, leave_desk.set_calendar, self.company, now, list(range(7)), "[]")

	def test_attendance_is_marked_changed_and_taken_away(self):
		frappe.set_user(BOSS)
		today = nowdate()
		self.assertEqual({p["name"] for p in leave_desk.day()["people"]}, {self.asker, self.other})
		for status in ("Present", "Absent", "Half Day", "Work From Home"):
			leave_desk.mark(today, frappe.as_json({self.asker: status}))
			self.assertEqual(next(p["status"] for p in leave_desk.day()["people"] if p["name"] == self.asker), status)
		row = next(p for p in leave_desk.month()["people"] if p["name"] == self.asker)
		self.assertEqual(row["counts"]["Work From Home"], 1)
		self.assertEqual(sum(row["counts"].values()), 1)
		leave_desk.mark(today, frappe.as_json({self.asker: ""}))
		self.assertEqual(next(p["status"] for p in leave_desk.day()["people"] if p["name"] == self.asker), "")
		self.assertRaises(frappe.ValidationError, leave_desk.mark, add_days(today, 1), frappe.as_json({self.asker: "Present"}))
		stranger = frappe.db.get_value("Employee", {"name": ["not in", [self.asker, self.other]], "status": "Active"})
		self.assertRaises(frappe.PermissionError, leave_desk.mark, today, frappe.as_json({stranger: "Present"}))

	def test_approved_leave_shows_in_attendance_and_stays(self):
		frappe.set_user(HR)
		yesterday = getdate(add_days(nowdate(), -1))
		while yesterday.weekday() > 4:
			yesterday = getdate(add_days(yesterday, -1))
		leave_desk.set_calendar(self.company, yesterday.year, [5, 6], "[]") if yesterday.year == getdate(nowdate()).year else None
		frappe.set_user(ASKER)
		made = ask("Leave Without Pay", yesterday)
		frappe.set_user(BOSS)
		answer(made["name"], 1)
		row = next(p for p in leave_desk.day(yesterday)["people"] if p["name"] == self.asker)
		self.assertEqual((row["status"], row["on_leave"]), ("On Leave", True))
		self.assertEqual(leave_desk.mark(yesterday, frappe.as_json({self.asker: "Present"}))["done"], 0)
