# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class MeetingFollowup(Document):
	"""One thing to do for a buyer after a meeting (primeos/sales_pipeline/follow_up.py makes and closes them)."""

	def validate(self):
		lead = frappe.db.get_value("Lead", self.lead, ["lead_name", "company"], as_dict=True)
		self.buyer_name, self.company = lead.lead_name or self.lead, lead.company
