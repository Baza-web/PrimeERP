# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from primeos.prime_os.access import set_derived_company


class SiteVisit(Document):
	def validate(self):
		set_derived_company(self, "project", "Project")
		if self.property_unit:
			unit_project = frappe.db.get_value("Property Unit", self.property_unit, "project")
			if unit_project and unit_project != self.project:
				frappe.throw(_("{0} belongs to project {1}, not {2}.").format(
					self.property_unit, unit_project, self.project
				))
		if self.status == "Completed" and not self.feedback:
			frappe.msgprint(_("Consider adding feedback for this completed visit."), alert=True)
