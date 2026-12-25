# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Leave: a person asks, the person who answers for them says yes or no, and the others see who is
away (DECISIONS.md, D64). The records are HRMS's own (Leave Application, Leave Allocation, Holiday List),
with its rules for balances, holidays and overlaps; what is here is who may do what, and plain words.

HR's side (the days each person has, the working week, attendance) is in leave_desk.py."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, cstr, flt, getdate, nowdate

from primeos.demo.registry import names as demo_names
from primeos.prime_os.access import company_filters, company_scope
from primeos.prime_os.staff import employee_of, own_only

DOCTYPE = "Leave Application"
BACK, AHEAD = 60, 400  # days a request may lie behind or ahead
SOON = 30  # days shown of who is away
MOST = 200


# ---- who -----------------------------------------------------------------------------------------

def is_hr():
	"""May see and answer everybody's leave, in the companies they may see."""
	return bool(frappe.has_permission("Leave Allocation", "create")) and not own_only(DOCTYPE)


def _person(name):
	return frappe.db.get_value(
		"Employee", name, ["name", "employee_name", "company", "department", "user_id", "leave_approver", "date_of_joining", "status"], as_dict=True,
	)


def me(needed=True):
	mine = employee_of()
	if not mine and needed:
		frappe.throw(_("Your sign-in is not joined to a staff record yet. Ask HR to join it."))
	return _person(mine) if mine else None


def _on(user):
	return bool(user) and user not in ("Guest",) and bool(frappe.db.get_value("User", user, "enabled"))


def approver_of(employee):
	"""Who answers for this person: the one on their record, else their department's. Not themselves,
	and nobody who cannot sign in any more: then HR answers."""
	person = _person(employee)
	first = frappe.db.get_value(
		"Department Approver", {"parent": person.department, "parentfield": "leave_approvers"}, "approver", order_by="idx",
	) if person.department else None
	return next((u for u in (person.leave_approver, first) if u != person.user_id and _on(u)), None)


def hr_people(company):
	"""Those in HR who may see this company."""
	from primeos.prime_os.access import allowed_companies

	users = frappe.get_all("Has Role", filters={"role": ["in", ["HR Manager", "HR User"]], "parenttype": "User"}, pluck="parent", distinct=True)
	return [u for u in users if u != "Administrator" and _on(u) and (allowed_companies(u) is None or company in allowed_companies(u))]


def people_of(user):
	"""Those this person answers for, by the same rule as approver_of."""
	departments = frappe.get_all("Department Approver", filters={"approver": user, "parentfield": "leave_approvers"}, pluck="parent")
	maybe = set(frappe.get_all("Employee", filters={"leave_approver": user, "status": "Active"}, pluck="name"))
	if departments:
		maybe |= set(frappe.get_all("Employee", filters={"department": ["in", departments], "status": "Active"}, pluck="name"))
	return sorted(e for e in maybe if approver_of(e) == user)


def _may_answer(request):
	user = frappe.session.user
	hr = is_hr()
	if hr:
		company_scope(request.company)
	if frappe.db.get_value("Employee", request.employee, "user_id") == user:
		# somebody else answers; where there is nobody else, the one person in HR is not left without leave
		return hr and not request.leave_approver and not [u for u in hr_people(request.company) if u != user]
	return hr or request.leave_approver == user


def tell(users, request, subject):
	"""The bell, at once. No email goes out."""
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	users = [u for u in users if u and u not in ("Administrator", "Guest", frappe.session.user)]
	if users:
		enqueue_create_notification(users, {"type": "Alert", "document_type": DOCTYPE, "document_name": request.name, "subject": subject})


def when(request):
	day = lambda d: frappe.utils.formatdate(d, "d MMM")  # noqa: E731
	return day(request.from_date) if getdate(request.from_date) == getdate(request.to_date) else f"{day(request.from_date)} – {day(request.to_date)}"


# ---- days ----------------------------------------------------------------------------------------

