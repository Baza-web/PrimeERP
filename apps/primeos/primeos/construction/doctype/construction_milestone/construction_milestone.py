# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from primeos.prime_os.access import set_derived_company

TERMINAL_STATUSES = {"Completed"}


class ConstructionMilestone(Document):
	def validate(self):
		set_derived_company(self, "project", "Project")
		self.validate_completion_fields()
		self.validate_status_is_not_reversed()

	def validate_completion_fields(self):
		if self.status != "Completed":
			return
		if not self.actual_completion_date:
			frappe.throw(_("Status is Completed — Actual Completion Date must be set."))

	def validate_status_is_not_reversed(self):
		if self.is_new():
			return
		old_status = frappe.db.get_value("Construction Milestone", self.name, "status")
		if old_status in TERMINAL_STATUSES and self.status != old_status:
			frappe.throw(
				_(
					"This milestone's status is already {0}, a terminal state — it cannot be changed "
					"back. Record a correction as a note instead, per PRIME OS's never-delete/reverse rule."
				).format(old_status)
			)
