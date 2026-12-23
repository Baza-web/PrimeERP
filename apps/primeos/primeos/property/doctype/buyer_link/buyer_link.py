# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, getdate, nowdate

from primeos.prime_os.access import set_derived_company
from primeos.property.buyer_link import GONE, plan_of, whatsapp_number

MAX_DAYS = 90
# written only by the buyer's page (property/buyer_link.py), never by whoever edits the record
COUNTED = ("opens", "first_opened", "last_opened")


class BuyerLink(Document):
	"""One home, shown to one buyer on a private page (property/buyer_link.py)."""

	def validate(self):
		set_derived_company(self, "property_unit", "Property Unit")
		self.project = frappe.db.get_value("Property Unit", self.property_unit, "project")
		self.buyer_name = (self.buyer_name or "").strip()
		if not self.buyer_name:
			frappe.throw(_("Give the buyer's name."))
		before = self.get_doc_before_save()
		if not before and frappe.db.get_value("Property Unit", self.property_unit, "status") in GONE:
			frappe.throw(_("This home is sold. Choose another home."))
		# only what is new or changed is checked: a link must always be able to be switched off
		def changed(*fields):
			return not before or any((before.get(f) or "") != (self.get(f) or "") for f in fields)

		for field in ("mobile", "contact_phone"):
			if not changed(field):
				continue
			number = whatsapp_number(self.get(field), self.company)
			self.set(field, f"+{number}" if number else "")
		if not self.show_price:
			self.payment_plan = ""
		elif self.payment_plan and changed("payment_plan", "show_price", "property_unit") and not plan_of(self.payment_plan, self.project):
			frappe.throw(_("Choose a payment plan of this project."))
		for field in COUNTED:
			self.set(field, before.get(field) if before else (0 if field == "opens" else None))
		if not before or getdate(before.expires_on) != getdate(self.expires_on):
			if not getdate(nowdate()) <= getdate(self.expires_on) <= getdate(add_days(nowdate(), MAX_DAYS)):
				frappe.throw(_("A link works for up to {0} days.").format(MAX_DAYS))
