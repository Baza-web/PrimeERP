# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Takes the sample data away again: every record listed in `Demo Record`, newest first, cancelled
and then deleted, with the ledger lines, stock lines and history it caused. Nothing else."""

import frappe
from frappe.model.rename_doc import get_link_fields

from primeos.demo import registry
from primeos.demo.loader import check_site
from primeos.prime_os.quiet import quiet

# what Frappe writes about a record: (kind, field naming the record's kind, field naming the record)
NOTES = (
	("Version", "ref_doctype", "docname"), ("Comment", "reference_doctype", "reference_name"),
	("ToDo", "reference_type", "reference_name"), ("DocShare", "share_doctype", "share_name"),
	("View Log", "reference_doctype", "reference_name"), ("Document Follow", "ref_doctype", "ref_docname"),
	("Notification Log", "document_type", "document_name"), ("Activity Log", "reference_doctype", "reference_name"),
)
LEDGERS = ("GL Entry", "Payment Ledger Entry", "Stock Ledger Entry", "Repost Item Valuation")
# followed by the record they hang on, or a person's note about it: gone with the record
GO_ALONG = registry.SIDE_EFFECTS | {
	"ToDo", "DocShare", "Document Follow", "Communication", "Communication Link", "Tag Link", "File",
	"Notification Settings", "Buyer Link", "Client Meeting", "Meeting Follow-up", "Sales Answer", "Buyer Contact",
	"Hold Request", "Home Offer", "Family Opinion", "Home Look", "Payment Reminder", "Marketing Link",
	"Leave Application", "Leave Allocation", "Leave Ledger Entry", "Attendance",
}
# days off and attendance somebody tried out on a made-up person: gone with that person
STAFF_DAYS = ("Attendance", "Leave Ledger Entry", "Leave Application", "Leave Allocation")
CHUNK = 500


def remove(confirm=None, discard_edits=0):
	"""Take the sample data away. `confirm` is this site's name.

	Stops, with the list, when a person has changed a sample record since it was loaded or has tied
	a record of their own to one. `discard_edits=1` lets the changed sample records go too; a real
	record tied to a sample one always stops it: move or remove that first."""
	check_site(confirm)
	rows, gone = registry.still_there(registry.records())
	if not rows and not gone and not registry.loaded():
		frappe.throw("There is no sample data on this site.")

	linked = tied_records(rows)
	edited = [] if frappe.utils.cint(discard_edits) else edited_records(rows) + added_files(rows)
	if linked or edited:
		lines = []
		if linked:
			lines.append("Real records are tied to sample ones. Move or remove these first:")
			lines += [f"  {doctype} {name} (uses {used})" for doctype, name, used in linked[:50]]
		if edited:
			lines.append("People have changed these sample records (discard_edits=1 removes them all the same):")
			lines += [f"  {doctype} {name} (by {by})" for doctype, name, by in edited[:50]]
		frappe.throw("Nothing was removed. " + "\n".join(lines))

	noted = registry.details()
	try:
		frappe.flags.removing_sample_data = True
		with quiet():
			for row in rows:
				# some go with another: a contact with its customer
				if frappe.db.exists(row.reference_doctype, row.reference_name):
					_take_away(row.reference_doctype, row.reference_name, noted.get("loaded_at"))
			_restore_series(noted.get("series") or {})
			for field, was in (noted.get("reminders") or {}).items():
				if not frappe.utils.cint(frappe.db.get_single_value("HR Settings", field)):
					frappe.db.set_single_value("HR Settings", field, was, update_modified=False)
			frappe.db.delete(registry.DOCTYPE)
			registry.set_details(None)
	except Exception:
		frappe.db.rollback()
		raise
	finally:
		frappe.flags.removing_sample_data = False
	return {"removed": len(rows), "already_gone": gone}


def _take_away(doctype, name, since):
	doc = frappe.get_doc(doctype, name)
	if doc.docstatus == 1:
		doc.flags.ignore_permissions = True
		doc.cancel()
	if doc.meta.is_submittable:
		_forget_reposts({"voucher_type": doctype, "voucher_no": name})
		for ledger in LEDGERS:
			frappe.db.delete(ledger, {"voucher_type": doctype, "voucher_no": name})
	if doctype in ("Item", "Warehouse"):
		_forget_reposts({"item_code" if doctype == "Item" else "warehouse": name})
		for kind in ("Bin", "Repost Item Valuation"):
			frappe.db.delete(kind, {"item_code" if doctype == "Item" else "warehouse": name})
	if doctype == "Employee":
		for kind in STAFF_DAYS:
			names = frappe.get_all(kind, filters={"employee": name}, pluck="name", limit_page_length=0) or [""]
			for note, about, which in NOTES:
				frappe.db.delete(note, {about: kind, which: ["in", names]})
			frappe.db.delete(kind, {"employee": name})
	# force: that nothing else uses it was checked before the first one was touched
	frappe.delete_doc(doctype, name, force=True, ignore_permissions=True, delete_permanently=True)
	# only what was written since: an older note under this name is about something else, now gone
	for kind, about, which in NOTES:
		frappe.db.delete(kind, {about: doctype, which: name, "creation": [">=", since]})
	frappe.db.set_value(
		"Communication", {"reference_doctype": doctype, "reference_name": name},
		{"reference_doctype": None, "reference_name": None}, update_modified=False,
	)
	if doctype == "Sale Payment Plan":
		# the overdue alerts name the instalment, not the plan
		rows = [r.name for r in doc.installments]
		frappe.db.delete("Notification Log", {
			"document_type": "Payment Plan Installment Row", "document_name": ["in", rows or [""]],
		})


def _forget_reposts(filters):
	"""ERPNext works stock values out again in the background, and keeps a file and notes about it."""
	reposts = frappe.get_all("Repost Item Valuation", filters=filters, pluck="name")
	if not reposts:
		return
	for name in frappe.get_all(
		"File", filters={"attached_to_doctype": "Repost Item Valuation", "attached_to_name": ["in", reposts]}, pluck="name"
	):
		frappe.delete_doc("File", name, force=True, ignore_permissions=True, delete_permanently=True)
	frappe.db.delete("Comment", {"reference_doctype": "Repost Item Valuation", "reference_name": ["in", reposts]})


def _restore_series(before):
	"""Put each number series back where it was, unless a real record has been numbered since."""
	noted = before.get("before") or {}
	after = before.get("after") or {}
	now = registry.series()
	for name, reached in after.items():
		start = noted.get(name)
		if reached == start or name not in now or now[name] > reached:
			continue
		if start is None:
			frappe.db.sql("delete from `tabSeries` where name = %s", name)
		else:
			frappe.db.sql("update `tabSeries` set current = %s where name = %s", (start, name))


def edited_records(rows):
	"""Sample records changed by a person since: (doctype, name, who). The nightly jobs run as
	Administrator, as the loader did, and do not count."""
	out = []
	for doctype, group in _by_doctype(rows).items():
		noted = {r.reference_name: r.record_modified for r in group}
		for names in _chunks(list(noted)):
			for row in frappe.get_all(
				doctype, filters={"name": ["in", names]}, fields=["name", "modified", "modified_by"], limit_page_length=0
			):
				if str(row.modified) != noted[row.name] and row.modified_by != "Administrator":
					out.append((doctype, row.name, row.modified_by))
	return sorted(out)


def added_files(rows):
	"""Files and messages a person has put on a sample record since: they would go with it."""
	sample = {(r.reference_doctype, r.reference_name) for r in rows}
	since = registry.details().get("loaded_at") or ""
	out = []
	for kind, about, which in (
		("File", "attached_to_doctype", "attached_to_name"), ("Communication", "reference_doctype", "reference_name"),
	):
		for row in frappe.get_all(
			kind, filters={about: ["in", sorted({d for d, _n in sample}) or [""]], "creation": [">=", since], "owner": ["!=", "Administrator"]},
			fields=["name", "owner", f"{about} as d", f"{which} as n"], limit_page_length=0,
		):
			if (row.d, row.n) in sample:
				out.append((kind, f"{row.name} on {row.d} {row.n}", row.owner))
	return out


def tied_records(rows):
	"""Records that are not sample data but point at a sample record: (doctype, name, sample).

	One last changed before the sample was loaded cannot mean the sample: it names something else
	that had the same number and is gone."""
	from frappe.model.dynamic_links import get_dynamic_links

	sample = {(r.reference_doctype, r.reference_name) for r in rows}
	found = set()
	since = registry.details().get("loaded_at") or ""

	def look(table, fieldname, target, extra=None):
		meta = frappe.get_meta(table)
		if table in GO_ALONG or meta.issingle or meta.get("is_virtual") or not frappe.db.table_exists(table):
			return
		fields = ["name", "modified", f"`{fieldname}` as used"] + (["parenttype", "parent"] if meta.istable else [])
		names = [n for d, n in sample if d == target]
		for chunk in _chunks(names):
			for row in frappe.get_all(
				table, filters={fieldname: ["in", chunk], **(extra or {})}, fields=fields, limit_page_length=0
			):
				owner = (row.parenttype, row.parent) if meta.istable else (table, row.name)
				if owner not in sample and owner[0] not in GO_ALONG and str(row.modified) >= since:
					found.add((*owner, f"{target} {row.used}"))

	kinds = {d for d, _n in sample}
	for doctype in kinds:
		for link in get_link_fields(doctype):
			if not link["issingle"]:
				look(link["parent"], link["fieldname"], doctype)
			elif (doctype, used := frappe.db.get_single_value(link["parent"], link["fieldname"])) in sample:
				found.add((link["parent"], link["fieldname"], f"{doctype} {used}"))
	for df in get_dynamic_links():
		if df.parent in GO_ALONG or not frappe.db.table_exists(df.parent) or not frappe.get_meta(df.parent).has_field(df.options):
			continue
		for doctype in kinds & set(frappe.get_all(df.parent, distinct=True, pluck=df.options, limit_page_length=0)):
			look(df.parent, df.fieldname, doctype, {df.options: doctype})
	return sorted(found)


def _by_doctype(rows):
	out = {}
	for row in rows:
		out.setdefault(row.reference_doctype, []).append(row)
	return out


def _chunks(items):
	return (items[i:i + CHUNK] for i in range(0, len(items), CHUNK))
