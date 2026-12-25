# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Who may see which staff record (DECISIONS.md, D64).

Joining a sign-in to an employee would give that person the "Employee" role, and with it ERPNext and HRMS
open every record of staff to them: everybody's birthdays, leave and payslips. Our screens do not need it,
so joining does not give it (sign_in_joined). Frappe's own answer is a restriction on the user, which also
shuts them into one company and, for somebody in HR, into their own record.

Should somebody hold it all the same, or the approver's role HRMS gives, then being on the staff opens
their own record and what waits for their answer, no more. Whoever has a role that opens staff records (HR)
sees what that role opens."""

import frappe
from frappe import _

# held for being on the staff, or for answering requests: neither opens other people's records
OWN = {"Employee", "Employee Self Service"}
ANSWERS = {"Leave Approver", "Expense Approver"}
ANSWERED_BY = ("leave_approver", "expense_approver", "approver")


def employee_of(user=None):
	"""The staff record of the person signed in, while they are with the company."""
	return frappe.db.get_value("Employee", {"user_id": user or frappe.session.user, "status": "Active"})


NAMED = {"Employee": "name", "Employee Grievance": "raised_by", "Employee Referral": "referrer"}


def _whose(doctype):
	"""The field that says whose record it is; none where it is not about one of the staff."""
	field = frappe.get_meta(doctype).get_field(NAMED.get(doctype, "employee")) if doctype != "Employee" else None
	return "name" if doctype == "Employee" else field.fieldname if field and field.fieldtype == "Link" and field.options == "Employee" else None


def own_only(doctype, user=None, picking=False):
	"""True where the person may see only their own records of this kind."""
	user = user or frappe.session.user
	if user == "Administrator":
		return False
	roles = set(frappe.get_roles(user))
	if not roles & (OWN | ANSWERS) or not _whose(doctype):
		return False
	roles -= OWN | ANSWERS
	return not any(
		p.role in roles and not p.permlevel and (p.read or (picking and p.select)) for p in frappe.get_meta(doctype).permissions
	)


def _answered_by(doctype):
	# the staff record names who answers its requests: that does not open the record itself
	return [f for f in ANSWERED_BY if frappe.get_meta(doctype).has_field(f)] if doctype != "Employee" else []


def has_permission(doc, ptype=None, user=None, debug=False):
	"""For every doctype. Only ever refuses: None leaves the answer to the roles."""
	user = user or frappe.session.user
	if not own_only(doc.doctype, user, picking=ptype == "select"):
		return None
	whose, answered = _whose(doc.doctype), _answered_by(doc.doctype)
	mine = lambda row: bool(row.get(whose)) and frappe.db.get_value("Employee", row.get(whose), "user_id") == user  # noqa: E731
	kept = frappe.db.get_value(doc.doctype, doc.name, [whose, *answered], as_dict=True) if doc.name else None
	if not kept:  # new: only for oneself
		return None if mine(doc) else False
	# as it is kept, and as it would become: writing one's own name into it opens nothing
	return None if all(mine(row) or any(row.get(f) == user for f in answered) for row in (kept, doc)) else False


def _picking():
	"""A form's list to choose from, which shows names only."""
	asked = (frappe.form_dict.get("cmd") or (frappe.request.path if getattr(frappe.local, "request", None) else "") or "").rstrip("/")
	return asked.rsplit("/", 1)[-1] == "frappe.desk.search.search_link"


def query_conditions(user=None, doctype=None):
	user = user or frappe.session.user
	if not doctype or not own_only(doctype, user, picking=_picking()):
		return ""
	mine = frappe.get_all("Employee", filters={"user_id": user}, pluck="name")
	field = _whose(doctype)
	parts = [f"`tab{doctype}`.`{field}` = {frappe.db.escape(name)}" for name in mine]
	parts += [f"`tab{doctype}`.`{f}` = {frappe.db.escape(user)}" for f in _answered_by(doctype)]
	return f"({' or '.join(parts)})" if parts else "1 = 0"