def _date(value):
	try:
		return getdate(value) if value else None
	except Exception:
		return None


def calendar_of(company, employee=None):
	"""The list of days off for a person: their own, else their company's."""
	own = frappe.db.get_value("Employee", employee, "holiday_list") if employee else None
	return own or frappe.db.get_value("Company", company, "default_holiday_list")


def _days_off(calendar, start, end):
	return frappe.get_all(
		"Holiday", filters={"parent": calendar, "parenttype": "Holiday List", "holiday_date": ["between", [start, end]]},
		fields=["holiday_date as day", "description as what", "weekly_off"], order_by="holiday_date", limit_page_length=0,
	) if calendar else []


def balances(employees, on_or_after, until=None):
	"""{employee: [one line for each allocation]}: what was given, taken, still waits and is left."""
	filters = {"employee": ["in", employees or [""]], "docstatus": 1, "to_date": [">=", on_or_after]}
	if until:
		filters["from_date"] = ["<=", until]
	given = frappe.get_all(
		"Leave Allocation", filters=filters, limit_page_length=0, order_by="from_date, leave_type",
		fields=["name", "employee", "leave_type as type", "from_date", "to_date", "total_leaves_allocated as given"],
	)
	if not given:
		return {}
	people = list({g.employee for g in given})
	span = [min(g.from_date for g in given), max(g.to_date for g in given)]
	taken = frappe.get_all("Leave Ledger Entry", filters={
		"employee": ["in", people], "docstatus": 1, "from_date": ["between", span], "is_expired": 0,
		"transaction_type": ["in", [DOCTYPE, "Leave Encashment"]],
	}, fields=["employee", "leave_type", "from_date", "leaves"], limit_page_length=0)
	waiting = frappe.get_all(DOCTYPE, filters={
		"employee": ["in", people], "docstatus": 0, "status": "Open", "from_date": ["between", span],
	}, fields=["employee", "leave_type", "from_date", "total_leave_days"], limit_page_length=0)
	out = {}
	for g in given:
		mine = lambda r: r.employee == g.employee and r.leave_type == g.type and g.from_date <= r.from_date <= g.to_date  # noqa: B023, E731
		g.taken = -sum(flt(r.leaves) for r in taken if mine(r))
		g.waiting = sum(flt(r.total_leave_days) for r in waiting if mine(r))
		g.left = flt(flt(g.given) - g.taken - g.waiting, 2)
		out.setdefault(g.employee, []).append(g)
	return out


def _unpaid():
	return frappe.get_all("Leave Type", filters={"is_lwp": 1}, pluck="name", order_by="name")


