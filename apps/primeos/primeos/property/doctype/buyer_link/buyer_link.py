# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, getdate, nowdate, validate_email_address

from primeos.prime_os.access import set_derived_company
from primeos.property.buyer_link import GONE, MAX_HOMES, plan_of, whatsapp_number

MAX_DAYS = 90
# written only by the buyer's page (property/buyer_link.py), never by whoever edits the record
COUNTED = ("opens", "first_opened", "last_opened", "favourites", "favourites_on", "family_on")


def _sold(home):
	"""Really sold: a home only shown as sold for a demo can still be sent to a buyer."""
	return bool(home) and home.status in GONE and not home.status_is_demo


class BuyerLink(Document):
	"""One home, shown to one buyer on a private page (property/buyer_link.py)."""

	def validate(self):
		set_derived_company(self, "property_unit", "Property Unit")
		self.project = frappe.db.get_value("Property Unit", self.property_unit, "project")
		self.buyer_name = (self.buyer_name or "").strip()
		if not self.buyer_name:
			frappe.throw(_("Give the buyer's name."))
		before = self.get_doc_before_save()
		if not before and _sold(frappe.db.get_value("Property Unit", self.property_unit, ["status", "status_is_demo"], as_dict=True)):
			frappe.throw(_("This home is sold. Choose another home."))
		self._homes(before)
		# only what is new or changed is checked: a link must always be able to be switched off
		def changed(*fields):
			return not before or any((before.get(f) or "") != (self.get(f) or "") for f in fields)

		self.email = (self.email or "").strip()
		if self.email and changed("email"):
			validate_email_address(self.email, throw=True)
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
			self.set(field, before.get(field) if before else (0 if field in ("opens", "family_on") else None))
		if not before or getdate(before.expires_on) != getdate(self.expires_on):
			if not getdate(nowdate()) <= getdate(self.expires_on) <= getdate(add_days(nowdate(), MAX_DAYS)):
				frappe.throw(_("A link works for up to {0} days.").format(MAX_DAYS))

	def _homes(self, before):
		"""The other homes on the page are of the same project, each there once."""
		kept = {row.property_unit for row in before.more_homes} if before else set()
		seen = {self.property_unit}
		rows = []
		for row in self.more_homes:
			if row.property_unit in seen:
				continue
			seen.add(row.property_unit)
			rows.append(row)
			if row.property_unit in kept:
				continue
			home = frappe.db.get_value("Property Unit", row.property_unit, ["project", "company", "status", "status_is_demo"], as_dict=True)
			if not home or home.project != self.project or home.company != self.company:
				frappe.throw(_("All homes on one page must be of the same project."))
			if _sold(home):
				frappe.throw(_("{0} is sold. Choose another home.").format(row.property_unit))
		if len(seen) > MAX_HOMES:
			frappe.throw(_("One page can show up to {0} homes.").format(MAX_HOMES))
		self.set("more_homes", rows)
