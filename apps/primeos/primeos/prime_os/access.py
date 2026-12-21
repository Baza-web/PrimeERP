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
