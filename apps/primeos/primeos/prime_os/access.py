# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Company scoping for PRIME OS's own report endpoints (DATABASE_ARCHITECTURE.md §7).

Directors and Staff are restricted to their companies through Frappe `User Permission` rows on
Company, set by the Admin Panel. Frappe applies those rows automatically to `frappe.get_list` and
to form/list views, but NOT to `frappe.get_all`, `frappe.db.count` or raw SQL, which is how every
cross-module report here aggregates. Without this module, a doctype-level permission check was the
only gate, and a user restricted to one company could read every company's totals and records.

Fails closed: every Company restriction row narrows the scope, including rows limited to specific
doctypes, since an aggregate report spans doctypes. A record with a blank company belongs to no
company a restricted user is assigned to, so only unrestricted users see it here.
"""

import frappe
from frappe import _
from frappe.core.doctype.user_permission.user_permission import get_user_permissions

from primeos import plans


def allowed_companies(user=None):
	"""The companies `user` may see, or None when unrestricted (no Company User Permission rows,
	e.g. a Super Admin or Administrator)."""
	rows = get_user_permissions(user or frappe.session.user).get("Company") or []
	names = sorted({row.doc for row in rows})
	return names or None


def company_scope(company=None):
	"""Resolve a report's `company` argument against the session user's access.

	An explicit company must be one the user may see, else PermissionError. No company means
	every company the user may see. Returns a list of companies, or None only for an unrestricted
	user asking for all companies."""
	allowed = allowed_companies()
	if company:
		if allowed is not None and company not in allowed:
			frappe.throw(_("You do not have access to company {0}.").format(company), frappe.PermissionError)
		return [company]
	return allowed


def set_derived_company(doc, source_field, source_doctype, allow_blank=False):
	"""Controller helper for doctypes whose company comes from a parent record (a Reservation's
	unit, a milestone's project, a target's agent). Sets `doc.company` from that parent on every
	save, so the stored value -- which is what Frappe's User Permissions match on for lists, forms
	and link pickers -- can never drift from it or be chosen by the caller, and refuses a save into
	a company the session user is not assigned to.

	`allow_blank` is for records that may legitimately belong to no company (a group-wide Payment
	Plan Template with no project)."""
	source = doc.get(source_field)
	doc.company = frappe.db.get_value(source_doctype, source, "company") if source else None
	if not doc.company and allow_blank:
		return
	allowed = allowed_companies()
	if allowed is not None and doc.company not in allowed:
		frappe.throw(
			_("You do not have access to company {0}.").format(doc.company or _("(none)")),
			frappe.PermissionError,
		)


def guard_company_scope(doc, method=None):
	"""before_validate hook on every doctype, for users restricted to some companies.

	Frappe checks permission against the values a caller submits, and only afterwards fetches
	`fetch_from` fields. So a restricted user could (a) save their own company onto another
	company's record to take it over, or (b) create or edit a record whose company is fetched
	from a parent (a quotation's unit, an agreement's reservation) in a company they have no
	access to. By the time this hook runs the fetches are done, so it checks what will actually
	be stored, and for an existing record also that the user may write the stored one. It runs
	before the controller's own validate, so a refused save does not get as far as an error
	message that quotes the other company's data."""
	refuse_non_text_links(doc)
	if doc.flags.ignore_permissions:
		return
	scope = allowed_companies()
	if scope is None:
		return
	for df in doc.meta.get_link_fields():
		if df.options != "Company" or df.ignore_user_permissions:
			continue
		value = doc.get(df.fieldname)
		if value and value not in scope:
			frappe.throw(_("You do not have access to company {0}.").format(value), frappe.PermissionError)
	if doc.is_new():
		return
	before = doc.get_doc_before_save()
	if before and not frappe.has_permission(doc.doctype, "write", doc=before):
		frappe.throw(_("You do not have access to this record."), frappe.PermissionError)


def stored(doc, ptype="write", lock=False):
	"""The record as stored, permission-checked, for a whitelisted document method to act on.

	Frappe's run_doc_method accepts the document as JSON from the caller, checks only *read* on
	the stored record, then runs the method on the caller's copy. A method that trusted `self`
	would act on whatever field values the caller sent, so each one starts from this instead.

	`lock=True` reads the row with `for update`. That both holds the row until the request ends
	and returns the latest committed values: under MariaDB's default REPEATABLE READ an ordinary
	read made after waiting on a lock still shows the row as it was when the request began."""
	fresh = frappe.get_doc(doc.doctype, doc.name, for_update=lock)
	fresh.check_permission(ptype)
	return fresh


