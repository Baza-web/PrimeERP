# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class SalesAgent(Document):
	def validate(self):
		for row in self.commission_structure or []:
			if flt(row.rate_percent) <= 0:
				frappe.throw(_("Row {0}: Commission Rate % must be greater than 0.").format(row.idx))
		if self.reports_to == self.name:
			frappe.throw(_("An agent cannot report to themselves."))

	def applicable_commission_rate(self):
		"""BRD.md item 4: the engine for matching a sale against each tier's `condition` text
		(e.g. "first 5 units/month") is still open business config — evaluating free-text
		conditions isn't implemented. Until it is, the agent's first/standard commission row is
		used as the applicable rate, so a commission is never silently overpaid by assuming a
		higher "Top Performer"-style tier applies without that condition actually being checked.
		"""
		rows = self.commission_structure or []
		if not rows:
			return None, 0
		first = rows[0]
		return first.tier, flt(first.rate_percent)
