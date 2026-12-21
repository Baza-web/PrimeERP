# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from primeos.prime_os.access import set_derived_company


class UnitType(Document):
	def validate(self):
		set_derived_company(self, "project", "Project")
		if self.size_sqft is not None and self.size_sqft <= 0:
			frappe.throw(_("Size (sqft) must be greater than 0."))
		if self.unit_count is not None and self.unit_count <= 0:
			frappe.throw(_("Unit Count must be greater than 0."))

	@frappe.whitelist()
	def get_client_view(self):
		"""One-click, read-only client view: this type's own client-visible plan documents
		(DATABASE_ARCHITECTURE.md §9) — admin/pricing fields are never included."""
		return {
			"type_name": self.type_name,
			"kind": self.kind,
			"size_sqft": self.size_sqft,
			"bedrooms": self.bedrooms,
			"plan_documents": [
				{"title": row.title, "attachment": row.attachment}
				for row in self.plan_documents
				if row.include_in_client_view
			],
		}
