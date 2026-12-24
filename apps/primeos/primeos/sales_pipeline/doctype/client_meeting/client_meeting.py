# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from primeos.prime_os.access import set_derived_company

STAGES = 8


class ClientMeeting(Document):
	"""One meeting held with the Studio's meeting guide: the client sheet of a lead (DECISIONS D45)."""

	def validate(self):
		set_derived_company(self, "project", "Project")
		self.currency = frappe.get_cached_value("Company", self.company, "default_currency")
		lead = frappe.db.get_value("Lead", self.lead, ["lead_name", "company"], as_dict=True)
		if not lead or lead.company != self.company:
			frappe.throw(_("The lead and the project must be of the same company."))
		self.buyer_name = lead.lead_name or self.lead
		before = self.get_doc_before_save()
		self.salesperson = before.salesperson if before else frappe.session.user
		self.stage = min(STAGES, max(1, cint(self.stage)))
		if flt(self.budget_from) < 0 or flt(self.budget_to) < 0 or (flt(self.budget_to) and flt(self.budget_from) > flt(self.budget_to)):
			frappe.throw(_("The price range is not right."))
		self._homes()

	def _homes(self):
		"""Homes of this project only, each once."""
		rows, seen = [], set()
		for row in self.homes:
			if row.property_unit not in seen:
				seen.add(row.property_unit)
				rows.append(row)
		self.set("homes", rows)
		if self.second_choice == self.first_choice:
			self.second_choice = None
		named = seen | {self.first_choice, self.second_choice} - {None, ""}
		if named and frappe.db.count("Property Unit", {"name": ["in", list(named)], "project": self.project}) != len(named):
			frappe.throw(_("All homes must be of this project."))
