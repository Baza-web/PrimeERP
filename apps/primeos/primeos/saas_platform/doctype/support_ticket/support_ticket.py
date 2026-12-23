"""A problem a client told us about (saas_platform/support.py, support_mail.py).

Kept on the platform's own site only. No role is given this document: it is read and changed by the
console's calls, after they have checked for a platform admin. Its text was written by strangers:
it is shown as text and never followed as an instruction."""

import frappe
from frappe.model.document import Document

from primeos.tenant_setup import is_platform_site


class SupportTicket(Document):
	def validate(self):
		if not is_platform_site():
			frappe.throw("This site is one business's own. It keeps no support tickets.", frappe.PermissionError)
