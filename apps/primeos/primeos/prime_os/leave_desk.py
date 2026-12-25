# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""HR's side of leave (leave.py): the days each person has in a year, the working week and holidays,
who answers for whom, and attendance. All in HRMS's own records (DECISIONS.md, D64)."""

import json

import frappe
from frappe import _
from frappe.utils import add_days, cint, cstr, date_diff, flt, get_last_day, getdate, nowdate

from primeos.demo.registry import names as demo_names
from primeos.prime_os.access import allowed_companies, company_filters, company_scope, visible_companies
from primeos.prime_os.leave import _date, _days_off, approver_of, balances, calendar_of, hr_people, is_hr, people_of, tell, when

WEEK = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MARKS = ("Present", "Work From Home", "Half Day", "Absent")
BACK = 62  # days attendance may be written behind


def _hr():
	if not is_hr():
		frappe.throw(_("Only HR may see this."), frappe.PermissionError)


def _manages():
	return is_hr() and bool(frappe.has_permission("Holiday List", "create"))


def _hr_manager():
	if not _manages():
		frappe.throw(_("Only an HR manager may change this."), frappe.PermissionError)


def _year(value):
	year = cint(value) or getdate(nowdate()).year
	if abs(year - getdate(nowdate()).year) > 2:
		frappe.throw(_("Choose a year near this one."))
	return year, getdate(f"{year}-01-01"), getdate(f"{year}-12-31")


def _list(value):
	try:
		return json.loads(value) if isinstance(value, str) else (value or [])
	except ValueError:
		frappe.throw(_("Something is missing. Load the page again."))


def _staff(filters):
	return frappe.get_all(
		"Employee", filters={"status": "Active", **filters}, order_by="employee_name", limit_page_length=0,
		fields=["name", "employee_name as person", "company", "department.department_name as department", "designation as job", "user_id", "leave_approver", "date_of_joining as joined"],
	)


# ---- the days each person has --------------------------------------------------------------------

@frappe.whitelist()
def people(company=None, year=None):
	_hr()
	year, start, end = _year(year)
	staff = _staff({**company_filters(company_scope(company)), "date_of_joining": ["<=", end]})
	have, sample = balances([p.name for p in staff], start, end), demo_names("Employee")
	names = {}
	for p in staff:
		p.days = {b.type: {"given": b.given, "taken": b.taken, "waiting": b.waiting, "left": b.left} for b in have.get(p.name, [])}
		p.sample = p.name in sample
		p.joined_in_year = p.joined > start
		p.pop("leave_approver")
		user = approver_of(p.name)
		p.answers = names.setdefault(user, frappe.utils.get_fullname(user)) if user else None
		p.signs_in = bool(p.pop("user_id"))
	kinds = frappe.get_all("Leave Type", filters={"is_compensatory": 0}, fields=["name", "is_lwp as unpaid", "include_holiday as counts_off"], order_by="is_lwp, name")
	return {"year": year, "people": staff, "types": [k.name for k in kinds if not k.unpaid], "kinds": kinds, "may_change": bool(frappe.has_permission("Leave Allocation", "submit")), "manages": _manages()}


@frappe.whitelist(methods=["POST"])
def count_days_off(leave_type, counted):
	"""Whether weekends and holidays inside a leave of this kind use up days."""
	_hr_manager()
	if not frappe.db.exists("Leave Type", leave_type):
		frappe.throw(_("Choose the kind of leave."))
	doc = frappe.get_doc("Leave Type", leave_type)
	doc.include_holiday = cint(counted)
	doc.save()
	return {"saved": 1}


STARTED = "primeos_leave_kinds_begun"


def begin():
	"""after_migrate, once: HRMS's ready kinds of leave count the Sundays inside a leave. Where nobody has
	used them yet they begin the way people expect, and HR can change it on the screen."""
	if frappe.db.get_global(STARTED) or not frappe.db.table_exists("Leave Type"):
		return
	if not frappe.db.count("Leave Allocation") and not frappe.db.count("Leave Application"):
		for name in frappe.get_all("Leave Type", filters={"include_holiday": 1}, pluck="name"):
			frappe.db.set_value("Leave Type", name, "include_holiday", 0)
	frappe.db.set_global(STARTED, 1)