NUMERIC_FIELDTYPES = ("Currency", "Float", "Int", "Percent", "Check")


def unchanged_since_stored(doc, fields):
	"""Refuse a submit or cancel that arrives with different values from the stored record.

	On cancel Frappe runs no validate and no link checks and writes the posted fields as sent;
	on submit it does not re-fetch `fetch_from` fields. A controller whose on_submit/on_cancel
	acts on `self.<field>` (which unit to mark sold, which reservation to reopen) calls this
	first, so those values are the stored ones.

	How two values are compared follows the field's type, never the type of what was posted: a
	posted number in a Link field is a different value, not "0 equals any name". (A float there
	would otherwise reach the query builder, which drops a float filter and matches every row.)
	With no stored record to compare against the request is refused."""
	before = doc.get_doc_before_save()
	if not before:
		frappe.throw(_("This record could not be checked against its stored copy. Reload and try again."), frappe.PermissionError)
	for fieldname in fields:
		df = doc.meta.get_field(fieldname)
		old, new = before.get(fieldname), doc.get(fieldname)
		if df and df.fieldtype in NUMERIC_FIELDTYPES:
			same = not isinstance(new, (dict, list)) and frappe.utils.flt(old) == frappe.utils.flt(new)
		else:
			same = (new is None or isinstance(new, str)) and (old or "") == (new or "")
		if not same:
			frappe.throw(
				_("{0} cannot be changed while signing or cancelling. Reload the record and try again.").format(
					doc.meta.get_label(fieldname)
				),
				frappe.PermissionError,
			)


PRIMEOS_MODULES = ("Prime OS", "Land", "Property", "Sales Pipeline", "Construction", "Engineering")


def refuse_non_text_links(doc, method=None):
	"""Part of the before_validate hook: a Link on a PRIME OS record holds a name, as text.

	Frappe's link check turns a posted non-zero number into the name of whichever record the
	database matches (the same as the caller naming that record, and checked like any other).
	It skips 0, 0.0 and false altogether, and its mandatory check lets them through, so those
	would reach the controller, where a float used as a filter matches every row."""
	if doc.meta.module not in PRIMEOS_MODULES:
		return
	for df in doc.meta.get_link_fields():
		value = doc.get(df.fieldname)
		if value is not None and not isinstance(value, str):
			frappe.throw(_("{0} must be the name of a {1}.").format(_(df.label), _(df.options)))


def company_filters(scope, fieldname="company"):
	"""frappe.get_all / frappe.db.count filters for a scope from company_scope()."""
	return {fieldname: ["in", scope]} if scope is not None else {}


def company_sql(scope, column="company"):
	"""(clause, params) to append to a raw SQL `where` for a scope from company_scope()."""
	if scope is None:
		return "", {}
	return f" and {column} in %(scope_companies)s", {"scope_companies": tuple(scope)}


def visible_companies(scope):
	"""Real (non-fixture) companies within a scope, for per-company breakdowns."""
	filters = [["name", "not like", "_Test%"]]
	if scope is not None:
		filters.append(["name", "in", scope])
	return frappe.get_all("Company", filters=filters, pluck="name", order_by="name asc")


@frappe.whitelist()
def my_company_scope():
	"""For the UI's company switcher: the session user's companies, or None when unrestricted, so a
	restricted user's "all companies" view is labelled as theirs rather than as the whole group."""
	return allowed_companies()


PERMISSION_TYPES = ("read", "write", "create", "submit", "cancel", "delete")


@frappe.whitelist()
def my_permissions(doctypes):
	"""Which doctype-level actions the session user holds, so the UI only offers buttons that can
	succeed. This is a display hint: every write still goes through Frappe's own checks."""
	doctypes = frappe.parse_json(doctypes) or []
	if isinstance(doctypes, str):
		doctypes = [doctypes]
	out = {}
	for doctype in list(dict.fromkeys(doctypes))[:60]:
		if not isinstance(doctype, str) or not frappe.db.exists("DocType", doctype):
			continue
		# what the subscription does not include is offered to nobody
		off = not plans.open_doctype(doctype)
		out[doctype] = {ptype: not off and bool(frappe.has_permission(doctype, ptype)) for ptype in PERMISSION_TYPES}
	return out
