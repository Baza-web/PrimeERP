# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""What to do after a meeting, from the sales playbook (DECISIONS D46): a thank-you the same day,
the written answers within 24 hours, a call on day 3, one useful update a week, and the next step that
was agreed. They are made when a meeting is finished. The Management Panel shows them and tells the
salesperson when one is missed.

A follow-up is changed only through the calls below, by the salesperson it belongs to or a sales
manager: the record itself is read-only for the sales roles."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, cstr, getdate, now_datetime, nowdate

from primeos.prime_os.access import company_filters, company_scope

DOCTYPE = "Meeting Follow-up"
HOWS = ("WhatsApp", "Email", "Call", "Video call", "Met in person")
# nobody writes to a lead that is one of these any more
CLOSED = ("Do Not Contact", "Lost Quotation")
WEEK = 7
CALL_DAY = 3
ANSWERS = "Send written answers"
MOST = 200


def is_manager():
	"""The people who look after the sales team: those who may write its answers."""
	return bool(frappe.has_permission("Sales Answer", "write"))


def _add(meeting, kind, due_on, about="", salesperson=None):
	return frappe.get_doc({
		"doctype": DOCTYPE, "lead": meeting.lead, "meeting": meeting.get("meeting") or meeting.name, "project": meeting.project, "kind": kind,
		"about": cstr(about).strip()[:1000], "due_on": due_on, "salesperson": salesperson or meeting.salesperson, "status": "Open",
	}).insert(ignore_permissions=True)


def after_meeting(meeting):
	"""Make a finished meeting's follow-ups, once."""
	if frappe.db.exists(DOCTYPE, {"meeting": meeting.name}):
		return
	today = getdate(nowdate())
	tomorrow = getdate(add_days(today, 1))
	questions = cstr(meeting.open_questions).strip()
	agreed = getdate(meeting.next_step_on) if meeting.next_step_on else None
	if questions:
		# promised within a day, or sooner; the questions themselves are what has to be done
		sending = agreed if agreed and meeting.next_step == ANSWERS else None
		_add(meeting, "Written answers", max(today, min(sending, tomorrow)) if sending else tomorrow, questions)
	# an old meeting finished late: the plan made at the newer one stands
	if frappe.db.exists("Client Meeting", {"lead": meeting.lead, "project": meeting.project, "finished": 1, "left_off": 0, "held_on": [">", meeting.held_on]}):
		return
	quiet = frappe.db.get_value("Lead", meeting.lead, "status") in CLOSED
	# this meeting is what an earlier one led to
	for name, kind in frappe.get_all(DOCTYPE, filters={"lead": meeting.lead, "project": meeting.project, "status": "Open", "meeting": ["!=", meeting.name]}, fields=["name", "kind"], as_list=True):
		if kind != "Written answers":
			_close(name, "Not Needed", note=_("They met again."))
	if agreed and not (questions and meeting.next_step == ANSWERS):
		_add(meeting, "Next step", max(agreed, today), meeting.next_step or _("Call back"))
	# one who asked not to be contacted hears only what they asked for today
	if quiet:
		return
	_add(meeting, "Thank-you", today)
	if agreed != getdate(add_days(today, CALL_DAY)):
		_add(meeting, "Call", add_days(today, CALL_DAY))
	_add(meeting, "Weekly update", add_days(today, WEEK))


def _close(name, status, how="", note=""):
	frappe.db.set_value(DOCTYPE, name, {
		"status": status, "how": how, "note": cstr(note).strip()[:1000], "done_on": now_datetime(), "done_by": frappe.session.user,
	})


def _mine(name):
	doc = frappe.get_doc(DOCTYPE, cstr(name), for_update=True)
	doc.check_permission("read")
	company_scope(doc.company)
	if doc.salesperson != frappe.session.user and not is_manager():
		frappe.throw(_("This is for {0} to do.").format(frappe.utils.get_fullname(doc.salesperson)), frappe.PermissionError)
	if doc.status != "Open":
		frappe.throw(_("This has been dealt with already."))
	return doc


def _day(value):
	try:
		day = getdate(cstr(value))
	except Exception:
		day = None
	if not cstr(value) or not day:
		frappe.throw(_("Choose a date."))
	if day < getdate(nowdate()):
		frappe.throw(_("Choose today or a later day."))
	return day


def plan(lead, day, what=None):
	"""A next step agreed outside a meeting, for whoever agreed it."""
	project = lead.get("prime_project")
	_add(frappe._dict(lead=lead.name, project=project, salesperson=frappe.session.user), "Next step", day, cstr(what).strip()[:140] or _("Call back"))


@frappe.whitelist(methods=["POST"])
def done(name, how, note=None, next_step=None, next_on=None):
	"""Write down that it was done and how, with the next step if one was agreed."""
	doc = _mine(name)
	if how not in HOWS:
		frappe.throw(_("Say how you did it."))
	day = _day(next_on) if next_on else None
	_close(doc.name, "Done", how, note)
	if day:
		_add(doc, "Next step", day, cstr(next_step).strip()[:140] or _("Call back"))
	if doc.kind == "Weekly update" and frappe.db.get_value("Lead", doc.lead, "status") not in CLOSED:
		_add(doc, "Weekly update", add_days(nowdate(), WEEK))
	return {"left": _open_count()}


