# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from primeos.prime_os.access import set_derived_company


class ProjectProfile(Document):
	"""What is said about a project to its buyers: who builds it, what it offers, what it is made of."""

	def validate(self):
		set_derived_company(self, "project", "Project")
		for field in ("tagline", "developer", "address", "phone", "website"):
			self.set(field, (self.get(field) or "").strip())
