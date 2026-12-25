# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""The interest map (DECISIONS D61): which homes of a project buyers look at, love and ask for.

It counts buyers, not clicks. A buyer who opened a home ten times, put a heart on it and came to see it is
one buyer, and one under each of the things they did. Everything is read from what is on record already:
private pages, meetings, visits and hold requests. Passers-by who scanned a printed code are not known, so
they are counted apart and never added to the buyers."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, cstr, flt, getdate, nowdate

from primeos.prime_os.access import company_scope
from primeos.property import buyer_link, studio

SIGNS = ("looked", "loved", "meeting", "visit", "hold")
PERIODS = (7, 30, 90)


def _project(name):
	frappe.has_permission("Buyer Link", "read", throw=True)
	found = frappe.db.get_value("Project", name, ["name", "project_name", "company"], as_dict=True) if isinstance(name, str) else None
	if not found or not found.company:
		frappe.throw(_("Choose a project."))
	company_scope(found.company)
	return found


def _signs(project, since):
	"""(sign, home, buyer, day, whether it is sample data) of everything on record. A buyer is the lead
	where there is one, so that a page and a meeting of one person are one buyer."""
	from primeos.sales_pipeline.assistant import _leads_of

	links = frappe.get_all("Buyer Link", filters={"project": project}, fields=["name", "company", "mobile", "email", "favourites", "favourites_on"], limit_page_length=0)
	leads = _leads_of(links)
	visits = frappe.get_all(
		"Site Visit", filters={"project": project, "property_unit": ["is", "set"], "status": ["!=", "Cancelled"]},
		fields=["lead", "property_unit", "buyer_link", "requested_on", "scheduled_on", "creation", "is_sample_data"], limit_page_length=0,
	)
	holds = frappe.get_all(
		"Hold Request", filters={"project": project, "status": ["!=", "Withdrawn"]}, fields=["lead", "property_unit", "buyer_link", "asked_on", "is_sample_data"], limit_page_length=0,
	)
	# asking on the page made the lead, whose number may since have been written differently
	for r in (*visits, *holds):
		if r.buyer_link and r.lead:
			leads[r.buyer_link] = r.lead
	who = lambda link: leads.get(link) or f"page:{link}"  # noqa: E731

	for r in frappe.get_all("Home Look", filters={"project": project, "source": ["in", ["Page", "Family"]]}, fields=["property_unit", "buyer_link", "looked_on"], limit_page_length=0):
		if r.buyer_link:
			yield "looked", r.property_unit, who(r.buyer_link), r.looked_on, False
	for r in links:
		for home in cstr(r.favourites).split("\n"):
			if home and r.favourites_on:
				yield "loved", home, who(r.name), r.favourites_on, False
	for r in frappe.get_all("Family Opinion", filters={"project": project, "opinion": "Love it"}, fields=["property_unit", "buyer_link", "given_on"], limit_page_length=0):
		yield "loved", r.property_unit, who(r.buyer_link), r.given_on, False
	met = frappe.get_all("Client Meeting", filters={"project": project}, fields=["name", "lead", "held_on", "first_choice", "second_choice", "looked_at"], limit_page_length=0)
	liked = {}
	for r in frappe.get_all(
		"Buyer Link Home", filters={"parenttype": "Client Meeting", "parent": ["in", [m.name for m in met]]}, fields=["parent", "property_unit"], limit_page_length=0,
	) if met else []:
		liked.setdefault(r.parent, []).append(r.property_unit)
	for r in met:
		for home in {*liked.get(r.name, []), r.first_choice, r.second_choice, *cstr(r.looked_at).split("\n")} - {None, ""}:
			yield "meeting", home, r.lead, r.held_on, False
	for r in visits:
		if r.lead:
			yield "visit", r.property_unit, r.lead, r.requested_on or r.creation, bool(r.is_sample_data)
	for r in holds:
		if r.lead:
			yield "hold", r.property_unit, r.lead, r.asked_on, bool(r.is_sample_data)


def _since(days):
	return getdate(add_days(nowdate(), 1 - cint(days))) if cint(days) in PERIODS else None


def _within(rows, since):
	return (r for r in rows if since is None or (r[3] and getdate(r[3]) >= since))