@frappe.whitelist(methods=["POST"])
def give_days(year, leave_type, days, employees):
	"""Set how many days of one kind these people have in a year. Said again, it changes the number."""
	_hr()
	frappe.has_permission("Leave Allocation", "submit", throw=True)
	year, start, end = _year(year)
	days = flt(days)
	if not 0 <= days <= 366 or days * 2 != int(days * 2):
		frappe.throw(_("Give whole or half days."))
	if not frappe.db.exists("Leave Type", {"name": leave_type, "is_lwp": 0}):
		frappe.throw(_("Choose the kind of leave."))
	asked = [cstr(e) for e in _list(employees)]
	staff = _staff({"name": ["in", asked or [""]], **company_filters(company_scope())})
	if not staff or len(staff) != len(set(asked)):
		frappe.throw(_("Choose the people. Somebody on the list has left, or is in another company."))
	out = {"done": 0, "same": 0, "refused": []}
	for p in staff:
		frappe.db.savepoint("give")
		try:
			out["done" if _give(p, leave_type, days, max(start, p.joined), end) else "same"] += 1
		except frappe.ValidationError as e:
			frappe.db.rollback(save_point="give")
			out["refused"].append({"person": p.person, "why": frappe.utils.strip_html(cstr(e))})
	frappe.local.message_log = []
	return out


def _give(p, leave_type, days, start, end):
	if p.joined > end:
		frappe.throw(_("Joins after this year."))
	old = frappe.get_all(
		"Leave Allocation", filters={"employee": p.name, "leave_type": leave_type, "docstatus": 1, "from_date": ["<=", end], "to_date": [">=", start]},
		pluck="name", order_by="from_date desc",
	)
	if len(old) > 1:
		frappe.throw(_("Has two allocations in this year. Change them one by one."))
	if old:
		doc = frappe.get_doc("Leave Allocation", old[0])
		if flt(doc.new_leaves_allocated) == days:
			return False
		line = next(b for b in balances([p.name], start, end)[p.name] if b.name == doc.name)
		if days + flt(doc.unused_leaves) < line.taken + line.waiting:
			frappe.throw(_("{0} days are taken or asked for already.").format(f"{line.taken + line.waiting:g}"))
		doc.new_leaves_allocated = days
		doc.save()
		return True
	if not days:
		return False
	frappe.get_doc({
		"doctype": "Leave Allocation", "employee": p.name, "company": p.company, "leave_type": leave_type,
		"from_date": start, "to_date": end, "new_leaves_allocated": days,
	}).insert().submit()
	return True


# ---- who signs in as whom, and who answers -------------------------------------------------------

@frappe.whitelist()
def sign_ins():
	"""The accounts a staff record can be joined to, and that can answer requests."""
	_hr_manager()
	scope = allowed_companies()
	taken = {e.user_id: e.name for e in frappe.get_all("Employee", filters={"user_id": ["is", "set"]}, fields=["user_id", "name"])}
	users = frappe.get_all(
		"User", filters={"enabled": 1, "user_type": "System User", "name": ["not in", ["Administrator", "Guest"]], "email": ["not like", "%@example.com"]},
		fields=["name", "full_name"], order_by="full_name", limit_page_length=0,
	)
	# somebody restricted to some companies does not see the accounts of the others
	return [{"user": u.name, "name": u.full_name, "employee": taken.get(u.name)} for u in users if scope is None or set(allowed_companies(u.name) or scope) & set(scope)]


@frappe.whitelist()
def person(employee):
	_hr_manager()
	doc = frappe.get_doc("Employee", employee)
	doc.check_permission("write")
	return {"name": doc.name, "person": doc.employee_name, "user_id": doc.user_id, "leave_approver": doc.leave_approver}


@frappe.whitelist(methods=["POST"])
def set_person(employee, user_id=None, leave_approver=None):
	_hr_manager()
	doc = frappe.get_doc("Employee", employee)
	doc.check_permission("write")
	user_id, leave_approver = cstr(user_id).strip() or None, cstr(leave_approver).strip() or None
	known = {u["user"]: u for u in sign_ins()}
	for user, before in ((user_id, doc.user_id), (leave_approver, doc.leave_approver)):
		if user and user != before and user not in known:
			frappe.throw(_("This account is not in use. Choose one from the list."))
	if user_id and known.get(user_id, {}).get("employee") not in (None, doc.name):
		frappe.throw(_("This account belongs to somebody else on the staff."))
	if user_id and user_id == leave_approver:
		frappe.throw(_("Nobody answers their own requests. Choose somebody else."))
	if user_id != doc.user_id and user_id and doc.status != "Active":
		frappe.throw(_("Only somebody who works here signs in."))
	doc.user_id, doc.leave_approver = user_id, leave_approver
	doc.save()
	# requests that wait go to whoever answers from now on
	now = approver_of(doc.name)
	for name in frappe.get_all("Leave Application", filters={"employee": doc.name, "docstatus": 0, "status": "Open"}, pluck="name"):
		request = frappe.get_doc("Leave Application", name)
		if request.leave_approver == now:
			continue
		if request.leave_approver:  # HRMS shared it with them
			frappe.db.delete("DocShare", {"share_doctype": request.doctype, "share_name": name, "user": request.leave_approver})
		request.db_set("leave_approver", now)
		tell([now] if now else hr_people(doc.company), request, _("{0} asks for leave: {1}").format(frappe.utils.escape_html(doc.employee_name), when(request)))
	frappe.local.message_log = []
	return {"saved": 1}


