# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""For sales managers: what the meetings of the last weeks show (DECISIONS D46). Counts of what was
written down, and nothing worked out beyond that."""

from collections import Counter

import frappe
from frappe import _
from frappe.utils import add_days, cint, cstr, getdate, nowdate

from primeos.prime_os.access import company_filters, company_scope
from primeos.sales_pipeline import answers, follow_up

PERIODS = (7, 30, 90, 365)
MOST = 5000
SHOWN = 20
OVER = (*follow_up.CLOSED, "Converted")


@frappe.whitelist()
def overview(company=None, project=None, days=30):
	if not follow_up.is_manager():
		frappe.throw(_("This is for sales managers."), frappe.PermissionError)
	scope, today = company_scope(company), getdate(nowdate())
	days = cint(days) if cint(days) in PERIODS else 30
	filters = {**company_filters(scope), **({"project": cstr(project)} if project else {})}
	rows = frappe.get_list(
		"Client Meeting", filters={**filters, "held_on": [">=", add_days(today, 1 - days)]},
		fields=["name", "lead", "buyer_name", "project", "held_on", "salesperson", "stage", "finished", "purpose", "bedrooms", "concerns", "temperature"],
		order_by="held_on desc", limit_page_length=MOST,
	)
	# one still open today may be going on now
	stopped = [r for r in rows if not r.finished and getdate(r.held_on) < today]
	latest = {}
	for row in rows:
		latest.setdefault(row.lead, row)
	return {
		"days": days, "meetings": len(rows), "finished": sum(1 for r in rows if r.finished), "buyers": len(latest), "more": len(rows) >= MOST,
		"stopped": len(stopped), "stages": _sorted(Counter(cint(r.stage) for r in stopped), by_key=True),
		"temperature": Counter(r.temperature for r in latest.values() if r.temperature),
		"concerns": _concerns(rows), "purposes": _sorted(Counter(r.purpose for r in latest.values() if r.purpose)),
		"bedrooms": _sorted(Counter(cint(r.bedrooms) for r in latest.values() if cint(r.bedrooms)), by_key=True),
		"hot": _hot(latest.values()), "people": _people(rows, filters, today, days),
	}


def _sorted(counts, by_key=False):
	return [{"what": k, "n": n} for k, n in sorted(counts.items(), key=(lambda i: i[0]) if by_key else (lambda i: (-i[1], cstr(i[0]))))]


def _concerns(rows):
	"""What buyers were unsure about, and in which projects no confirmed answer waits for them."""
	counts, where = Counter(), {}
	for row in rows:
		for topic in {t for t in cstr(row.concerns).split("\n") if t}:
			counts[topic] += 1
			if row.project:
				where.setdefault(topic, set()).add(row.project)
	projects = {p for used in where.values() for p in used}
	missing = {p: answers.unconfirmed(p) for p in projects}
	names = dict(frappe.get_all("Project", filters={"name": ["in", list(projects)]}, fields=["name", "project_name"], as_list=True)) if projects else {}
	return [
		{**c, "unanswered": [{"project": p, "name": names.get(p, p)} for p in sorted(where.get(c["what"], ())) if c["what"] in missing[p]]}
		for c in _sorted(counts)
	]


def _hot(latest):
	"""Buyers who left hot and for whom no next step is open."""
	hot = [r for r in latest if r.temperature == "Hot" and r.finished]
	if not hot:
		return {"rows": [], "total": 0}
	leads = [r.lead for r in hot]
	planned = set(frappe.get_all(follow_up.DOCTYPE, filters={"lead": ["in", leads], "kind": "Next step", "status": "Open"}, pluck="lead"))
	over = set(frappe.get_all("Lead", filters={"name": ["in", leads], "status": ["in", OVER]}, pluck="name"))
	left = [r for r in hot if r.lead not in planned and r.lead not in over]
	names = _names({r.salesperson for r in left})
	return {"total": len(left), "rows": [
		{"lead": r.lead, "buyer_name": r.buyer_name, "held_on": cstr(r.held_on), "person": names.get(r.salesperson, r.salesperson)} for r in left[:SHOWN]
	]}


def _names(users):
	return dict(frappe.get_all("User", filters={"name": ["in", list(users)]}, fields=["name", "full_name"], as_list=True)) if users else {}


def _people(rows, filters, today, days):
	"""Each salesperson: meetings held and finished, follow-ups done, and those late now."""
	out = {}
	def of(user):
		return out.setdefault(user, {"meetings": 0, "finished": 0, "done": 0, "late": 0})
	for row in rows:
		of(row.salesperson)["meetings"] += 1
		of(row.salesperson)["finished"] += cint(row.finished)
	for row in frappe.get_list(
		follow_up.DOCTYPE, filters={**filters, "status": "Done", "done_on": [">=", add_days(today, 1 - days)]}, fields=["salesperson"], limit_page_length=MOST,
	):
		of(row.salesperson)["done"] += 1
	for row in frappe.get_list(
		follow_up.DOCTYPE, filters={**filters, "status": "Open", "due_on": ["<", today]}, fields=["salesperson"], limit_page_length=MOST,
	):
		of(row.salesperson)["late"] += 1
	names = _names(set(out))
	return sorted(({"person": names.get(u, u), **n} for u, n in out.items()), key=lambda r: (-r["meetings"], r["person"]))