@frappe.whitelist(methods=["POST"])
def not_needed(name, note=None):
	"""Leave it out. A weekly update left out is the end of the weekly updates."""
	doc = _mine(name)
	_close(doc.name, "Not Needed", note=note)
	return {"left": _open_count()}


@frappe.whitelist(methods=["POST"])
def move(name, due_on):
	"""The buyer asked for another day."""
	doc = _mine(name)
	frappe.db.set_value(DOCTYPE, doc.name, "due_on", _day(due_on))
	return {"due_on": cstr(due_on)}


def _open_count():
	return frappe.db.count(DOCTYPE, {"salesperson": frappe.session.user, "status": "Open", "due_on": ["<=", nowdate()]})


@frappe.whitelist()
def to_do(company=None, everyone=0):
	"""Open follow-ups, the oldest first: the person's own, or for a sales manager everyone's."""
	manager = is_manager()
	filters = {"status": "Open", **company_filters(company_scope(company))}
	if not (manager and cint(everyone)):
		filters["salesperson"] = frappe.session.user
	rows = frappe.get_list(
		DOCTYPE, filters=filters, fields=["name", "lead", "buyer_name", "meeting", "project", "company", "kind", "about", "due_on", "salesperson"],
		order_by="due_on asc, creation asc", limit_page_length=MOST,
	)
	_describe(rows)
	begun = {"finished": 0, "left_off": 0, "held_on": ["<", nowdate()], **{k: v for k, v in filters.items() if k != "status"}}
	unfinished = frappe.get_list(
		"Client Meeting", filters=begun, fields=["name", "buyer_name", "project", "salesperson", "held_on", "stage"], order_by="held_on desc", limit_page_length=50,
	)
	names = dict(frappe.get_all("Project", filters={"name": ["in", list({m.project for m in unfinished if m.project})]}, fields=["name", "project_name"], as_list=True)) if unfinished else {}
	for m in unfinished:
		m.update({"project_name": names.get(m.project) or "", "person": frappe.utils.get_fullname(m.salesperson), "mine": m.salesperson == frappe.session.user})
	team = 0
	if manager and not cint(everyone):
		team = len(frappe.get_list(DOCTYPE, filters={**filters, "salesperson": ["!=", frappe.session.user]}, pluck="name", limit_page_length=MOST))
	return {"rows": rows, "unfinished": unfinished, "manager": manager, "team": team, "more": len(rows) >= MOST, "today": nowdate()}


def _describe(rows):
	from primeos.property.buyer_link import read_number

	def named(doctype, field, names, fields):
		return {r.name: r for r in frappe.get_all(doctype, filters={"name": ["in", list(names)]}, fields=["name", *fields])} if names else {}

	projects = named("Project", "project", {r.project for r in rows if r.project}, ["project_name"])
	people = named("User", "salesperson", {r.salesperson for r in rows}, ["full_name"])
	meetings = named("Client Meeting", "meeting", {r.meeting for r in rows if r.meeting}, ["temperature", "deciders"])
	# a number is shown only to somebody who may open the lead
	leads = {
		r.name: r for r in frappe.get_list("Lead", filters={"name": ["in", list({r.lead for r in rows})]}, fields=["name", "mobile_no", "email_id"], limit_page_length=0)
	} if rows and frappe.has_permission("Lead", "read") else {}
	for row in rows:
		lead, met = leads.get(row.lead) or {}, meetings.get(row.meeting) or {}
		row.update({
			"project_name": (projects.get(row.project) or {}).get("project_name") or "", "person": (people.get(row.salesperson) or {}).get("full_name") or row.salesperson,
			"temperature": met.get("temperature") or "", "deciders": met.get("deciders") or "",
			"mobile": read_number(lead.get("mobile_no"), row.company) or "", "email": lead.get("email_id") or "",
			"late": (getdate(nowdate()) - getdate(row.due_on)).days, "mine": row.salesperson == frappe.session.user,
		})


def of_lead(lead):
	"""What was done for a lead and what is still to do, for its client sheet: the newest first."""
	return frappe.get_list(
		DOCTYPE, filters={"lead": lead, "status": ["!=", "Not Needed"]}, fields=["name", "kind", "about", "due_on", "status", "done_on", "how", "note"],
		order_by="due_on desc, creation desc", limit_page_length=20,
	)


def lead_changed(doc, method=None):
	"""Nothing is left to do for a lead that asked not to be contacted, or that was lost."""
	if doc.status in CLOSED and doc.has_value_changed("status"):
		for name in frappe.get_all(DOCTYPE, filters={"lead": doc.name, "status": "Open"}, pluck="name"):
			_close(name, "Not Needed", note=_("The lead was marked {0}.").format(_(doc.status)))


def forget_meeting(doc, method=None):
	frappe.db.delete(DOCTYPE, {"meeting": doc.name})