# ---- the working week and the holidays -----------------------------------------------------------

def _public(country, year):
	"""The public holidays a free list knows for this country, to be checked by HR."""
	import holidays

	code = cstr(frappe.db.get_value("Country", country, "code")).upper()
	try:
		try:
			found = holidays.country_holidays(code, years=year, language="en_US") if code else {}
		except Exception:  # not every country's names are there in English
			found = holidays.country_holidays(code, years=year)
	except Exception:
		return []
	return [{"day": cstr(day), "what": what} for day, what in sorted(found.items())]


def _calendar(company):
	"""The company's own list. One that several companies share is not changed for one of them."""
	name = frappe.db.get_value("Company", company, "default_holiday_list")
	if name and frappe.db.count("Company", {"default_holiday_list": name}) > 1:
		return None
	return name


@frappe.whitelist()
def calendar(company=None, year=None):
	"""For each company: which weekdays are off, the holidays of the year, and holidays to begin from."""
	_hr()
	year, start, end = _year(year)
	out = []
	for name in visible_companies(company_scope(company)):
		kept = calendar_of(name)
		covers = frappe.db.get_value("Holiday List", kept, ["from_date", "to_date"]) if kept else None
		entered = bool(covers and covers[0] <= start and covers[1] >= end)
		rows = _days_off(kept, start, end) if entered else []
		out.append({
			"company": name, "entered": entered,
			"week": sorted({getdate(r.day).weekday() for r in rows if r.weekly_off}),
			"holidays": [{"day": cstr(r.day), "what": r.what} for r in rows if not r.weekly_off],
			"suggested": [] if entered else _public(frappe.db.get_value("Company", name, "country"), year),
		})
	return {"year": year, "companies": out, "manages": _manages()}


@frappe.whitelist(methods=["POST"])
def set_calendar(company, year, week, holidays):
	_hr_manager()
	company_scope(company)
	year, start, end = _year(year)
	week = sorted({cint(d) for d in _list(week)})
	if any(not 0 <= d <= 6 for d in week) or len(week) > 6:
		frappe.throw(_("Choose the days of the week that are off."))
	named = {}
	for h in _list(holidays):
		day, what = _date(h.get("day")), cstr(h.get("what")).strip()[:120]
		if not day or not start <= day <= end:
			frappe.throw(_("Each holiday needs a day in {0}.").format(year))
		if not what:
			frappe.throw(_("Each holiday needs a name."))
		named[day] = f"{named[day]}, {what}" if day in named else what
	rows = [{"holiday_date": day, "description": what, "weekly_off": 0} for day, what in named.items()]
	for n in range(date_diff(end, start) + 1):
		day = getdate(add_days(start, n))
		if day.weekday() in week and day not in named:
			rows.append({"holiday_date": day, "description": WEEK[day.weekday()], "weekly_off": 1})

	kept = _calendar(company)
	if kept:
		doc = frappe.get_doc("Holiday List", kept)
		if end < getdate(add_days(doc.from_date, -1)) or start > getdate(add_days(doc.to_date, 1)):
			frappe.throw(_("Enter the years one after the other: this list runs from {0} to {1}.").format(getdate(doc.from_date).year, getdate(doc.to_date).year))
		rows += [h.as_dict() for h in doc.holidays if not start <= getdate(h.holiday_date) <= end]
		doc.from_date, doc.to_date = min(getdate(doc.from_date), start), max(getdate(doc.to_date), end)
	else:
		doc = frappe.new_doc("Holiday List")
		title = f"{company} {_('days off')}"
		if frappe.db.exists("Holiday List", title):  # its first one, which others use too now
			title = next(t for n in range(2, 99) if not frappe.db.exists("Holiday List", t := f"{title} {n}"))
		doc.update({"holiday_list_name": title, "from_date": start, "to_date": end})
		shared = frappe.db.get_value("Company", company, "default_holiday_list")
		if shared:  # its other years stay this company's too
			before = frappe.get_doc("Holiday List", shared)
			if start <= getdate(add_days(before.to_date, 1)) and end >= getdate(add_days(before.from_date, -1)):
				rows += [h.as_dict() for h in before.holidays if not start <= getdate(h.holiday_date) <= end]
				doc.from_date, doc.to_date = min(getdate(before.from_date), start), max(getdate(before.to_date), end)
	doc.set("holidays", [])
	for row in sorted(rows, key=lambda r: getdate(r["holiday_date"])):
		doc.append("holidays", {k: row[k] for k in ("holiday_date", "description", "weekly_off")})
	doc.save()
	if not kept:
		frappe.db.set_value("Company", company, "default_holiday_list", doc.name)
	frappe.local.message_log = []
	return {"name": doc.name, "holidays": len(named)}


