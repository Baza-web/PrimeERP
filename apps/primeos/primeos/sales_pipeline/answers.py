# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""What the sales team says to an objection (DECISIONS D46).

objections.json is what every project starts with: words to say at once that need no facts, a question
to ask back, and what has to be confirmed before anything is promised. A sales manager writes the
facts for a project, or changes the words, and that is kept as a Sales Answer. The sales team sees
facts only once they are confirmed; until then the screen says to promise them in writing.

Nothing a buyer says reaches the server: the screen listens and matches by itself
(frontend/src/components/studio/objections.ts)."""

import json
import os

import frappe
from frappe import _
from frappe.utils import cint, cstr

from primeos.prime_os.access import company_scope

DOCTYPE = "Sales Answer"
FIELDS = ["name", "topic", "heard", "words", "say", "ask", "fact", "confirmed", "confirmed_by", "confirmed_on"]
MOST_WORDS = 60
_starters = None


def starters():
	global _starters
	if _starters is None:
		with open(os.path.join(os.path.dirname(__file__), "objections.json")) as f:
			_starters = json.load(f)["answers"]
	return _starters


def _manager():
	return bool(frappe.has_permission(DOCTYPE, "write"))


def _project(name):
	found = frappe.db.get_value("Project", name, ["name", "project_name", "company"], as_dict=True) if isinstance(name, str) else None
	if not found or not found.company:
		frappe.throw(_("Choose a project."))
	company_scope(found.company)
	return found


def _written(project):
	return {row.topic: row for row in frappe.get_all(DOCTYPE, filters={"project": project}, fields=FIELDS, order_by="creation asc")}


def _lines(value):
	return [line.strip()[:80] for line in cstr(value).split("\n") if line.strip()][:MOST_WORDS]


def _row(project, start, own, manager):
	start = start or {}
	words = _lines(own.words) if own else start.get("words", [])
	confirmed = bool(own and cint(own.confirmed))
	row = {
		"topic": own.topic if own else start["topic"], "heard": own.heard if own else start["heard"], "words": words,
		"say": cstr(own.say if own else start["say"]).replace("{project}", project.project_name),
		"ask": cstr(own.ask if own else start["ask"]).replace("{project}", project.project_name),
		"confirm": start.get("confirm", ""), "confirmed": confirmed, "fact": own.fact if confirmed else "",
		"needs": bool(start.get("confirm") or (own and own.fact)) and not confirmed, "own": bool(own), "added": not start,
	}
	if manager:
		row.update({
			"draft": own.fact if own else "", "confirmed_on": cstr(own.confirmed_on or "") if own else "",
			"confirmed_by": frappe.utils.get_fullname(own.confirmed_by) if confirmed and own.confirmed_by else "",
		})
	return row


@frappe.whitelist()
def list_for(project):
	"""Every answer for a project: the ones it starts with, as changed, then those added to them."""
	frappe.has_permission("Client Meeting", "read", throw=True)
	project, manager = _project(project), _manager()
	own = _written(project.name)
	rows = [_row(project, start, own.pop(start["topic"], None), manager) for start in starters()]
	return {"project": project.name, "project_name": project.project_name, "manager": manager, "answers": rows + [_row(project, None, row, manager) for row in own.values()]}


@frappe.whitelist()
def projects(company=None):
	"""The projects with homes that the person may see, the largest first."""
	frappe.has_permission("Client Meeting", "read", throw=True)
	scope = company_scope(company)
	rows = frappe.db.sql(
		"""select p.name, p.project_name, p.company from `tabProject` p join `tabProperty Unit` u on u.project = p.name
		where p.status = 'Open' and ifnull(p.is_active, '') != 'No' group by p.name, p.project_name, p.company order by count(u.name) desc, p.project_name""", as_dict=True,
	)
	return [r for r in rows if r.company and (scope is None or r.company in scope) and not r.company.startswith("_Test")]


def unconfirmed(project):
	"""Topics of a project that need facts and have none confirmed."""
	own = _written(project)
	return {
		s["topic"] for s in starters() if s["confirm"] and not (own.get(s["topic"]) and cint(own[s["topic"]].confirmed))
	} | {t for t, row in own.items() if cstr(row.fact) and not cint(row.confirmed)}


@frappe.whitelist(methods=["POST"])
def save(project, topic, heard, say, ask=None, words=None, fact=None, confirmed=0, is_new=0):
	"""A sales manager's own wording and facts for one objection of a project."""
	frappe.has_permission(DOCTYPE, "write", throw=True)
	project = _project(project)
	topic = cstr(topic).strip()[:60]
	heard, say = cstr(heard).strip()[:300], cstr(say).strip()[:1000]
	if not topic or not heard or not say:
		frappe.throw(_("Give it a name, what the buyer says, and what to say back."))
	# the spelling that is there already stays: "leasehold" is Leasehold
	stored = frappe.get_all(DOCTYPE, filters={"project": project.name}, fields=["name", "topic"])
	topic = next((t for t in (*(s["topic"] for s in starters()), *(r.topic for r in stored)) if t.casefold() == topic.casefold()), topic)
	name = next((r.name for r in stored if r.topic == topic), None)
	if cint(is_new) and (name or any(s["topic"] == topic for s in starters())):
		frappe.throw(_("There is an answer called {0} already. Change that one, or choose another name.").format(topic))
	doc = frappe.get_doc(DOCTYPE, name) if name else frappe.new_doc(DOCTYPE)
	doc.update({
		"project": project.name, "topic": topic, "heard": heard, "say": say, "ask": cstr(ask).strip()[:500],
		"words": "\n".join(_lines(words)), "fact": cstr(fact).strip()[:2000], "confirmed": 1 if cint(confirmed) else 0,
	})
	doc.save()
	return _row(project, next((s for s in starters() if s["topic"] == topic), None), doc, True)


@frappe.whitelist(methods=["POST"])
def put_back(project, topic):
	"""Go back to the wording it started with, or take away one that was added."""
	frappe.has_permission(DOCTYPE, "delete", throw=True)
	name = frappe.db.get_value(DOCTYPE, {"project": _project(project).name, "topic": cstr(topic)})
	if name:
		frappe.delete_doc(DOCTYPE, name)
	return list_for(project)


def forget_project(doc, method=None):
	frappe.db.delete(DOCTYPE, {"project": doc.name})
	frappe.db.set_value("Meeting Follow-up", {"project": doc.name}, {"project": None}, update_modified=False)
