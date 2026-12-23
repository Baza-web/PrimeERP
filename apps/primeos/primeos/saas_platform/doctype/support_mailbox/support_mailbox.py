"""The mailbox clients write to. The password is kept encrypted by Frappe (`__Auth`) and is never
handed to the browser: the console is told only whether there is one."""

import frappe
from frappe.model.document import Document

from primeos.tenant_setup import is_platform_site


class SupportMailbox(Document):
	def validate(self):
		if not is_platform_site():
			frappe.throw("This site is one business's own. It has no support mailbox.", frappe.PermissionError)
