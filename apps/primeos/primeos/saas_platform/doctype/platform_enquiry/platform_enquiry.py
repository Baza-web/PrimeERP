"""Someone who asked about the product on its public website (website/, saas_platform/enquiries.py).

Kept on the platform's own site only. No role is given this document: it is read and changed by the
console's calls, after they have checked for a platform admin."""

import frappe
from frappe.model.document import Document

from primeos.tenant_setup import is_platform_site


class PlatformEnquiry(Document):
	def validate(self):
		if not is_platform_site():
			frappe.throw("This site is one business's own. It keeps no enquiries.", frappe.PermissionError)
