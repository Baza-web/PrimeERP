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

	if doc.budget_status == "Approved" and old_status != "Approved":
		if not doc.get("budget_lines"):
			frappe.throw(_("Add at least one budget line before approving."))

		user_roles = set(frappe.get_roles(frappe.session.user))
		if not APPROVER_ROLES & user_roles:
			frappe.throw(_("Only Finance Manager or Group Chief Financial Officer can approve a project budget."))

		doc.budget_approved_by = frappe.session.user
		doc.budget_approved_on = now_datetime()

	if doc.budget_status != "Approved":
		doc.budget_approved_by = None
		doc.budget_approved_on = None
