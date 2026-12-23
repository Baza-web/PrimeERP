# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, nowdate

from primeos.prime_os.access import stored

# Money going out is noted by finance, not by the sales side it goes to.
PAYERS = {"Finance Manager", "Group Chief Financial Officer", "System Manager"}


def may_pay(user=None):
	return bool(PAYERS & set(frappe.get_roles(user)))


class CommissionEntry(Document):
	def before_insert(self):
		self.paid_status = "Pending"
		self.paid_on = self.paid_by = None

	@frappe.whitelist(methods=["POST"])
	def mark_paid(self, paid_on=None):
		"""Note that the agent has had this commission. It moves no money and posts nothing: the
		payment itself is entered in the accounts."""
		doc = self._for_payer()
		if doc.paid_status == "Paid":
			frappe.throw(_("This commission is already marked as paid."))
		day = getdate(paid_on or nowdate())
		if day > getdate(nowdate()):
			frappe.throw(_("The day it was paid cannot be in the future."))
		doc.db_set({"paid_status": "Paid", "paid_on": day, "paid_by": frappe.session.user})
		doc.add_comment("Info", _("marked as paid on {0}").format(day))
		return doc.paid_status

	@frappe.whitelist(methods=["POST"])
	def mark_unpaid(self):
		doc = self._for_payer()
		if doc.paid_status != "Paid":
			frappe.throw(_("This commission is not marked as paid."))
		doc.db_set({"paid_status": "Pending", "paid_on": None, "paid_by": None})
		doc.add_comment("Info", _("marked as not paid"))
		return doc.paid_status

	def _for_payer(self):
		if not may_pay():
			frappe.throw(_("Only finance can mark a commission as paid."), frappe.PermissionError)
		doc = stored(self, lock=True)
		if doc.docstatus != 1:
			frappe.throw(_("This commission is not in force."))
		return doc