@frappe.whitelist()
def report(project, days=0):
	"""Every home of the project, with how many buyers showed interest in it and how."""
	project, since = _project(project), _since(days)
	homes = frappe.get_all(
		"Property Unit", filters={"project": project.name},
		fields=["name", "unit_code", "tower", "floor_no", "position", "status", "status_is_demo", "unit_type", "view", "size_sqft"], limit_page_length=0,
	)
	kinds = {k.name: k for k in frappe.get_all("Unit Type", filters={"project": project.name}, fields=["name", "type_name", "bedrooms", "size_sqft", "storeys", "residence_class"])}
	known, people, buyers, sample = {h.name for h in homes}, {}, set(), False
	for sign, home, buyer, _day, made_up in _within(_signs(project.name, since), since):
		if home in known and buyer:
			people.setdefault(home, {}).setdefault(sign, set()).add(buyer)
			buyers.add(buyer)
			sample = sample or made_up
	scans = dict(frappe.get_all(
		"Home Look", filters={"project": project.name, "source": "Code", **({"looked_on": [">=", since]} if since else {})},
		fields=["property_unit", "sum(times)"], group_by="property_unit", as_list=True,
	))
	out = []
	for h in sorted(homes, key=lambda h: (cstr(h.tower), studio.parse_floor(h.floor_no) or 0, buyer_link._natural(h.unit_code))):
		kind, did = kinds.get(h.unit_type) or frappe._dict(), people.get(h.name, {})
		out.append({
			"name": h.name, "code": h.unit_code, "tower": cstr(h.tower).strip(), "floor": studio.parse_floor(h.floor_no), "place": h.position or "",
			"status": h.status, "demo_status": bool(h.status_is_demo), "type": kind.type_name or "", "bedrooms": cint(kind.bedrooms) or None, "view": cstr(h.view).strip(),
			"size_sqft": flt(h.size_sqft) or flt(kind.size_sqft) or None, "storeys": studio.storeys_of(kind) if kind else 1,
			"all": len(set().union(*did.values())) if did else 0, **{sign: len(did.get(sign, ())) for sign in SIGNS}, "scans": cint(scans.get(h.name)),
		})
	return {
		"project": project.name, "project_name": project.project_name, "homes": out, "buyers": len(buyers), "sample": sample,
		"scans": sum(cint(v) for v in scans.values()),
	}


@frappe.whitelist()
def who(property_unit, days=0):
	"""The buyers behind one home, the latest first: only those the person may see."""
	unit = frappe.db.get_value("Property Unit", property_unit, ["name", "project", "unit_code"], as_dict=True) if isinstance(property_unit, str) else None
	if not unit or not unit.project:
		frappe.throw(_("Choose a home."))
	project, since, found = _project(unit.project), _since(days), {}
	for sign, home, buyer, day, _made_up in _within(_signs(project.name, since), since):
		if home == unit.name and buyer:
			row = found.setdefault(buyer, {"signs": set(), "last": None})
			row["signs"].add(sign)
			row["last"] = max(filter(None, (row["last"], getdate(day) if day else None)), default=None)
	pages = [k.removeprefix("page:") for k in found if k.startswith("page:")]
	named = {f"page:{r.name}": (r.buyer_name, r.owner, None) for r in frappe.get_list(
		"Buyer Link", filters={"name": ["in", pages]}, fields=["name", "buyer_name", "owner"], limit_page_length=0,
	)} if pages else {}
	leads = [k for k in found if not k.startswith("page:")]
	if leads and frappe.has_permission("Lead", "read"):
		named.update({r.name: (r.lead_name or r.name, r.lead_owner, r.name) for r in frappe.get_list(
			"Lead", filters={"name": ["in", leads]}, fields=["name", "lead_name", "lead_owner"], limit_page_length=0,
		)})
	users = dict(frappe.get_all("User", filters={"name": ["in", list({v[1] for v in named.values() if v[1]})]}, fields=["name", "full_name"], as_list=True)) if named else {}
	rows = [{
		"buyer": named[k][0], "person": users.get(named[k][1]) or "", "lead": named[k][2], "signs": [s for s in SIGNS if s in v["signs"]], "last": v["last"],
	} for k, v in found.items() if k in named]
	rows.sort(key=lambda r: (cstr(r["last"]), len(r["signs"])), reverse=True)
	return {"code": unit.unit_code, "rows": rows, "hidden": len(found) - len(rows)}
