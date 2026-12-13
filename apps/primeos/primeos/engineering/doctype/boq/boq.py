# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""BOQ (Bill of Quantities) — ARCHITECTURE.md §4 Engineering module. Approval gate mirrors
project_budget.py's Project budget workflow: once Approved, items are locked until reverted to
Draft, and only a cost-approval role can move it to Approved."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, now_datetime

APPROVER_ROLES = {"Finance Manager", "Group Chief Financial Officer", "System Manager"}


class BOQ(Document):
	def validate(self):
		self.set_company_from_project()
		self.calculate_totals()
		self.validate_approval()

	def set_company_from_project(self):
		if self.project and not self.company:
			self.company = frappe.db.get_value("Project", self.project, "company")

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
					(row.category, row.description, flt(row.quantity), flt(row.rate)) for row in before.items
				]
				new_items = [
					(row.category, row.description, flt(row.quantity), flt(row.rate)) for row in self.items
				]
				if old_items != new_items:
					frappe.throw(
						_(
							"This BOQ is already Approved — set Status back to Draft before editing its items."
						)
					)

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
