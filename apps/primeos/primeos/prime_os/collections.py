# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Receiving a customer's payment against an instalment of their payment plan.

The money is a real ERPNext Payment Entry (customer → the company's cash or bank account), made
and submitted here and tied to the instalment, so the books and the plan cannot disagree.

Two fields on Payment Entry carry the tie (the plan and the instalment row). Only this module
sets them: a Payment Entry saved with them by any other route is refused, so an instalment cannot
be marked paid by a receipt that was not received for it. What an instalment has been paid is
always the sum of its submitted receipts, worked out again whenever one is submitted or cancelled.

Who may receive: the finance roles below. They read Payment Entries but do not get ERPNext's
general right to make them (which would also cover supplier payments and transfers); this one
action is done for them, for a plan they can read, in a company they are allowed."""

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from primeos.prime_os.payment_plan_utils import money

RECEIVER_ROLES = frozenset({
	"Finance Officer", "Finance Manager", "Group Chief Financial Officer", "Accounts User", "Accounts Manager",
})
TAGS = ("prime_sale_payment_plan", "prime_installment_row")


def can_receive(user=None):
	return bool(RECEIVER_ROLES & set(frappe.get_roles(user)))


@frappe.whitelist()
def receive_context():
	"""What the Collections screen needs to offer "Receive payment": may this user, and how."""
	if not can_receive():
		return {"can_receive": False, "modes": []}
	modes = frappe.get_all("Mode of Payment", filters={"enabled": 1}, fields=["name", "type"], order_by="name")
	return {"can_receive": True, "modes": modes}


def paid_into(mode_of_payment, company):
	"""The account a way of paying goes into for a company: the one set on the Mode of Payment,
	else the company's default cash account (cash) or default bank account (anything else)."""
	mode = frappe.db.get_value("Mode of Payment", mode_of_payment, ["type", "enabled"], as_dict=True)
	if not mode or not mode.enabled:
		frappe.throw(_("{0} is not a way of paying that is in use.").format(mode_of_payment))
	account = frappe.db.get_value(
		"Mode of Payment Account", {"parent": mode_of_payment, "company": company}, "default_account"
	)
	if not account:
		field = "default_cash_account" if mode.type == "Cash" else "default_bank_account"
		account = frappe.db.get_value("Company", company, field)
	if not account:
		frappe.throw(_(
			"{0} has no account for payments by {1} yet. Ask the accounts team to set the account on the "
			"Mode of Payment, or the company's default {2} account."
		).format(company, mode_of_payment, _("cash") if mode.type == "Cash" else _("bank")))
	return account


@frappe.whitelist(methods=["POST"])
def receive_payment(
	plan, installment_row, amount, mode_of_payment, posting_date=None, reference_no=None, reference_date=None
):
	"""Record money received for one instalment: a submitted Payment Entry, tied to the instalment."""
	if not can_receive():
		frappe.throw(_("You are not allowed to record receipts."), frappe.PermissionError)
	if not all(isinstance(v, str) for v in (plan, installment_row, mode_of_payment)):
		frappe.throw(_("Name the plan, the instalment and how it was paid."))
	amount = flt(amount, 2)
	if amount <= 0:
		frappe.throw(_("Enter the amount received."))
	posting_date = getdate(posting_date or nowdate())
	if posting_date > getdate(nowdate()):
		frappe.throw(_("A receipt cannot be dated in the future."))
	reference_no = (reference_no or "").strip() or None

	# locked, so two receipts for one instalment are taken one after the other
	doc = frappe.get_doc("Sale Payment Plan", plan, for_update=True)
	doc.check_permission("read")
	if frappe.db.exists("Sales Agreement", {"sale_payment_plan": doc.name, "docstatus": 2}):
		frappe.throw(_("The sale this plan belongs to was cancelled, so nothing more is due on it."))
	row = doc.installment(installment_row)
	doc.refresh_paid(row)
	left = flt(row.amount) - flt(row.paid_amount)
	if amount > left + 0.005:
		frappe.throw(_(
			"That is more than this instalment has left to pay ({0}). Record the rest against the next instalment."
		).format(money(left, doc.company)))

	from erpnext.accounts.party import get_party_account

	paid_to = paid_into(mode_of_payment, doc.company)
	paid_from = get_party_account("Customer", doc.customer, doc.company)
	currency = frappe.get_cached_value("Company", doc.company, "default_currency")
	for account in (paid_from, paid_to):
		if frappe.get_cached_value("Account", account, "account_currency") not in (currency, None, ""):
			frappe.throw(_(
				"{0} is kept in another currency. A receipt in a foreign currency is posted by the accounts team."
			).format(account))
	if frappe.get_cached_value("Account", paid_to, "account_type") == "Bank" and not reference_no:
		frappe.throw(_("Give the transfer, cheque or deposit slip number: {0} is a bank account.").format(paid_to))

	pe = frappe.new_doc("Payment Entry")
	pe.update({
		"payment_type": "Receive",
		"company": doc.company,
		"posting_date": posting_date,
		"mode_of_payment": mode_of_payment,
		"party_type": "Customer",
		"party": doc.customer,
		"paid_from": paid_from,
		"paid_to": paid_to,
		"paid_amount": amount,
		"received_amount": amount,
		"reference_no": reference_no,
		"reference_date": (reference_date or posting_date) if reference_no else None,
		"custom_remarks": 1,
		"remarks": _("Instalment {0} ({1}) of {2}, home {3}").format(
			row.installment_no, row.period_label or "", doc.name, doc.property_unit or ""
		),
		"prime_sale_payment_plan": doc.name,
		"prime_installment_row": row.name,
	})
	pe.flags.prime_receipt = True
	pe.setup_party_account_field()
	pe.set_missing_values()
	# the user's right to do this was checked above; the company is still checked on insert
	pe.insert(ignore_permissions=True)
	pe.submit()  # receipt_submitted (below) adds it to the instalment

	row = frappe.db.get_value(
		"Payment Plan Installment Row", row.name, ["amount", "paid_amount"], as_dict=True
	)
	return {
		"payment_entry": pe.name,
		"paid_amount": flt(row.paid_amount),
		"outstanding": flt(row.amount) - flt(row.paid_amount),
	}


def _tags(doc):
	return tuple(doc.get(f) or None for f in TAGS)


def guard_tags(doc, method=None):
	"""Payment Entry validate: the tie to an instalment is set by this module only.

	An amended receipt keeps the tie of the receipt it replaces (it is counted, and capped, when
	it is submitted). After submit Frappe itself refuses a change to these fields."""
	if doc.flags.prime_receipt:
		return
	if doc.is_new():
		was = (None, None)
		if doc.amended_from:
			was = tuple(v or None for v in frappe.db.get_value("Payment Entry", doc.amended_from, TAGS) or was)
	else:
		was = tuple(v or None for v in frappe.db.get_value("Payment Entry", doc.name, TAGS) or (None, None))
	if _tags(doc) != was:
		frappe.throw(_("A receipt is tied to an instalment from Collections (Receive payment), not by editing it."))


def _locked_plan(doc):
	plan, row_name = _tags(doc)
	if not plan or not row_name or not frappe.db.exists("Sale Payment Plan", plan):
		return None, None
	plan_doc = frappe.get_doc("Sale Payment Plan", plan, for_update=True)
	row = next((r for r in plan_doc.installments if r.name == row_name), None)
	return plan_doc, row


def receipt_submitted(doc, method=None):
	"""Payment Entry on_submit: a receipt tied to an instalment is checked and counted."""
	plan_doc, row = _locked_plan(doc)
	if not plan_doc:
		return
	if not row:
		frappe.throw(_("The instalment this receipt was for is no longer on plan {0}.").format(plan_doc.name))
	plan_doc.check_receipt(doc)
	plan_doc.settle(row)


def receipt_cancelled(doc, method=None):
	"""Payment Entry on_cancel: a cancelled receipt no longer counts towards its instalment."""
	plan_doc, row = _locked_plan(doc)
	if plan_doc and row:
		plan_doc.settle(row, cap=False)
