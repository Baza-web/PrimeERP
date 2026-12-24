# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""The homes of a new project in one go (DECISIONS D50): the same homes on each floor from one to
another, or a row of houses with no floors. It is counted and shown first; then all of them are
entered, each by an ordinary insert, or none."""

import json
import re

import frappe
from frappe import _
from frappe.utils import cint, flt

from primeos.prime_os.access import company_scope
from primeos.property.studio import parse_floor

MOST = 1000  # in one go
CODE = 40  # letters in a home's code


def _initials(words):
	parts = re.findall(r"[A-Za-z0-9]+", words or "")
	return ("".join(p[0] for p in parts) if len(parts) > 1 else "".join(parts)[:3]).upper()


def _prefix(project_name, tower, number=""):
	"""Ocean View, Tower A -> OV-A; a name in Sinhala or Tamil letters gives the project's number"""
	last = re.findall(r"[A-Za-z0-9]+", tower or "")
	return "-".join(filter(None, [_initials(project_name)[:4] or re.sub(r"[^A-Za-z0-9]+", "", number)[:12], (last[-1][:4] if last else "").upper()]))


def _floors(low, high):
	if low in (None, "") and high in (None, ""):
		return [None]
	first, last = parse_floor(low if low not in (None, "") else high), parse_floor(high if high not in (None, "") else low)
	if first is None or last is None:
		frappe.throw(_("A floor is a whole number: 12 for the 12th floor, 0 for the ground floor, -1 for a basement."))
	if last < first:
		frappe.throw(_("The last floor is below the first one."))
	return list(range(first, last + 1))


def _lines(lines, project):
	rows = json.loads(lines) if isinstance(lines, str) else lines
	if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
		frappe.throw(_("Say which homes to add."))
	types = {t.name: t for t in frappe.get_all("Unit Type", filters={"project": project}, fields=["name", "type_name", "size_sqft", "unit_count"])}
	out = []
	for r in rows[:50]:
		n = cint(r.get("count"))
		if n < 1:
			continue
		if r.get("unit_type") not in types:
			frappe.throw(_("Choose a home type of this project on every line."))
		if flt(r.get("price")) < 0:
			frappe.throw(_("A price cannot be below zero."))
		out.append(frappe._dict(type=types[r["unit_type"]], count=n, view=(str(r.get("view") or "")).strip()[:140], price=flt(r.get("price"))))
	return out, types


@frappe.whitelist(methods=["POST"])
def add(project, lines, tower=None, floor_from=None, floor_to=None, prefix=None, apply=0):
	frappe.has_permission("Property Unit", "create", throw=True)
	found = frappe.db.get_value("Project", project, ["name", "project_name", "company"], as_dict=True) if isinstance(project, str) else None
	if not found:
		frappe.throw(_("Choose the project first."))
	company_scope(found.company)
	tower = (tower or "").strip()[:140]
	floors, (wanted, types) = _floors(floor_from, floor_to), _lines(lines, project)
	prefix = re.sub(r"[^A-Za-z0-9-]+", "-", (prefix or "").strip()).strip("-")[:20] or _prefix(found.project_name, tower, project)
	each = sum(line.count for line in wanted)
	total = each * len(floors)
	if total > MOST:
		frappe.throw(_("That is {0} homes. Add at most {1} in one go: fewer floors at a time.").format(total, MOST))
	taken = {c.lower() for c in frappe.get_all("Property Unit", filters={"unit_code": ["like", f"{prefix}%"]}, pluck="unit_code")}
	homes = []
	for floor in floors:
		n = 0
		for line in wanted:
			for _i in range(line.count):
				while True:
					n += 1
					code = f"{prefix}-{n:03d}" if floor is None else f"{prefix}-{'B' if floor < 0 else ''}{abs(floor):02d}{n:02d}"
					if code.lower() not in taken:
						break
				taken.add(code.lower())
				homes.append((code[:CODE], floor, line))
	here = [
		r for r in frappe.get_all("Property Unit", filters={"project": project}, fields=["tower", "floor_no"], limit_page_length=0)
		if (r.tower or "").strip().lower() == tower.lower() and parse_floor(r.floor_no) in floors
	]
	out = {
		"homes": total, "each": each, "floors": 0 if floors == [None] else len(floors), "prefix": prefix, "already": len(here),
		"first": homes[0][0] if homes else "", "last": homes[-1][0] if homes else "", "added": 0,
	}
	if not cint(apply):
		return out
	if not homes:
		frappe.throw(_("Say how many homes there are."))
	for code, floor, line in homes:
		frappe.get_doc({
			"doctype": "Property Unit", "unit_code": code, "project": project, "company": found.company, "unit_type": line.type.name, "tower": tower,
			"floor_no": "" if floor is None else str(floor), "view": line.view, "size_sqft": line.type.size_sqft, "list_price": line.price or None, "status": "Available",
		}).insert()
	# the type says how many there are of it: never fewer than are entered
	for name in {line.type.name for line in wanted}:
		n = frappe.db.count("Property Unit", {"unit_type": name})
		if n > cint(types[name].unit_count):
			frappe.db.set_value("Unit Type", name, "unit_count", n)
	return {**out, "added": total}
