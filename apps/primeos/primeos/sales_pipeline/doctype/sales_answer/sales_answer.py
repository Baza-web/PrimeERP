# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, cstr, nowdate

from primeos.prime_os.access import set_derived_company


class SalesAnswer(Document):
	"""What a project's sales team says to one objection, in place of the wording it starts with (DECISIONS D46)."""

	def validate(self):
		set_derived_company(self, "project", "Project")
		self.topic = cstr(self.topic).strip()
		if frappe.db.exists("Sales Answer", {"project": self.project, "topic": self.topic, "name": ["!=", self.name or ""]}):
			frappe.throw(_("There is already an answer called {0}.").format(self.topic))
		self.fact = cstr(self.fact).strip()
		if cint(self.confirmed) and not self.fact:
			frappe.throw(_("Write the facts before confirming them."))
		self._who_confirmed()

	def _who_confirmed(self):
		"""Whoever confirmed these very words: changed words are confirmed again, by whoever changed them."""
		before = self.get_doc_before_save()
		if not cint(self.confirmed):
			self.confirmed_by = self.confirmed_on = None
		elif before and cint(before.confirmed) and cstr(before.fact) == self.fact:
			self.confirmed_by, self.confirmed_on = before.confirmed_by, before.confirmed_on
		else:
			self.confirmed_by, self.confirmed_on = frappe.session.user, nowdate()
