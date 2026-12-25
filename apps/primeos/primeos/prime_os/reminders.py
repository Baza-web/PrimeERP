# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Reminding buyers of their instalments (DECISIONS D63): who is late or about to be due, who was
reminded already, and what they promised.

One line for each payment plan, so that a buyer with three late instalments gets one message and not
three. The message is written on the screen and sent by a person, from their own phone: nothing goes
out by itself, no AI model is asked, and it costs nothing.

A buyer who was reminded is left in peace for some days, and one who gave a day to pay by is left until
that day. If the day passes and the money has not come, they are first on the list."""

import frappe
from frappe import _
from frappe.permissions import has_permission
from frappe.utils import add_days, cint, cstr, date_diff, flt, getdate, now_datetime, nowdate

from primeos.demo import names as demo_names
from primeos.prime_os.access import company_scope
from primeos.prime_os.collections import can_receive
from primeos.prime_os.collections_report import _all_installment_rows
from primeos.prime_os.payment_plan_utils import TOLERANCE

DOCTYPE = "Payment Reminder"
AHEAD = 7  # days before its day an instalment may be mentioned
REST = 5  # days a buyer who was reminded is left in peace
FURTHEST = 90  # days ahead a promise may be
HOWS = ("WhatsApp", "Email", "Call", "Video call", "Met in person")
CALLS = ("Call", "Video call")  # only these can go unanswered
KEPT = 5  # of the reminders before, on the screen


def _owed(row):
	return flt(row.amount) - flt(row.paid_amount)


def _may():
	# one plan that was shared with somebody does not open the list of all of them
	if not has_permission("Sale Payment Plan", "read", raise_exception=False, ignore_share_permissions=True):
		frappe.throw(_("You may not see the payment plans."), frappe.PermissionError)


def _open_rows(scope):
	"""The instalments with a day and money still owed, by plan, the oldest first."""
	plans = {}
	for row in _all_installment_rows(scope):
		if row.due_date and _owed(row) > TOLERANCE:
			plans.setdefault(row.plan, []).append(row)
	for rows in plans.values():
		rows.sort(key=lambda r: (getdate(r.due_date), cint(r.installment_no)))
	return plans


def _before(plans):
	"""The reminders written down for each plan, the newest first."""
	out = {}
	for r in frappe.get_all(
		DOCTYPE, filters={"plan": ["in", list(plans)]}, order_by="reminded_on desc, creation desc", limit_page_length=0,
		fields=["name", "plan", "customer", "company", "reminded_on", "reminded_by", "how", "reached", "promised_on", "instalments", "note"],
	) if plans else []:
		out.setdefault(r.plan, []).append(r)
	return out


def _promises(reminders):
	"""For each instalment, the last day the buyer gave for it. A later talk without a new day does not
	undo it, and a day given for another instalment has nothing to do with it."""
	given = {}
	for r in reminders:
		if r.promised_on:
			for row in cstr(r.instalments).split():
				given.setdefault(row, r)
	return given


def _split(reminders, rows, today):
	"""The instalments a day to come was given for, those that are due with none, and those whose day has passed."""
	given = _promises(reminders)
	waits = [r for r in rows if r.row_name in given and getdate(given[r.row_name].promised_on) >= today]
	due = [r for r in rows if r not in waits and getdate(r.due_date) <= today]
	return given, waits, due, [r for r in due if r.row_name in given]


def _rests(reminders, given, waits, due, broken, today):
	"""Why the buyer is not to be reminded again today: (word, until), or None."""
	last = reminders[0] if reminders else None
	if waits and not due:
		return "promised", min(getdate(given[r.row_name].promised_on) for r in waits)
	if not last:
		return None
	if getdate(last.reminded_on) == today:
		return ("reminded", None) if last.reached else ("no_answer", None)
	reached = next((r for r in reminders if r.reached), None)
	# a day that was given and has passed is asked about at once, unless that was done
	if not reached or (broken and getdate(reached.reminded_on) <= max(getdate(given[r.row_name].promised_on) for r in broken)):
		return None
	until = getdate(add_days(getdate(reached.reminded_on), REST))
	return ("reminded", until) if until > today else None


def _people(rows):
	"""Name, number and mail of each buyer. They are given to whoever may read the plan: asking for the
	money is what those are for."""
	names = list({r.customer for r in rows})
	return {
		r.name: r for r in frappe.get_all("Customer", filters={"name": ["in", names]}, fields=["name", "customer_name", "mobile_no", "email_id", "lead_name"], limit_page_length=0)
	} if names else {}


@frappe.whitelist()
def today(company=None):
	"""Every buyer whose instalment is late or due within the week, the most pressing first."""
	from primeos.property.buyer_link import read_number

	_may()
	day = getdate(nowdate())
	near = getdate(add_days(day, AHEAD))
	plans = {}
	for name, rows in _open_rows(company_scope(company)).items():
		rows = [r for r in rows if getdate(r.due_date) <= near]
		if rows:
			plans[name] = rows
	first = [rows[0] for rows in plans.values()]
	before, people, sample = _before(plans), _people(first), demo_names("Sale Payment Plan")
	homes = {r.name: r for r in frappe.get_all("Property Unit", filters={"name": ["in", list({r.property_unit for r in first if r.property_unit})]}, fields=["name", "unit_code", "project"], limit_page_length=0)}
	projects = dict(frappe.get_all("Project", filters={"name": ["in", list({h.project for h in homes.values() if h.project})]}, fields=["name", "project_name"], as_list=True))
	leads = {r.name: r for r in frappe.get_all("Lead", filters={"name": ["in", [p.lead_name for p in people.values() if p.lead_name]]}, fields=["name", "mobile_no", "whatsapp_no", "email_id"])}
	users = {r.reminded_by for reminders in before.values() for r in reminders[:KEPT]}
	users = dict(frappe.get_all("User", filters={"name": ["in", list(users)]}, fields=["name", "full_name"], as_list=True)) if users else {}
	out = []
	for name, rows in plans.items():
		one, reminders = rows[0], before.get(name, [])
		late = [r for r in rows if getdate(r.due_date) < day]
		given, waits, due, broken = _split(reminders, rows, day)
		waiting = {r.row_name for r in waits}
		rests = _rests(reminders, given, waits, due, broken, day)
		# what the buyer is asked for now, the oldest first
		oldest = next(iter(due or [r for r in rows if r.row_name not in waiting] or rows))
		person = people.get(one.customer) or frappe._dict()
		lead = leads.get(person.get("lead_name")) or frappe._dict()
		home = homes.get(one.property_unit) or frappe._dict()
		out.append({
			"plan": name, "customer": one.customer, "name": person.get("customer_name") or one.customer, "company": one.company,
			"currency": frappe.get_cached_value("Company", one.company, "default_currency"),
			"home": home.get("unit_code") or "", "project": projects.get(home.get("project")) or "",
			"mobile": next((n for n in (read_number(v, one.company) for v in (person.get("mobile_no"), lead.whatsapp_no, lead.mobile_no) if v) if n), ""),
			"email": person.get("email_id") or lead.email_id or "",
			"rows": [{
				"row_name": r.row_name, "installment_no": r.installment_no, "label": r.period_label or _("Instalment {0}").format(r.installment_no),
				"due_date": cstr(r.due_date), "amount": flt(r.amount), "paid_amount": flt(r.paid_amount), "outstanding": flt(_owed(r), 2), "late": getdate(r.due_date) < day,
				"promised_on": cstr(given[r.row_name].promised_on) if r.row_name in given else None, "waits": r.row_name in waiting,
			} for r in rows],
			"late_days": max(0, date_diff(day, getdate(oldest.due_date))),
			"late_sum": flt(sum(_owed(r) for r in late), 2), "sum": flt(sum(_owed(r) for r in rows), 2),
			"stage": "broken" if broken else "late" if getdate(oldest.due_date) < day else "today" if getdate(oldest.due_date) == day else "soon",
			"promised_on": cstr(max(getdate(given[r.row_name].promised_on) for r in broken)) if broken else None,
			"rests": {"why": rests[0], "until": cstr(rests[1]) if rests[1] else None} if rests else None,
			"before": [{
				"on": cstr(r.reminded_on), "by": users.get(r.reminded_by) or r.reminded_by, "how": r.how, "reached": bool(r.reached),
				"promised_on": cstr(r.promised_on) if r.promised_on else None, "note": r.note or "",
			} for r in reminders[:KEPT]],
			"times": len(reminders), "sample": name in sample,
		})
	order = {"broken": 0, "late": 1, "today": 2, "soon": 3}
	out.sort(key=lambda b: (order[b["stage"]], -b["late_days"], b["rows"][0]["due_date"], b["name"]))
	return {
		"ask": [b for b in out if not b["rests"]], "rest": [b for b in out if b["rests"]],
		"ahead": AHEAD, "rest_days": REST, "today": cstr(day), "furthest": cstr(add_days(day, FURTHEST)), "can_receive": can_receive(),
	}


@frappe.whitelist(methods=["POST"])
def reminded(plan, how, instalments=None, reached=1, promised_on=None, note=None):
	"""Write down that a buyer was reminded of the instalments that were on the screen, and the day they gave."""
	if how not in HOWS:
		frappe.throw(_("Say how you did it."))
	doc = frappe.get_doc("Sale Payment Plan", cstr(plan))
	doc.check_permission("read")
	company_scope(doc.company)
	wanted = {cstr(n) for n in (frappe.parse_json(instalments) if instalments else None) or []}
	near = getdate(add_days(nowdate(), AHEAD))
	open_rows = _open_rows([doc.company]).get(doc.name, [])
	rows = [r for r in open_rows if (r.row_name in wanted if wanted else getdate(r.due_date) <= near)]
	if not rows:
		frappe.throw(_("Nothing is owed on these instalments any more. The list has been read again."))
	reached = bool(cint(reached)) or how not in CALLS
	day = None
	if promised_on and reached:
		day = getdate(promised_on)
		if not getdate(nowdate()) <= day <= getdate(add_days(nowdate(), FURTHEST)):
			frappe.throw(_("The day they pay by is today or within the next {0} days.").format(FURTHEST))
	reminder = frappe.get_doc({
		"doctype": DOCTYPE, "plan": doc.name, "customer": doc.customer, "company": doc.company, "reminded_on": now_datetime(), "reminded_by": frappe.session.user,
		"how": how, "reached": 1 if reached else 0, "promised_on": day, "owed": flt(sum(_owed(r) for r in rows), 2),
		"instalments": "\n".join(r.row_name for r in rows), "note": cstr(note).strip()[:1000],
	}).insert(ignore_permissions=True)
	return {"name": reminder.name}


def promises(scope):
	"""For the Management Panel: the days buyers gave to pay by, where that money is still owed. An
	instalment that was put off since, with its building stage, is no longer waited for."""
	near = getdate(add_days(nowdate(), AHEAD))
	plans = {name: [r for r in rows if getdate(r.due_date) <= near] for name, rows in _open_rows(scope).items()}
	out = {}
	for name, reminders in _before(plans).items():
		given = _promises(reminders)
		for row in plans[name]:
			made = given.get(row.row_name)
			if not made:
				continue
			item = out.setdefault(made.name, frappe._dict(
				name=made.name, plan=name, owner=made.reminded_by, creation=made.reminded_on, company=row.company, customer=row.customer,
				property_unit=row.property_unit, promised_on=made.promised_on, owed=0,
			))
			item.owed += _owed(row)
	return list(out.values())


def forget(doc, method=None):
	"""What was written down about a plan goes with it."""
	frappe.db.delete(DOCTYPE, {"plan": doc.name} if doc.doctype == "Sale Payment Plan" else {"customer": doc.name})
