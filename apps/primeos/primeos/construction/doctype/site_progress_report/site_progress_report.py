# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

# import frappe
from frappe.model.document import Document

from primeos.prime_os.access import set_derived_company


class SiteProgressReport(Document):
	def validate(self):
		set_derived_company(self, "project", "Project")
