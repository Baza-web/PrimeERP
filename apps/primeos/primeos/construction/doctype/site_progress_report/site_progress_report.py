# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from primeos.prime_os.access import set_derived_company


class SiteProgressReport(Document):
	def validate(self):
		set_derived_company(self, "project", "Project")
		self.set_submitted_by()
		if not 0 <= (self.overall_percent_complete or 0) <= 100:
			frappe.throw(_("Overall percent complete must be from 0 to 100."))

	def set_submitted_by(self):
		"""A report is submitted by whoever filed it: not a name the caller sends, and not changed
		by a later edit. (Loaders that save without permission checks may name the person.)"""
		if self.is_new():
			if not (self.flags.ignore_permissions and self.submitted_by):
				self.submitted_by = frappe.session.user
			return
		before = self.get_doc_before_save()
		if before and not self.flags.ignore_permissions:
			self.submitted_by = before.submitted_by
