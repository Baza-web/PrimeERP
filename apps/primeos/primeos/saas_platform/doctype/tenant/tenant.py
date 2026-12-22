"""A business that runs on its own site (its own database, files and sign-ins).

This record is the platform's note of the business: its address, where the setting up has got to,
and who its owners are. Nothing of the business's own data is kept here.

No role is given this document. It is read and changed only by the console's own calls
(saas_platform/api.py, after they have checked for a platform admin) and by the server's
provisioner (saas_platform/jobs.py). On a business's own site it cannot be made at all."""

import re

import frappe
from frappe.model.document import Document

from primeos.tenant_setup import is_platform_site

# one DNS label: starts with a letter, then letters, digits or hyphens, not ending in a hyphen
LABEL = re.compile(r"[a-z][a-z0-9-]{1,30}[a-z0-9]")
ABBR = re.compile(r"[A-Z][A-Z0-9]{1,5}")


def _platform_only():
	if not is_platform_site():
		frappe.throw("This site is one business's own. It keeps no list of businesses.", frappe.PermissionError)


class Tenant(Document):
	def before_insert(self):
		self.request_id = frappe.generate_hash(length=12)

	def validate(self):
		_platform_only()
		self.site = (self.site or "").strip().lower()
		labels = self.site.split(".")
		if len(labels) < 2 or not LABEL.fullmatch(labels[0]) or any(not re.fullmatch(r"[a-z0-9-]+", p) for p in labels):
			frappe.throw("Give the address as a name, a dot, and the platform's domain: acme.example.com.")
		self.business_name = (self.business_name or "").strip()
		self.company_name = (self.company_name or self.business_name).strip()
		self.abbr = (self.abbr or "").strip().upper()
		if not ABBR.fullmatch(self.abbr):
			frappe.throw("The company abbreviation is 2 to 6 capital letters or digits, starting with a letter.")
		seen = set()
		for row in self.owners:
			row.email = (row.email or "").strip().lower()
			if not frappe.utils.validate_email_address(row.email):
				frappe.throw(f"{row.email or 'An owner'} is not an email address.")
			if row.email in seen:
				frappe.throw(f"{row.email} is listed twice.")
			seen.add(row.email)

	def on_trash(self):
		_platform_only()