def check_sign_in(doc, method=None):
	"""Employee, validate. Joining a sign-in must not shut the person into one company: see above."""
	if doc.user_id and doc.has_value_changed("user_id"):
		doc.create_user_permission = 0
	doc.flags.had_role = bool(doc.user_id) and "Employee" in _held(doc.user_id)


def _held(user):
	return set(frappe.get_all("Has Role", filters={"parent": user, "parenttype": "User"}, pluck="role"))


def sign_in_joined(doc, method=None):
	"""Employee, on_update. ERPNext has just given the role: taken back, unless somebody gave it before."""
	if doc.user_id and not doc.flags.had_role and "Employee" in _held(doc.user_id):
		user = frappe.get_doc("User", doc.user_id)
		user.flags.ignore_permissions = True
		user.remove_roles("Employee")


def close_reports():
	"""after_migrate. HRMS's reports ask the database directly, past every rule above, and some are open to
	everybody on the staff: birthdays, scores, advances. They stay with the other roles they name."""
	if not frappe.db.table_exists("Leave Application"):
		return
	open_to = frappe.get_all("Has Role", filters={"parenttype": "Report", "role": ["in", list(OWN | ANSWERS)]}, pluck="parent", distinct=True)
	for report in open_to:
		if frappe.db.exists("Custom Role", {"report": report}):
			continue
		roles = set(frappe.get_all("Has Role", filters={"parenttype": "Report", "parent": report}, pluck="role")) - OWN - ANSWERS
		frappe.get_doc({
			"doctype": "Custom Role", "report": report, "ref_doctype": frappe.db.get_value("Report", report, "ref_doctype"),
			"roles": [{"role": r} for r in sorted(roles or {"HR Manager"})],
		}).insert(ignore_permissions=True)


def check_request(doc, method=None):
	"""Leave Application, validate. Nobody says yes to themselves, or chooses who does."""
	user = frappe.session.user
	if doc.flags.leave_checked:
		return
	kept = frappe.db.get_value("Leave Application", doc.name, ["employee", "leave_approver"], as_dict=True) if doc.name else None
	if user not in [frappe.db.get_value("Employee", e, "user_id") for e in {doc.employee, kept and kept.employee} if e]:
		if own_only("Leave Application", user) and (not kept or (kept.employee, kept.leave_approver) != (doc.employee, doc.leave_approver)):
			frappe.throw(_("Only HR may do this for somebody else."), frappe.PermissionError)
		return
	if doc.status != "Open" or doc.docstatus:
		frappe.throw(_("Somebody else answers your leave request."), frappe.PermissionError)
	from primeos.prime_os.leave import approver_of

	doc.leave_approver = approver_of(doc.employee)


# ---- the framework's own endpoints that show staff to whoever is signed in (hooks: override_whitelisted_methods)

def _sees_staff():
	if own_only("Employee") or not frappe.has_permission("Employee", "read"):
		frappe.throw(_("Only HR may see the staff."), frappe.PermissionError)


@frappe.whitelist()
def chart(parent=None, company=None, exclude_node=None):
	from hrms.hr.page.organizational_chart.organizational_chart import get_children

	_sees_staff()
	return get_children(parent, company, exclude_node)


@frappe.whitelist()
def whole_chart(method, company):
	from hrms.utils.hierarchy_chart import get_all_nodes

	_sees_staff()
	return get_all_nodes(method, company)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def pick(doctype, txt, searchfield, start, page_len, filters, reference_doctype=None, ignore_user_permissions=False):
	"""Called by itself, never by our forms: then the person's own limits always hold."""
	from erpnext.controllers.queries import employee_query

	return employee_query(doctype, txt, searchfield, start, page_len, filters)


@frappe.whitelist()
def search(text, start=0, limit=20, doctype=""):
	"""Frappe's search over everything asks only for the kind of record; here each one is asked for."""
	from frappe.utils.global_search import search as found

	return [r for r in found(text, start, limit, doctype) if not own_only(r.doctype) or frappe.has_permission(r.doctype, "read", r.name)]
