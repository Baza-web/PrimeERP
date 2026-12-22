# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Extends ERPNext's core Project doctype with a budget/approval workflow (IMPLEMENTATION_ROADMAP.md
Phase 2, ARCHITECTURE.md §4: "extends ERPNext Project where sensible"). Wired via hooks.py's
doc_events rather than editing ERPNext's own project.py, so ERPNext's app code stays untouched.
"""

import frappe
from frappe import _
from frappe.utils import flt, now_datetime

APPROVER_ROLES = {"Finance Manager", "Group Chief Financial Officer", "System Manager"}


def validate_project_budget(doc, method=None):
	doc.total_budget = sum(flt(row.budgeted_amount) for row in doc.get("budget_lines") or [])

	old_status = None if doc.is_new() else frappe.db.get_value("Project", doc.name, "budget_status")

	if old_status == "Approved" and doc.budget_status == "Approved":
		before = doc.get_doc_before_save()
		if before:
			old_lines = [
				(row.category, row.description, flt(row.budgeted_amount)) for row in before.get("budget_lines") or []
			]
			new_lines = [
				(row.category, row.description, flt(row.budgeted_amount)) for row in doc.get("budget_lines") or []
			]
			if old_lines != new_lines:
				frappe.throw(
					_(
						"This project's budget is already Approved — set Budget Status to Rejected first, "
						"then back to Draft, before editing the budget lines."
					)
				)
			# who approved it and when is a record, not a field to edit
			doc.budget_approved_by = before.budget_approved_by
			doc.budget_approved_on = before.budget_approved_on

	# Approving, rejecting what was submitted and withdrawing an approval are finance's decisions,
	# however the project is saved (the buttons, the desk form or a direct call).
	finance_step = (doc.budget_status == "Approved" and old_status != "Approved") or (
		old_status in ("Approved", "Submitted for Approval")
		and doc.budget_status != old_status
		and (old_status == "Approved" or doc.budget_status == "Rejected")
	)
	if finance_step and not APPROVER_ROLES & set(frappe.get_roles(frappe.session.user)):
		frappe.throw(
			_("Only Finance Manager or Group Chief Financial Officer can approve, reject or reopen a project budget."),
			frappe.PermissionError,
		)

	if doc.budget_status == "Approved" and old_status != "Approved":
		if not doc.get("budget_lines"):
			frappe.throw(_("Add at least one budget line before approving."))

		doc.budget_approved_by = frappe.session.user
		doc.budget_approved_on = now_datetime()

	if doc.budget_status != "Approved":
		doc.budget_approved_by = None
		doc.budget_approved_on = None


# The steps a budget can take from where it stands.
BUDGET_STEPS = {
	"Draft": ("Submitted for Approval",),
	"Submitted for Approval": ("Approved", "Rejected", "Draft"),
	"Approved": ("Rejected",),
	"Rejected": ("Draft", "Submitted for Approval"),
}


@frappe.whitelist()
def is_cost_approver():
	"""Whether the session user may approve costs. The screens use it to offer the buttons; the
	approval itself is checked again when it is made."""
	return bool(APPROVER_ROLES & set(frappe.get_roles(frappe.session.user)))


@frappe.whitelist(methods=["POST"])
def set_budget_status(project, status, expected_total=None):
	"""Move a project's budget one step: submit it, approve or reject it, reopen it, redraft it.

	Finance approves budgets but does not edit projects, so it holds read on Project only and its
	decision is written here. Approving, rejecting and reopening are finance's; every other step
	belongs to whoever may edit the project. The project is read locked, from the database, so two
	people deciding at once cannot both win. An approval names the total the approver was shown
	(`expected_total`) and is refused if the budget has changed since."""
	if not isinstance(project, str) or not isinstance(status, str):
		frappe.throw(_("Choose a project and a budget status."))
	doc = frappe.get_doc("Project", project, for_update=True)
	doc.check_permission("read")

	current = doc.budget_status or "Draft"
	if status not in BUDGET_STEPS.get(current, ()):
		frappe.throw(_("A budget that is {0} cannot be set to {1}.").format(current, status))

	finance_step = status in ("Approved", "Rejected") and current in ("Submitted for Approval", "Approved")
	if finance_step:
		if not is_cost_approver():
			frappe.throw(
				_("Only Finance Manager or Group Chief Financial Officer can approve or reject a project budget."),
				frappe.PermissionError,
			)
	else:
		doc.check_permission("write")

	if status == "Approved" and expected_total not in (None, ""):
		# to the cent: the screen sends the total it showed, and sums of decimals do not compare exactly
		if abs(flt(expected_total) - sum(flt(row.budgeted_amount) for row in doc.get("budget_lines") or [])) >= 0.005:
			frappe.throw(_("This budget was changed after you opened it. Reload and review it again."))

	if status == "Submitted for Approval" and not doc.get("budget_lines"):
		frappe.throw(_("Add at least one budget line before submitting the budget."))

	doc.budget_status = status
	doc.flags.ignore_permissions = True
	doc.save()
	return doc.budget_status
