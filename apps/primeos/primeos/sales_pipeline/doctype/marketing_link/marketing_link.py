# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from primeos.prime_os.access import set_derived_company

# without letters and figures that look alike on paper
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"
# written only when somebody opens the public page (property/public_page.py)
COUNTED = ("opens", "last_opened")


class MarketingLink(Document):
	"""One advert, post, leaflet or agent that leads to a project's public page, with its own address, so
	that whoever comes through it is counted to it (DECISIONS D66)."""

	def validate(self):
		before = self.get_doc_before_save()
		if before:
			# the buyers counted to it came for that project, from that kind of place
			self.project, self.code = before.project, before.code
			if "Page" in (before.kind, self.kind):
				self.kind = before.kind
		set_derived_company(self, "project", "Project")
		self.title = " ".join((self.title or "").split())
		if not self.title:
			frappe.throw(_("Give it a name, like \"Facebook, sunset film\"."))
		if flt(self.spent) < 0:
			frappe.throw(_("What was spent cannot be less than nothing."))
		for field in COUNTED:
			self.set(field, before.get(field) if before else None)
		if not self.code:
			self.code = self._new_code()

	def _new_code(self):
		import secrets

		while True:
			code = "".join(secrets.choice(LETTERS) for _n in range(7))
			if not frappe.db.exists("Marketing Link", {"code": code}):
				return code
