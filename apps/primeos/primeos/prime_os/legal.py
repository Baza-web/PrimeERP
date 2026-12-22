# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Legal: recording that a contract has been signed.

Contracts are ERPNext's own `Contract` records. ERPNext only keeps a contract's status up to date
(Active while its dates run, Inactive after) once it is signed *and* submitted, so the Legal screen
does both in one step, under the person's own permissions: nothing is written if either fails.

Being allowed to submit a contract also lets a person change the fields ERPNext leaves open on a
submitted one, the signature among them. `check_signature` keeps a recorded signature as it is for
everyone who may not cancel the contract."""

import frappe
from frappe import _
from frappe.utils import get_datetime, getdate, now_datetime, nowdate

SIGNATURE_FIELDS = ("is_signed", "signee", "signed_on")


@frappe.whitelist(methods=["POST"])
def sign_contract(name, signee, signed_on=None):
	"""Record who signed for the other party and on which day, and make the contract final.

	`signed_on` is a date (YYYY-MM-DD); today when left out. The day is judged by this site's
	calendar, not by the clock of whoever is typing."""
	if not isinstance(name, str) or not isinstance(signee, str) or not isinstance(signed_on, str | None):
		frappe.throw(_("Send the contract, the name of the person who signed and the day as text."))
	signee = signee.strip()
	if not signee:
		frappe.throw(_("Give the name of the person who signed for the other party."))
	if len(signee) > 140:
		frappe.throw(_("That name is too long."))
	today = getdate(nowdate())
	try:
		day = getdate(signed_on[:10]) if signed_on else today
	except (ValueError, TypeError):
		day = None
	if not day:
		frappe.throw(_("That is not a date."))
	if day > today:
		frappe.throw(_("That day has not come yet: today is {0} here.").format(frappe.format(today, "Date")))

	doc = frappe.get_doc("Contract", name, for_update=True)
	doc.check_permission("submit")
	if doc.docstatus == 2:
		frappe.throw(_("This contract has been cancelled."))
	if doc.docstatus == 1 and doc.is_signed:
		frappe.throw(_("This contract's signature has already been recorded."))
	doc.is_signed = 1
	doc.signee = signee
	doc.signed_on = now_datetime() if day == today else get_datetime(day)
	if doc.docstatus == 0:
		doc.submit()
	else:
		# submitted in ERPNext's own screens before it was signed
		doc.save()
	return {"name": doc.name, "status": doc.status}


def check_signature(doc, method=None):
	"""Contract, on every save: a signature is not dated in the future, and once recorded on a
	submitted contract it is changed only by someone who may cancel that contract."""
	if doc.signed_on and getdate(doc.signed_on) > getdate(nowdate()):
		frappe.throw(_("A contract cannot be signed on a day that has not come yet."))
	before = doc.get_doc_before_save()
	if not before or before.docstatus != 1 or not before.is_signed:
		return
	changed = (
		int(doc.is_signed or 0) != 1
		or (doc.signee or "") != (before.signee or "")
		or _moment(doc.signed_on) != _moment(before.signed_on)
	)
	if changed and not frappe.has_permission("Contract", "cancel", doc=doc):
		frappe.throw(
			_("This contract's signature has been recorded and cannot be changed. A manager can cancel the contract."),
			frappe.PermissionError,
		)


def _moment(value):
	return get_datetime(value).replace(microsecond=0) if value else None
