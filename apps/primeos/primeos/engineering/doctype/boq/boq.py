# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""BOQ (Bill of Quantities) — ARCHITECTURE.md §4 Engineering module. Approval gate mirrors
project_budget.py's Project budget workflow: once Approved, items are locked until reverted to
Draft, and only a cost-approval role can move it to Approved."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, now_datetime

from primeos.prime_os.access import set_derived_company, stored

APPROVER_ROLES = {"Finance Manager", "Group Chief Financial Officer", "System Manager"}


class BOQ(Document):
	def validate(self):
		self.set_company_from_project()
		self.calculate_totals()
		self.validate_approval()

	def set_company_from_project(self):
		# always the project's company, never the caller's: a bill cannot be put into a company
		# the user has no access to by naming another company's project
		set_derived_company(self, "project", "Project")

	def calculate_totals(self):
		for row in self.items:
			row.amount = flt(row.quantity) * flt(row.rate)
		self.total_amount = sum(flt(row.amount) for row in self.items)

	def validate_approval(self):
		old_status = None if self.is_new() else frappe.db.get_value("BOQ", self.name, "status")

		if old_status == "Approved" and self.status == "Approved":
			before = self.get_doc_before_save()
			if before:
				old_items = [
					(row.category, row.description, row.uom, flt(row.quantity), flt(row.rate)) for row in before.items
				]
				new_items = [
					(row.category, row.description, row.uom, flt(row.quantity), flt(row.rate)) for row in self.items
				]
				if old_items != new_items or before.project != self.project:
					frappe.throw(
						_(
							"This BOQ is already Approved — set Status back to Draft before editing its items."
						)
					)
				# who approved it and when is a record, not a field to edit
				self.approved_by = before.approved_by
				self.approved_on = before.approved_on

		if self.status == "Approved" and old_status != "Approved":
			if not self.items:
				frappe.throw(_("Add at least one item before approving."))

			user_roles = set(frappe.get_roles(frappe.session.user))
			if not APPROVER_ROLES & user_roles:
				frappe.throw(_("Only Finance Manager or Group Chief Financial Officer can approve a BOQ."))

			self.approved_by = frappe.session.user
			self.approved_on = now_datetime()

		if self.status != "Approved":
			self.approved_by = None
			self.approved_on = None

	@frappe.whitelist(methods=["POST"])
	def approve(self, expected_total=None):
		"""Finance approves a bill it can read but not edit.

		Decided on the stored bill, never on the copy the caller sent (see access.stored), and
		refused if the total is no longer the one the approver was shown. validate_approval checks
		the role and that the bill has items."""
		doc = stored(self, "read", lock=True)
		if not APPROVER_ROLES & set(frappe.get_roles(frappe.session.user)):
			frappe.throw(
				_("Only Finance Manager or Group Chief Financial Officer can approve a BOQ."), frappe.PermissionError
			)
		if doc.status == "Approved":
			frappe.throw(_("This BOQ is already Approved."))
		if expected_total not in (None, "") and flt(expected_total) != flt(doc.total_amount):
			frappe.throw(_("This BOQ was changed after you opened it. Reload and review it again."))
		doc.status = "Approved"
		doc.flags.ignore_permissions = True
		doc.save()

	@frappe.whitelist(methods=["POST"])
	def reopen(self):
		"""Withdraw an approval so the items can be changed: by finance, or by whoever may edit
		the bill."""
		doc = stored(self, "read", lock=True)
		if doc.status != "Approved":
			frappe.throw(_("This BOQ is {0}, not Approved.").format(doc.status))
		if not APPROVER_ROLES & set(frappe.get_roles(frappe.session.user)):
			doc.check_permission("write")
		doc.status = "Draft"
		doc.flags.ignore_permissions = True
		doc.save()
