# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from primeos.prime_os.access import set_derived_company
from primeos.prime_os.payment_plan_utils import move_milestone_due_dates

TERMINAL_STATUSES = {"Completed"}


class ConstructionMilestone(Document):
	def validate(self):
		set_derived_company(self, "project", "Project")
		self.validate_weight()
		self.validate_percent()
		self.keep_sample_flag_for_the_sample_loader()
		self.clear_sample_flag_once_edited()
		self.validate_completion_fields()
		self.validate_status_is_not_reversed()

	def on_update(self):
		# instalments that fall due with this stage follow its date
		if self.has_value_changed("target_date") or self.has_value_changed("actual_completion_date"):
			move_milestone_due_dates(self.name)

	def validate_weight(self):
		if self.weight and not 0 < self.weight <= 100:
			frappe.throw(_("A stage's share of the project must be more than 0 and at most 100%."))

	def validate_percent(self):
		if not 0 <= (self.percent_complete or 0) <= 100:
			frappe.throw(_("Percent complete must be from 0 to 100."))

	def keep_sample_flag_for_the_sample_loader(self):
		"""Sample stages raise no alerts, stay out of the group report and go when the sample is
		removed, so only the sample loader (which saves without permission checks) may mark one:
		a user cannot hide a real stage by flagging it."""
		if not self.is_sample_data or self.flags.ignore_permissions:
			return
		before = None if self.is_new() else self.get_doc_before_save()
		if not before or not before.is_sample_data:
			self.is_sample_data = 0

	def clear_sample_flag_once_edited(self):
		"""A sample stage that staff update holds real figures from then on: it stops being sample
		data (and so is no longer labelled or removed with the sample)."""
		if self.is_new() or not self.is_sample_data:
			return
		before = self.get_doc_before_save()
		fields = ("milestone_name", "status", "percent_complete", "weight", "target_date", "actual_completion_date")
		if before and any(self.get(f) != before.get(f) for f in fields):
			self.is_sample_data = 0

	def validate_completion_fields(self):
		if self.status != "Completed":
			return
		self.percent_complete = 100  # a finished stage is all done, whatever was typed last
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
