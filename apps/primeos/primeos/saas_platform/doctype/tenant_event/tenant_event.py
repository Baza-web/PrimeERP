"""One line of the Platform console's history: who did what to which business, and when.

Written by the console's own calls (saas_platform/api.py) each time a platform admin asks for a
business, adds an owner, asks for a set-password link, suspends, brings back, tries again or
withdraws. It never holds a link or a password. No role is given this document: it is read
through `api.history`, and once written it is not changed or removed."""

import frappe
from frappe.model.document import Document

from primeos.tenant_setup import is_platform_site


class TenantEvent(Document):
	def validate(self):
		if not is_platform_site():
			frappe.throw("This site is one business's own. It keeps no platform history.", frappe.PermissionError)
		if not self.is_new():
			frappe.throw("The platform's history is not changed once written.", frappe.PermissionError)

	def on_trash(self):
		frappe.throw("The platform's history is not removed.", frappe.PermissionError)
