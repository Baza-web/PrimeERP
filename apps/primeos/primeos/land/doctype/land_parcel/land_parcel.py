# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from primeos.prime_os.access import stored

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

	@frappe.whitelist(methods=["POST"])
	def create_project(self):
		"""Ties the land-acquisition workflow to project registration (ARCHITECTURE.md §4 /
		IMPLEMENTATION_ROADMAP.md Phase 2): a parcel must actually be Acquired before it can become
		a Project, and each parcel can only spawn one Project."""
		# Works from the stored, write-checked parcel (access.stored), locked so a double request
		# cannot register two projects: the caller's copy could claim any status or company.
		doc = stored(self, lock=True)
		if doc.status != "Acquired":
			frappe.throw(_("Only an Acquired parcel can be registered as a project."))
		if doc.linked_project:
			frappe.throw(_("Project {0} is already linked to this parcel.").format(doc.linked_project))

		project = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": doc.parcel_name,
				"company": doc.company,
				"land_parcel": doc.name,
			}
		)
		project.insert()

		doc.db_set("linked_project", project.name)
		self.linked_project = project.name
		return project.name


def check_project_parcel(doc, method=None):
	"""Project validate hook: a project may only be put on land that is Acquired, in its own
	company, and not already another project's. Checked when the parcel is first named or changed,
	so projects registered before this rule are left as they are."""
	parcel = doc.get("land_parcel")
	if not parcel or (not doc.is_new() and frappe.db.get_value("Project", doc.name, "land_parcel") == parcel):
		return
	# locked until this save is committed: two projects asking for one free parcel take turns,
	# and the second finds it taken
	row = frappe.db.get_value(
		"Land Parcel", parcel, ["status", "company", "linked_project"], as_dict=True, for_update=True
	)
	if not row:
		frappe.throw(_("Land Parcel {0} does not exist.").format(parcel))
	if row.company != doc.company:
		# says no more than that: the caller may not be allowed to know whose it is
		frappe.throw(_("Land Parcel {0} does not belong to this project's company.").format(parcel))
	if row.status != "Acquired":
		frappe.throw(_("Only an Acquired parcel can carry a project; {0} is {1}.").format(parcel, row.status))
	if row.linked_project and row.linked_project != doc.name:
		frappe.throw(_("Land Parcel {0} is already the land of project {1}.").format(parcel, row.linked_project))


def link_project_parcel(doc, method=None):
	"""Project on_update hook: the parcel remembers its project, so it cannot be registered twice,
	and a parcel the project has left is free again."""
	parcel = doc.get("land_parcel")
	before = doc.get_doc_before_save()
	left = before.get("land_parcel") if before else None
	if left and left != parcel and frappe.db.get_value("Land Parcel", left, "linked_project") == doc.name:
		frappe.db.set_value("Land Parcel", left, "linked_project", None, update_modified=False)
	if not parcel:
		return
	holder = frappe.db.get_value("Land Parcel", parcel, "linked_project", for_update=True)
	if not holder:
		frappe.db.set_value("Land Parcel", parcel, "linked_project", doc.name, update_modified=False)
	elif holder != doc.name and (doc.is_new() or left != parcel):
		# only when this save is the one that named the parcel: an older project keeps saving
		frappe.throw(_("Land Parcel {0} is already the land of project {1}.").format(parcel, holder))
