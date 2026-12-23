"""What one run of the system check (primeos/system_check) found in one business.

Kept on the platform's site only, and read only through the console (`api.checks`) by a platform
admin: no role is given this document, and the business's own site is told nothing of it. It names
records by their numbers, never people. Written by the server through `jobs.report_checks`."""

import frappe
from frappe.model.document import Document

from primeos.tenant_setup import is_platform_site


class TenantCheckRun(Document):
	def validate(self):
		if not is_platform_site():
			frappe.throw("This site is one business's own. It keeps no check results.", frappe.PermissionError)
		if not self.is_new():
			frappe.throw("The result of a check is not changed once written.", frappe.PermissionError)
