# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""The meeting guide in the Studio (docs/playbook, DECISIONS D45): one record for a meeting, saved as
the buyer answers, which is the client sheet shown on the lead in the CRM.

The rules that suggest homes and say how warm a buyer is live with the screen
(frontend/src/components/studio/meeting.ts); here the answers are only checked and kept."""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, getdate, now_datetime

from primeos.prime_os.access import company_scope
from primeos.property.buyer_link import known_lead, read_number
from primeos.sales_pipeline import follow_up

DOCTYPE = "Client Meeting"
CHOICES = ("purpose", "floors", "timeline", "deciders", "payment_plan", "payment_method", "funding", "temperature")
WORDS = {"view": 140, "profession": 140, "next_step": 140, "notes": 2000, "open_questions": 1000}
LISTS = ("priorities", "concerns")
MOST_HOMES = 6


def _project(name):
	company = frappe.db.get_value("Project", name, "company") if isinstance(name, str) else None
	if not company:
		frappe.throw(_("Choose a project."))
	company_scope(company)
	return company


def _meeting(name, ptype="write"):
	doc = frappe.get_doc(DOCTYPE, cstr(name))
	doc.check_permission(ptype)
	company_scope(doc.company)
	return doc


def _shown(doc):
	sheet = {f: doc.get(f) or "" for f in (*CHOICES, *WORDS, "nationality")}
	sheet.update({f: [x for x in cstr(doc.get(f)).split("\n") if x] for f in LISTS})
	sheet.update({
		"bedrooms": cint(doc.bedrooms), "budget_from": flt(doc.budget_from) or None, "budget_to": flt(doc.budget_to) or None,
		"next_step_on": cstr(doc.next_step_on or ""), "temperature_by_hand": cint(doc.temperature_by_hand),
	})
	return {
		"name": doc.name, "lead": doc.lead, "buyer_name": doc.buyer_name, "project": doc.project, "stage": doc.stage, "finished": cint(doc.finished),
		"held_on": doc.held_on, "not_to_contact": frappe.db.get_value("Lead", doc.lead, "status") == "Do Not Contact", "sheet": sheet, "homes": [row.property_unit for row in doc.homes],
		"first_choice": doc.first_choice, "second_choice": doc.second_choice,
	}


@frappe.whitelist(methods=["POST"])
def start(project, lead=None, name=None, phone=None):
	"""Begin a meeting with a lead, or with somebody new: a phone number already on a lead of this
	company is that lead, so nobody is entered twice."""
	company = _project(project)
	frappe.has_permission(DOCTYPE, "create", throw=True)
	# asked before the number is looked up, so the answer never says whether it is known
	frappe.has_permission("Lead", "create", throw=True)
	if lead:
		found = frappe.get_doc("Lead", cstr(lead))
		found.check_permission("read")
	else:
		name = cstr(name).strip()[:100]
		if not name:
			frappe.throw(_("Give the buyer's name."))
		number = None
		if cstr(phone).strip():
			number = read_number(cstr(phone)[:30], company)
			if not number:
				frappe.throw(_("Give a phone number like 077 123 4567."))
		known = known_lead(number, None, company, every=True) if number else None
		if known:
			found = frappe.get_doc("Lead", known)
			if not found.has_permission("read"):
				frappe.throw(_("The meeting could not be started with this number. Ask your sales manager."), frappe.PermissionError)
		else:
			found = frappe.get_doc({
				"doctype": "Lead", "first_name": name, "mobile_no": f"+{number}" if number else None, "company": company,
				"prime_project": project, "lead_owner": frappe.session.user,
			}).insert()
	return _shown(frappe.get_doc({
		"doctype": DOCTYPE, "lead": found.name, "project": project, "held_on": now_datetime(), "stage": 1,
	}).insert())


@frappe.whitelist()
def resume(meeting):
	return _shown(_meeting(meeting))


@frappe.whitelist()
def unfinished(project):
	"""This person's own meetings that were not finished, newest first."""
	_project(project)
	return frappe.get_list(
		DOCTYPE, filters={"project": project, "finished": 0, "left_off": 0, "salesperson": frappe.session.user},
		fields=["name", "buyer_name", "stage", "held_on"], order_by="modified desc", limit_page_length=30,
	)