def look(person, leave_type, from_date, to_date, half_day=0):
	"""What a request would come to, and what stands in its way, in plain words."""
	from hrms.hr.doctype.leave_application.leave_application import get_number_of_leave_days

	start, end = _date(from_date), _date(to_date) or _date(from_date)
	out = {"days": 0, "off": [], "left": None, "problem": "", "away": []}

	def no(why):
		out["problem"] = why
		return out

	if not start or not end:
		return no(_("Choose the first and the last day."))
	if end < start:
		return no(_("The last day comes before the first."))
	half = cint(half_day)
	if half and start != end:
		return no(_("Half a day is for one day. Ask for the other days separately."))
	if start < getdate(add_days(nowdate(), -BACK)) or end > getdate(add_days(nowdate(), AHEAD)):
		return no(_("Choose days from {0} days back to about a year ahead.").format(BACK))
	if person.date_of_joining and start < getdate(person.date_of_joining):
		return no(_("That is before the first day of work."))
	calendar = calendar_of(person.company, person.name)
	covers = frappe.db.get_value("Holiday List", calendar, ["from_date", "to_date"]) if calendar else None
	if not covers or start < covers[0] or end > covers[1]:
		return no(_("The working days and holidays of {0} are not entered yet. HR does this under HR, Holidays.").format(end.year if covers and end > covers[1] else start.year))
	off = _days_off(calendar, start, end)
	counts_off = cint(frappe.db.get_value("Leave Type", leave_type, "include_holiday"))
	out["off"] = [] if counts_off else [{"day": cstr(d.day), "what": d.what if not d.weekly_off else ""} for d in off]
	out["days"] = flt(get_number_of_leave_days(person.name, leave_type, start, end, half, start if half else None))
	if out["days"] <= 0:
		return no(_("Those days are off already. You need not ask for them."))
	same = frappe.db.get_value(DOCTYPE, {
		"employee": person.name, "docstatus": ["<", 2], "status": ["in", ["Open", "Approved"]], "from_date": ["<=", end], "to_date": [">=", start],
		**({"half_day": 0} if half else {}),
	}, ["from_date", "to_date"], as_dict=True)
	if same:
		return no(_("There is a request for {0} already.").format(when(same)))
	if leave_type not in _unpaid():
		have = [b for b in balances([person.name], start, end).get(person.name, []) if b.type == leave_type]
		if not have:
			return no(_("No days of {0} were given for this time. Ask HR, or choose another kind.").format(leave_type))
		if len(have) > 1 or start < have[0].from_date or end > have[0].to_date:
			return no(_("These days fall in two leave years. Ask for each year by itself."))
		out["left"] = flt(have[0].left - out["days"], 2)
		if out["left"] < 0:
			return no(_("You have {0} days of {1} left, and this takes {2}.").format(f"{max(have[0].left, 0):g}", leave_type, f"{out['days']:g}"))
	out["away"] = [a["name"] for a in _away({"company": person.company}, start, end) if a["employee"] != person.name][:8]
	return out


def _away(filters, start, end, keep=False):
	rows = frappe.get_all(
		DOCTYPE, filters={**filters, "docstatus": 1, "status": "Approved", "from_date": ["<=", end], "to_date": [">=", start]},
		fields=["name as request", "employee", "employee_name as name", "department.department_name as department", "company", "from_date", "to_date", "half_day", *(["leave_approver"] if keep else [])],
		order_by="from_date, employee_name", limit_page_length=MOST,
	)
	sample = demo_names(DOCTYPE) | demo_names("Employee")
	for r in rows:
		r.sample = r.request in sample or r.employee in sample
		if not keep:
			r.pop("request")
	return rows


# ---- my own leave --------------------------------------------------------------------------------

@frappe.whitelist()
def mine():
	"""Everything on the Leave page for the person signed in."""
	person = me(needed=False)
	waiting = _to_answer()
	out = {"today": nowdate(), "person": None, "to_answer": waiting, "answers": bool(waiting) or is_hr() or bool(people_of(frappe.session.user)), "hr": is_hr(), "away": _who_is_away(person)}
	if not person:
		return out
	approver = approver_of(person.name)
	calendar = calendar_of(person.company, person.name)
	requests = frappe.get_all(
		DOCTYPE, filters={"employee": person.name}, order_by="from_date desc, creation desc", limit_page_length=30,
		fields=["name", "leave_type as type", "from_date", "to_date", "half_day", "total_leave_days as days", "status", "docstatus", "description as note", "prime_answer as answer", "leave_approver"],
	)
	for r in requests:
		r.answered_by = frappe.utils.get_fullname(r.leave_approver) if r.docstatus and r.leave_approver else None
		# still to be answered, or a yes for days that have not begun
		r.can_withdraw = _withdrawable(r)
	month = getdate(nowdate()).replace(day=1)
	marks = frappe.get_all("Attendance", filters={"employee": person.name, "docstatus": 1, "attendance_date": [">=", month]}, pluck="status")
	out.update({
		"person": {"name": person.employee_name, "company": person.company},
		"approver": frappe.utils.get_fullname(approver) if approver else None,
		"balances": balances([person.name], nowdate()).get(person.name, []),
		"unpaid": _unpaid(), "requests": requests, "first": add_days(nowdate(), -BACK), "last": add_days(nowdate(), AHEAD),
		"holidays": [d for d in _days_off(calendar, nowdate(), add_days(nowdate(), 90)) if not d.weekly_off][:4],
		"month": {s: marks.count(s) for s in set(marks)},
	})
	return out


