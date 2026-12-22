# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Saving an edit made in a PRIME OS form.

The screens send only the fields a person changed. `frappe.client.set_value` would save them over
whatever is stored now, so two people editing the same record's lines would lose one another's
work without a word. This saves the same way, with the same permission checks, but first makes
sure the record is still the one the person opened."""

import frappe
from frappe import _
from frappe.model import child_table_fields, default_fields
from frappe.utils import cstr, get_datetime, getdate


def _as_stored(meta, values):
	"""Dates as the record holds them. The fields a person did not change come from the database
	as dates; the changed ones arrive as text. A check that compares two of them (a contract's end
	against its start) would otherwise be comparing text with a date."""
	out = dict(values)
	for fieldname, value in values.items():
		if not isinstance(value, str) or not value:
			continue
		fieldtype = getattr(meta.get_field(fieldname), "fieldtype", None)
		try:
			if fieldtype == "Date":
				out[fieldname] = getdate(value)
			elif fieldtype == "Datetime":
				out[fieldname] = get_datetime(value)
		except (ValueError, TypeError):
			frappe.throw(_("{0} is not a date.").format(_(meta.get_label(fieldname))))
	return out


@frappe.whitelist(methods=["POST"])
def save_changes(doctype, name, values, modified=None):
	"""Write `values` (fieldname → value; a list replaces a child table) to one record.

	`modified` is the record's timestamp when the form loaded it. If the record has been saved
	since, nothing is written and the person is told to open it again. Permissions are the
	document's own: `save()` refuses a user who may not write it, or who is outside its company."""
	values = frappe.parse_json(values)
	if not isinstance(values, dict) or not values:
		frappe.throw(_("Nothing to save."))
	if frappe.get_meta(doctype).istable:
		frappe.throw(_("Lines are saved with the record they belong to."))
	if set(values) & set(default_fields + child_table_fields):
		frappe.throw(_("Cannot edit standard fields"))

	# read under a lock, so a save by someone else cannot slip in between this check and ours
	current = frappe.db.get_value(doctype, name, "modified", for_update=True)
	if current is None:
		frappe.throw(_("{0} {1} not found").format(_(doctype), name), frappe.DoesNotExistError)
	if modified and cstr(current) != cstr(modified):
		frappe.throw(
			_("Someone else has changed this since you opened it. Close it, open it again and make your change."),
			frappe.TimestampMismatchError,
		)

	doc = frappe.get_doc(doctype, name)
	doc.update(_as_stored(doc.meta, values))
	doc.save()
	return doc.copy_with_fieldlevel_read_permissions().as_dict()