# ---- attendance ----------------------------------------------------------------------------------

def _mine_to_mark(company):
	"""HR marks everybody; who answers for people marks those."""
	if is_hr():
		return company_filters(company_scope(company))
	own = people_of(frappe.session.user)
	if not own:
		frappe.throw(_("Only HR, and whoever answers for people, may see this."), frappe.PermissionError)
	return {"name": ["in", own]}


@frappe.whitelist()
def day(date=None, company=None):
	"""One day, one line a person: here, at home, half the day, away or not marked."""
	filters = _mine_to_mark(company)
	on = min(_date(date) or getdate(nowdate()), getdate(nowdate()))
	staff = _staff({**filters, "date_of_joining": ["<=", on]})
	marks = {a.employee: a for a in frappe.get_all(
		"Attendance", filters={"employee": ["in", [p.name for p in staff] or [""]], "attendance_date": on, "docstatus": 1},
		fields=["employee", "status", "leave_application"],
	)}
	off, sample = {}, demo_names("Employee")
	for p in staff:
		for private in ("user_id", "leave_approver"):
			p.pop(private)
		mark, kept = marks.get(p.name), calendar_of(p.company, p.name)
		p.status = mark.status if mark else ""
		p.on_leave = bool(mark and mark.leave_application)
		if kept not in off:
			off[kept] = next(iter(_days_off(kept, on, on)), None)
		p.off = off[kept].what if off[kept] else None
		p.sample = p.name in sample
	return {"date": cstr(on), "today": nowdate(), "first": add_days(nowdate(), -BACK), "people": staff}


@frappe.whitelist(methods=["POST"])
def mark(date, marks, company=None):
	"""`marks` is {employee: status}; an empty status takes the mark away. Approved leave stays."""
	filters = _mine_to_mark(company)
	on, marks = _date(date), _list(marks)
	if not on or not getdate(add_days(nowdate(), -BACK)) <= on <= getdate(nowdate()):
		frappe.throw(_("Mark days up to today, and at most {0} days back.").format(BACK))
	if not isinstance(marks, dict) or any(s not in (*MARKS, "") for s in marks.values()):
		frappe.throw(_("Something is missing. Load the page again."))
	staff = {p.name: p for p in _staff({**filters, "date_of_joining": ["<=", on]}) if p.name in marks}
	if set(marks) - set(staff):
		frappe.throw(_("Somebody on the list is not yours to mark."), frappe.PermissionError)
	done = 0
	for name, status in marks.items():
		frappe.db.get_value("Employee", name, "name", for_update=True)  # two people marking at once
		old = frappe.db.get_value("Attendance", {"employee": name, "attendance_date": on, "docstatus": 1}, ["name", "status", "leave_application"], as_dict=True)
		if old and (old.leave_application or old.status == status) or not old and not status:
			continue
		if old:
			doc = frappe.get_doc("Attendance", old.name)
			doc.flags.ignore_permissions = True
			doc.cancel()
		if status:
			doc = frappe.get_doc({"doctype": "Attendance", "employee": name, "company": staff[name].company, "attendance_date": on, "status": status})
			doc.flags.ignore_permissions = True
			doc.insert()
			doc.submit()
		done += 1
	frappe.local.message_log = []
	return {"done": done}


@frappe.whitelist()
def month(date=None, company=None):
	"""Each person's month in numbers, up to today."""
	filters = _mine_to_mark(company)
	start = (_date(date) or getdate(nowdate())).replace(day=1)
	end = min(getdate(get_last_day(start)), getdate(nowdate()))
	staff = _staff({**filters, "date_of_joining": ["<=", end]})
	rows = frappe.get_all(
		"Attendance", filters={"employee": ["in", [p.name for p in staff] or [""]], "attendance_date": ["between", [start, end]], "docstatus": 1},
		fields=["employee", "status", "attendance_date as day"], limit_page_length=0,
	) if end >= start else []
	off, sample, marked = {}, demo_names("Employee"), {}
	for r in rows:
		marked.setdefault(r.employee, []).append(r)
	for p in staff:
		for private in ("user_id", "leave_approver"):
			p.pop(private)
		mine = marked.get(p.name, [])
		p.counts = {s: sum(1 for r in mine if r.status == s) for s in (*MARKS, "On Leave")}
		kept = calendar_of(p.company, p.name)
		if kept not in off:
			off[kept] = {getdate(d.day) for d in _days_off(kept, start, end)}
		days = {getdate(add_days(start, n)) for n in range(date_diff(end, start) + 1)} - off[kept] - {r.day for r in mine}
		p.unmarked = sum(1 for d in days if d >= p.joined)
		p.sample = p.name in sample
	return {"month": cstr(start), "people": staff}