def _withdrawable(r):
	return r.docstatus == 0 and r.status == "Open" or r.docstatus == 1 and r.status == "Approved" and getdate(r.from_date) > getdate(nowdate())


@frappe.whitelist()
def count(leave_type, from_date, to_date=None, half_day=0):
	"""How many days a request takes, before it is sent."""
	return look(me(), leave_type, from_date, to_date, half_day)


@frappe.whitelist(methods=["POST"])
def ask(leave_type, from_date, to_date=None, half_day=0, note=None):
	person = me()
	# one request at a time for a person: a double tap must not ask twice
	frappe.db.get_value("Employee", person.name, "name", for_update=True)
	if leave_type not in _unpaid() and not frappe.db.exists("Leave Type", leave_type):
		frappe.throw(_("Choose the kind of leave."))
	seen = look(person, leave_type, from_date, to_date, half_day)
	if seen["problem"]:
		frappe.throw(seen["problem"])
	start, half = _date(from_date), cint(half_day)
	doc = frappe.get_doc({
		"doctype": DOCTYPE, "employee": person.name, "company": person.company, "leave_type": leave_type, "from_date": start,
		"to_date": _date(to_date) or start, "half_day": half, "half_day_date": start if half else None, "status": "Open",
		"description": cstr(note).strip()[:500], "leave_approver": approver_of(person.name), "posting_date": nowdate(), "follow_via_email": 0,
	})
	_save(doc, "insert")
	tell([doc.leave_approver] if doc.leave_approver else hr_people(person.company), doc, _("{0} asks for leave: {1}").format(
		frappe.utils.escape_html(person.employee_name), when(doc)))
	return {"name": doc.name, "days": doc.total_leave_days, "approver": frappe.utils.get_fullname(doc.leave_approver) if doc.leave_approver else None}


def _save(doc, do):
	"""HRMS's own save, after this module has decided who may. Its notes about email templates that are not
	set would only puzzle people."""
	doc.flags.ignore_permissions = True
	doc.flags.leave_checked = True
	getattr(doc, do)()
	frappe.local.message_log = []


def _open(name):
	"""The request as stored, held until this answer is written."""
	if not frappe.db.get_value(DOCTYPE, cstr(name), "name", for_update=True):
		frappe.throw(_("This request was taken back."))
	return frappe.get_doc(DOCTYPE, cstr(name))


@frappe.whitelist(methods=["POST"])
def withdraw(name):
	"""The person changes their mind: before the answer, or before the leave begins."""
	doc = _open(name)
	if doc.employee != me().name:
		frappe.throw(_("This is not your request."), frappe.PermissionError)
	if not _withdrawable(doc):
		frappe.throw(_("This leave has begun, or was answered. Speak with the person who answers for you."))
	told = [doc.leave_approver] if doc.leave_approver else hr_people(doc.company)
	if doc.docstatus:
		_save(doc, "cancel")
		tell(told, doc, _("{0} gave leave back: {1}").format(frappe.utils.escape_html(doc.employee_name), when(doc)))
		return {"gave_back": 1}
	for kind, about in (("Notification Log", {"document_type": DOCTYPE, "document_name": doc.name}),
			("PWA Notification", {"reference_document_type": DOCTYPE, "reference_document_name": doc.name})):
		frappe.db.delete(kind, about)
	frappe.delete_doc(DOCTYPE, doc.name, force=True, ignore_permissions=True)
	return {"withdrawn": 1}


# ---- answering -----------------------------------------------------------------------------------