@frappe.whitelist(methods=["POST"])
def save(meeting, sheet, finished=0):
	"""Keep the answers so far. Only the fields of the client sheet are taken from the screen."""
	doc = _meeting(meeting)
	given = frappe.parse_json(sheet)
	if not isinstance(given, dict):
		frappe.throw(_("The client sheet could not be read."))
	for field in CHOICES:
		if field in given:
			doc.set(field, cstr(given[field]))
	for field, most in WORDS.items():
		if field in given:
			doc.set(field, cstr(given[field]).strip()[:most])
	for field in LISTS:
		if isinstance(given.get(field), list):
			doc.set(field, "\n".join(cstr(x).strip()[:60] for x in given[field][:20]))
	if "nationality" in given:
		doc.nationality = cstr(given["nationality"]) or None
	if "bedrooms" in given:
		doc.bedrooms = max(0, cint(given["bedrooms"]))
	for field in ("budget_from", "budget_to"):
		if field in given:
			doc.set(field, flt(given[field]))
	if "next_step_on" in given:
		try:
			doc.next_step_on = getdate(given["next_step_on"]) if cstr(given["next_step_on"]) else None
		except Exception:
			frappe.throw(_("The date of the next step is not right."))
	if "stage" in given:
		doc.stage = cint(given["stage"])
	doc.temperature_by_hand = cint(given.get("temperature_by_hand", doc.temperature_by_hand))
	if isinstance(given.get("homes"), list):
		doc.set("homes", [{"property_unit": cstr(h)} for h in given["homes"][:MOST_HOMES]])
	for field in ("first_choice", "second_choice"):
		if field in given:
			doc.set(field, cstr(given[field] or "") or None)
	if cint(finished):
		doc.finished = 1
		doc.left_off = 0
	doc.save()
	if cint(finished):
		follow_up.after_meeting(doc)
	return {"name": doc.name, "finished": cint(doc.finished)}


@frappe.whitelist(methods=["POST"])
def leave_off(meeting):
	"""A meeting that will not go on, or was begun by mistake: it is put away without follow-ups."""
	doc = _meeting(meeting, "read")
	if doc.salesperson != frappe.session.user and not follow_up.is_manager():
		frappe.throw(_("This is for {0} to do.").format(frappe.utils.get_fullname(doc.salesperson)), frappe.PermissionError)
	if cint(doc.finished):
		frappe.throw(_("This meeting is finished already."))
	frappe.db.set_value(DOCTYPE, doc.name, "left_off", 1)
	return {"name": doc.name}


@frappe.whitelist()
def of_lead(lead):
	"""The lead's client sheet, from its latest meeting, and how many there were."""
	doc = frappe.get_doc("Lead", cstr(lead))
	doc.check_permission("read")
	company_scope(doc.company)
	if not frappe.has_permission(DOCTYPE, "read"):
		return {"count": 0, "latest": None, "follow_ups": []}
	names = frappe.get_list(DOCTYPE, filters={"lead": doc.name}, pluck="name", order_by="held_on desc, creation desc", limit_page_length=100)
	latest = _shown(frappe.get_doc(DOCTYPE, names[0])) if names else None
	if latest:
		latest["project_name"] = frappe.db.get_value("Project", latest["project"], "project_name")
		latest["currency"] = frappe.db.get_value(DOCTYPE, latest["name"], "currency")
		homes = {*latest["homes"], latest["first_choice"], latest["second_choice"]} - {None, ""}
		codes = dict(frappe.get_all("Property Unit", filters={"name": ["in", list(homes)]}, fields=["name", "unit_code"], as_list=True)) if homes else {}
		latest["homes"] = [codes.get(h, h) for h in latest["homes"]]
		latest["first_choice"] = codes.get(latest["first_choice"])
		latest["second_choice"] = codes.get(latest["second_choice"])
	return {"count": len(names), "latest": latest, "follow_ups": follow_up.of_lead(doc.name)}


def let_go_of_project(doc, method=None):
	"""A project that is deleted leaves the client sheets on their leads, closed and without it."""
	frappe.db.set_value(DOCTYPE, {"project": doc.name}, {"project": None, "finished": 1}, update_modified=False)


def forget_lead(doc, method=None):
	"""A lead that is deleted takes its client sheets with it: they are about that person."""
	names = frappe.get_all(DOCTYPE, filters={"lead": doc.name}, pluck="name")
	frappe.db.delete(follow_up.DOCTYPE, {"lead": doc.name})
	frappe.db.delete("Buyer Contact", {"about_type": "Lead", "about": doc.name})
	if names:
		frappe.db.delete("Buyer Link Home", {"parenttype": DOCTYPE, "parent": ["in", names]})
		frappe.db.delete(DOCTYPE, {"name": ["in", names]})
