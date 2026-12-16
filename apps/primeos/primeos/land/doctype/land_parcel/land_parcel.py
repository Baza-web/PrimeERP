# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

TOLERANCE = 0.01  # absorbs rounding, same tolerance used for Payment Plan installments

TERMINAL_STATUSES = {"Acquired", "Rejected"}


class LandParcel(Document):
	def validate(self):
		self.validate_owner_shares()
		self.validate_acquisition_fields()
		self.validate_status_is_not_reversed()

	def validate_owner_shares(self):
		if not self.owners:
			frappe.throw(_("Add at least one landowner."))

		for row in self.owners:
			if flt(row.share_percent) <= 0:
				frappe.throw(_("Row {0}: Ownership Share % must be greater than 0.").format(row.idx))

		total = sum(flt(row.share_percent) for row in self.owners)
		if abs(total - 100) > TOLERANCE:
			frappe.throw(_("Ownership shares must sum to 100% (currently {0}%).").format(flt(total, 2)))

	def validate_acquisition_fields(self):
		if self.status != "Acquired":
			return
		missing = [
			label
			for value, label in (
				(self.acquisition_price, _("Acquisition Price")),
				(self.deed_reference, _("Deed Reference")),
				(self.acquisition_date, _("Acquisition Date")),
			)
			if not value
		]
		if missing:
			frappe.throw(_("Status is Acquired — {0} must be set.").format(", ".join(missing)))

	def validate_status_is_not_reversed(self):
		if self.is_new():
			return
		old_status = frappe.db.get_value("Land Parcel", self.name, "status")
		if old_status in TERMINAL_STATUSES and self.status != old_status:
			frappe.throw(
				_(
					"This parcel's status is already {0}, a terminal state — it cannot be changed back. "
					"Record a correction as a remark instead, per PRIME OS's never-delete/reverse rule."
				).format(old_status)
			)

	@frappe.whitelist()
	def create_project(self):
		"""Ties the land-acquisition workflow to project registration (ARCHITECTURE.md §4 /
		IMPLEMENTATION_ROADMAP.md Phase 2): a parcel must actually be Acquired before it can become
		a Project, and each parcel can only spawn one Project."""
		# run_doc_method only checks read; linking the project below uses db_set.
		self.check_permission("write")
		if self.status != "Acquired":
			frappe.throw(_("Only an Acquired parcel can be registered as a project."))
		if self.linked_project:
			frappe.throw(_("Project {0} is already linked to this parcel.").format(self.linked_project))

		project = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": self.parcel_name,
				"company": self.company,
				"land_parcel": self.name,
			}
		)
		project.insert()

		self.db_set("linked_project", project.name)
		return project.name