def _to_answer(company=None):
	user, hr = frappe.session.user, is_hr()
	filters = {"docstatus": 0, "status": "Open"}
	filters.update(company_filters(company_scope(company)) if hr else {"leave_approver": user})
	rows = frappe.get_all(
		DOCTYPE, filters=filters, order_by="`tabLeave Application`.from_date, `tabLeave Application`.creation", limit_page_length=MOST,
		fields=["name", "employee", "employee_name as person", "company", "department.department_name as department", "leave_type as type", "from_date", "to_date",
			"half_day", "total_leave_days as days", "description as note", "creation as asked_on", "leave_approver"],
	)
	rows = [r for r in rows if _may_answer(r)]
	have = balances([r.employee for r in rows], min((r.from_date for r in rows), default=nowdate()))
	sample = demo_names(DOCTYPE) | demo_names("Employee")
	for r in rows:
		line = next((b for b in have.get(r.employee, []) if b.type == r.type and b.from_date <= r.from_date <= b.to_date), None)
		r.left = line.left if line else None  # with this and every other open request taken off
		r.away = [a.name for a in _away({"company": r.company}, r.from_date, r.to_date) if a.employee != r.employee][:8]
		r.mine_to_answer = r.leave_approver == user
		r.answers = None if r.mine_to_answer or not r.leave_approver else frappe.utils.get_fullname(r.leave_approver)
		r.sample = r.name in sample or r.employee in sample
	return rows


@frappe.whitelist(methods=["POST"])
def answer(name, yes, note=None):
	"""Yes or no. A no needs a word why. HRMS counts the days again on a yes."""
	doc = _open(name)
	if not _may_answer(doc):
		frappe.throw(_("Somebody else answers this request."), frappe.PermissionError)
	if doc.docstatus or doc.status != "Open":
		frappe.throw(_("This request was answered already."))
	note, yes = cstr(note).strip()[:500], cint(yes)
	if not yes and not note:
		frappe.throw(_("Say in a few words why not."))
	doc.status = "Approved" if yes else "Rejected"
	doc.prime_answer = note
	doc.leave_approver = frappe.session.user
	doc.follow_via_email = 0
	_save(doc, "submit")
	who = frappe.db.get_value("Employee", doc.employee, "user_id")
	tell([who], doc, (_("Your leave is approved: {0}") if yes else _("Your leave was not approved: {0}")).format(when(doc)))
	return {"status": doc.status}


@frappe.whitelist(methods=["POST"])
def call_back(name, note=None):
	"""A yes is taken back by whoever may answer: the days return to the person."""
	doc = _open(name)
	if not _may_answer(doc):
		frappe.throw(_("Somebody else answers this request."), frappe.PermissionError)
	if doc.docstatus != 1 or doc.status != "Approved":
		frappe.throw(_("There is no approved leave here."))
	if getdate(doc.to_date) < getdate(nowdate()) and not is_hr():
		frappe.throw(_("This leave is over. Ask HR."))
	note = cstr(note).strip()[:500]
	if not note:
		frappe.throw(_("Say in a few words why."))
	doc.db_set("prime_answer", note, update_modified=False)
	_save(frappe.get_doc(DOCTYPE, doc.name), "cancel")
	tell([frappe.db.get_value("Employee", doc.employee, "user_id")], doc, _("Your leave was called off: {0}").format(when(doc)))
	return {"cancelled": 1}


# ---- who is away ---------------------------------------------------------------------------------

def _who_is_away(person, company=None):
	"""Names and days, for everybody on the staff; never the kind of leave, which can be private."""
	if is_hr():
		filters = company_filters(company_scope(company))
	elif person:
		filters = {"company": person.company}
	else:
		return []
	rows = _away(filters, nowdate(), add_days(nowdate(), SOON), keep=True)
	for r in rows:
		# only to those who may call it off
		name = r.pop("request")
		if _may_answer(frappe._dict(employee=r.employee, company=r.company, leave_approver=r.pop("leave_approver"))):
			r.request = name
	return rows
