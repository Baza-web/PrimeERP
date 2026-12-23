# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""What the sample data loader made: the list `remove` works from."""

import json

import frappe

from primeos.prime_os.branding import SAMPLE_KEY

DOCTYPE = "Demo Record"

# Made by other records, not by us: they go with the record they belong to (see removal.py).
SIDE_EFFECTS = frozenset({
	"GL Entry", "Payment Ledger Entry", "Advance Payment Ledger Entry", "Stock Ledger Entry", "Bin",
	"Repost Item Valuation", "Version", "Comment", "Activity Log", "Notification Log", "View Log", "Access Log",
	"Route History", "Error Log", "Email Queue", "Deleted Document", DOCTYPE,
})

# plain words a real record may use too, such as a job title: they stay when the sample goes
KEPT = frozenset({"Designation"})


def loaded():
	return bool(frappe.db.get_global(SAMPLE_KEY))


def details():
	"""What was noted when the sample was loaded: the day, and how far each number series had got."""
	try:
		return json.loads(frappe.db.get_global(SAMPLE_KEY) or "{}")
	except ValueError:
		return {}


def set_details(value):
	# the defaults are cached at once: if this is rolled back, what was cached must go too
	frappe.db.after_rollback.add(lambda: frappe.clear_cache(user="__global"))
	frappe.db.set_global(SAMPLE_KEY, json.dumps(value) if value is not None else None)


def series():
	return {name: int(current or 0) for name, current in frappe.db.sql("select name, current from `tabSeries`")}


def note(made):
	"""List the records made, in the order they were made. `made` holds (doctype, name)."""
	seen = set()
	number = 0
	for doctype, name in made:
		if doctype in SIDE_EFFECTS | KEPT or (doctype, name) in seen:
			continue
		seen.add((doctype, name))
		stamps = frappe.db.get_value(doctype, name, ["modified", "creation"])
		if stamps is None:
			continue  # made and taken away again while loading
		number += 1
		frappe.get_doc({
			"doctype": DOCTYPE, "reference_doctype": doctype, "reference_name": name, "sequence": number,
			"record_modified": str(stamps[0]), "record_created": str(stamps[1]),
		}).db_insert()
	return number


def add(doctype, name):
	"""One more sample record, made after the loading: it is removed before those it was built on."""
	stamps = frappe.db.get_value(doctype, name, ["modified", "creation"])
	last = frappe.db.sql(f"select max(sequence) from `tab{DOCTYPE}`")[0][0] or 0
	frappe.get_doc({
		"doctype": DOCTYPE, "reference_doctype": doctype, "reference_name": name, "sequence": last + 1,
		"record_modified": str(stamps[0]), "record_created": str(stamps[1]),
	}).db_insert()


def records():
	return frappe.get_all(
		DOCTYPE, fields=["name", "reference_doctype", "reference_name", "sequence", "record_modified", "record_created"],
		order_by="sequence desc", limit_page_length=0,
	)


def still_there(rows):
	"""(the sample records that are still on the site, the names of those that are gone).

	A record is known by the moment it was made, not by its number: a number that was freed is given
	out again, and the real record that has it now is not ours. One that was renamed is followed."""
	have, gone = [], []
	listed = {(r.reference_doctype, r.reference_name) for r in rows}
	for row in rows:
		made = frappe.db.get_value(row.reference_doctype, row.reference_name, "creation")
		if made and str(made) == (row.record_created or str(made)):
			have.append(row)
			continue
		renamed = [
			n for n in frappe.get_all(row.reference_doctype, filters={"creation": row.record_created}, pluck="name")
			if (row.reference_doctype, n) not in listed
		] if row.record_created else []
		if len(renamed) == 1:
			row.reference_name = renamed[0]
			have.append(row)
		else:
			gone.append(f"{row.reference_doctype} {row.reference_name}")
	return have, gone


def names(doctype):
	"""The sample records of one kind. Empty when no sample data is loaded."""
	return set(frappe.get_all(DOCTYPE, filters={"reference_doctype": doctype}, pluck="reference_name"))


def status():
	counts = {}
	for row in frappe.get_all(DOCTYPE, fields=["reference_doctype", "count(*) as n"], group_by="reference_doctype"):
		counts[row.reference_doctype] = row.n
	return {"loaded": loaded(), "loaded_on": details().get("loaded_on"), "records": sum(counts.values()), "by_kind": counts}
