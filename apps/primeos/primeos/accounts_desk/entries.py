# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Payments, journal entries and petty cash.

Each one is an ERPNext document, made and posted here under the person's own ERPNext rights: a
Payment Entry or a Journal Entry, checked by ERPNext's own rules (debits equal credits, the period
is open, an account belongs to the company). A payment received in Collections is a Payment Entry
too, so it is in this list without being recorded a second time; it is marked with where it came
from."""

import json

import frappe
from frappe import _
from frappe.utils import cint, flt, fmt_money, getdate, nowdate

from primeos.accounts_desk import budgets, receipts
from primeos.accounts_desk.access import companies, currency_of, dates, guard, one_account, one_company
from primeos.accounts_desk.reports import _party

LISTED = 500
STATUS = {0: "Draft", 1: "Posted", 2: "Cancelled"}
# what can be submitted, cancelled or thrown away from here. An invoice or a stock entry is undone
# where it was made.
OURS = ("Journal Entry", "Payment Entry")
JOURNALS = ("Journal Entry", "Contra Entry", "Opening Entry", "Write Off Entry", "Bank Entry", "Cash Entry")
COUNTED = "Cash counted:"


def rows_in(value, what):
	value = json.loads(value) if isinstance(value, str) else value
	if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
		frappe.throw(_("{0} could not be read.").format(what))
	return [frappe._dict(v) for v in value]


def day_of(value):
	day = getdate(value or nowdate())
	if day > getdate(nowdate()):
		frappe.throw(_("The date cannot be in the future."))
	return day


def _status_filter(filters, status):
	if status in STATUS.values():
		filters["docstatus"] = next(k for k, v in STATUS.items() if v == status)
	elif status == "Current":
		filters["docstatus"] = ["<", 2]


# ---- one entry, opened ----------------------------------------------------------------------


@frappe.whitelist()
def entry(voucher_type: str, voucher_no: str):
	"""The two sides of one document in the ledger, and what may be done with it from here."""
	guard()
	if not frappe.db.exists("DocType", voucher_type) or not frappe.get_meta(voucher_type).has_field("company"):
		frappe.throw(_("That is not something the ledger holds."))
	company = frappe.db.get_value(voucher_type, voucher_no, "company")
	if not company:
		frappe.throw(_("{0} {1} was not found.").format(_(voucher_type), voucher_no), frappe.DoesNotExistError)
	company = one_company(company)
	lines = frappe.get_all(
		"GL Entry", filters={"voucher_type": voucher_type, "voucher_no": voucher_no, "is_cancelled": 0},
		fields=["account", "party_type", "party", "debit", "credit", "against", "remarks", "posting_date", "cost_center"],
		order_by="debit desc, creation",
	)
	readable = bool(frappe.has_permission(voucher_type, "read", voucher_no))
	if not lines and not readable:
		frappe.throw(_("You may not open {0}.").format(voucher_no), frappe.PermissionError)
	out = {
		"voucher_type": voucher_type, "voucher_no": voucher_no, "company": company, "currency": currency_of(company),
		"date": lines[0].posting_date if lines else None, "lines": lines, "facts": [], "source": None,
		"remarks": next((r.remarks for r in lines if r.remarks and r.remarks != "No Remarks"), ""),
		"status": None, "can": {"submit": False, "cancel": False, "delete": False, "edit": False}, "readable": readable,
		"files": [],
	}
	if not readable:
		return out
	doc = frappe.get_doc(voucher_type, voucher_no)
	out["status"] = STATUS[doc.docstatus]
	out["date"] = doc.get("posting_date") or doc.get("transaction_date") or doc.get("purchase_date") or out["date"]
	out["by"], out["made"] = frappe.db.get_value("User", doc.owner, "full_name") or doc.owner, doc.creation
	out["files"] = receipts.files(voucher_type, doc.name, doc.docstatus)
	out["can"]["attach"] = doc.docstatus < 2 and bool(frappe.has_permission(voucher_type, "write", doc))
	if voucher_type in OURS:
		allowed = lambda ptype: bool(frappe.has_permission(voucher_type, ptype, doc))  # noqa: E731
		out["can"] |= {
			"submit": doc.docstatus == 0 and allowed("submit"), "cancel": doc.docstatus == 1 and allowed("cancel"),
			"delete": doc.docstatus == 0 and allowed("delete"),
			"edit": voucher_type == "Journal Entry" and doc.docstatus == 0 and allowed("write") and all_shown(doc),
		}
	if voucher_type == "Journal Entry":
		_journal_facts(doc, out)
	elif voucher_type == "Payment Entry":
		_payment_facts(doc, out)
	elif doc.get("grand_total") is not None:
		out["facts"] = [
			{"label": _("Total"), "money": flt(doc.get("base_grand_total") or doc.grand_total, 2)},
			{"label": _("Still to pay"), "money": flt(doc.get("outstanding_amount"), 2)},
			{"label": _("Due"), "date": doc.get("due_date")},
		]
	return out


def _journal_facts(doc, out):
	out["kind"] = doc.voucher_type
	out["remarks"] = doc.user_remark or out["remarks"]
	if not out["lines"]:  # a draft or a cancelled entry has no lines in the ledger: show what it says
		out["lines"] = [
			{"account": r.account, "party_type": r.party_type, "party": r.party, "debit": flt(r.debit, 2),
				"credit": flt(r.credit, 2), "remarks": r.user_remark}
			for r in doc.accounts
		]
	if doc.cheque_no:
		out["facts"].append({"label": _("Reference"), "text": doc.cheque_no})


def _payment_facts(doc, out):
	out["kind"] = doc.payment_type
	if not out["lines"]:
		out["lines"] = [
			{"account": doc.paid_to, "debit": flt(doc.base_received_amount or doc.received_amount, 2), "credit": 0.0,
				"party_type": doc.party_type if doc.payment_type == "Pay" else None,
				"party": doc.party if doc.payment_type == "Pay" else None},
			{"account": doc.paid_from, "debit": 0.0, "credit": flt(doc.base_paid_amount or doc.paid_amount, 2),
				"party_type": doc.party_type if doc.payment_type == "Receive" else None,
				"party": doc.party if doc.payment_type == "Receive" else None},
		]
	for label, text in ((_("Paid by"), doc.mode_of_payment), (_("Reference"), doc.reference_no)):
		if text:
			out["facts"].append({"label": label, "text": text})
	base = currency_of(doc.company)
	# what a bill is settled with is in the currency the customer's or supplier's account is kept in
	theirs = (doc.paid_from_account_currency if doc.payment_type == "Receive" else doc.paid_to_account_currency) or base
	theirs = theirs if theirs != base else None
	for foreign, amount, rate in dict.fromkeys((
		(doc.paid_from_account_currency, flt(doc.paid_amount, 2), flt(doc.source_exchange_rate)),
		(doc.paid_to_account_currency, flt(doc.received_amount, 2), flt(doc.target_exchange_rate)),
	)):
		if foreign and foreign != base:
			out["facts"].append({"label": _("In {0}").format(foreign), "money": amount, "currency": foreign,
				"text": _("1 {0} = {1} {2}").format(foreign, f"{rate:,.4f}".rstrip("0").rstrip("."), base)})
	for r in doc.references:
		out["facts"].append({
			"label": _("Settles"), "text": r.reference_name, "money": flt(r.allocated_amount, 2), "currency": theirs,
			"voucher_type": r.reference_doctype, "voucher_no": r.reference_name,
		})
	if doc.payment_type != "Internal Transfer" and flt(doc.unallocated_amount, 2) > 0 and doc.docstatus == 1:
		out["facts"].append({"label": _("Not against a bill yet"), "money": flt(doc.unallocated_amount, 2), "currency": theirs})
	if doc.get("prime_sale_payment_plan"):
		out["source"] = {"label": _("Received in Collections"), "plan": doc.prime_sale_payment_plan}


def _ours(voucher_type, voucher_no, ptype):
	guard()
	if voucher_type not in OURS:
		frappe.throw(_("{0} is not changed from Accounts. Open it where it was made.").format(_(voucher_type)))
	doc = frappe.get_doc(voucher_type, voucher_no, for_update=True)
	one_company(doc.company)
	doc.check_permission(ptype)
	return doc


@frappe.whitelist(methods=["POST"])
def submit_entry(voucher_type: str, voucher_no: str):
	"""Post a draft to the ledger."""
	doc = _ours(voucher_type, voucher_no, "submit")
	return {"voucher_type": voucher_type, "voucher_no": doc.name, "warnings": budgets.post(doc)}


@frappe.whitelist(methods=["POST"])
def cancel_entry(voucher_type: str, voucher_no: str):
	"""Take an entry back out of the ledger. ERPNext keeps the document, marked cancelled; a
	payment that was received in Collections comes off its instalment as well (collections.py)."""
	doc = _ours(voucher_type, voucher_no, "cancel")
	budgets.post(doc, "cancel")
	return {"voucher_type": voucher_type, "voucher_no": doc.name}


@frappe.whitelist(methods=["POST"])
def delete_draft(voucher_type: str, voucher_no: str):
	doc = _ours(voucher_type, voucher_no, "delete")
	if doc.docstatus != 0:
		frappe.throw(_("{0} was posted. Cancel it instead: the books keep a record of it.").format(doc.name))
	frappe.delete_doc(voucher_type, doc.name)
	return {"deleted": voucher_no}


# ---- payments -------------------------------------------------------------------------------


@frappe.whitelist()
def payments(
	company: str | None = None, from_date: str | None = None, to_date: str | None = None, kind: str | None = None,
	status: str | None = "Current", party: str | None = None,
):
	"""Money in, money out and money moved between our own accounts, newest first."""
	guard()
	names = [one_company(company)] if company else companies()
	start, end = dates(from_date, to_date)
	filters = {"company": ["in", names], "posting_date": ["between", [start, end]]}
	if kind in ("Receive", "Pay", "Internal Transfer"):
		filters["payment_type"] = kind
	if party:
		filters["party"] = party
	_status_filter(filters, status)
	rows = frappe.get_list(
		"Payment Entry", filters=filters, order_by="posting_date desc, creation desc", limit=LISTED,
		fields=["name", "posting_date", "company", "payment_type", "party_type", "party", "party_name", "mode_of_payment",
			"base_paid_amount", "base_received_amount", "paid_from", "paid_to", "reference_no", "docstatus",
			"paid_amount", "received_amount", "paid_from_account_currency as from_currency", "paid_to_account_currency as to_currency",
			"unallocated_amount", "prime_sale_payment_plan as plan", "clearance_date"],
	)
	for r in rows:
		r.amount = flt(r.base_received_amount if r.payment_type == "Receive" else r.base_paid_amount, 2)
		r.status = STATUS[r.docstatus]
		# the amount in its own money, where that is not the company's: our side of it first
		sides = [(r.pop("paid_amount"), r.pop("from_currency")), (r.pop("received_amount"), r.pop("to_currency"))]
		if r.payment_type == "Receive":
			sides.reverse()
		r.foreign = next(({"amount": flt(a, 2), "currency": c} for a, c in sides if c and c != currency_of(r.company)), None)
	receipts.count(rows, name_key="name", voucher_type="Payment Entry")
	total = lambda k: flt(sum(r.amount for r in rows if r.docstatus == 1 and r.payment_type == k), 2)  # noqa: E731
	currencies = sorted({currency_of(c) for c in names})
	return {
		"rows": rows, "from": start, "to": end, "limited": len(rows) == LISTED,
		"currency": currencies[0] if len(currencies) == 1 else None,
		"received": total("Receive"), "paid": total("Pay"), "moved": total("Internal Transfer"),
	}


@frappe.whitelist()
def payment_choices(company: str):
	"""What the payment form offers: our own cash and bank accounts, and the ways of paying."""
	company = one_company(company)
	return {
		"accounts": frappe.get_all(
			"Account", filters={"company": company, "is_group": 0, "disabled": 0, "account_type": ["in", ["Cash", "Bank"]]},
			fields=["name", "account_name", "account_type", "account_currency"], order_by="account_type desc, lft",
		),
		"modes": frappe.get_all("Mode of Payment", filters={"enabled": 1}, fields=["name", "type"], order_by="name"),
		"currency": currency_of(company),
	}


@frappe.whitelist()
def day_rate(company: str, currency: str, day: str | None = None):
	"""What one unit of a currency was worth in the company's on a day, by the latest rate on record
	(Currency Exchange) that is not after it. None when there is none: then the person gives it."""
	from primeos.property.studio import _rate_into

	return _rate_into(currency, currency_of(one_company(company)), day_of(day))


def is_refund(kind, party_type):
	"""Money going back: to a customer, or from a supplier. It settles no open bill."""
	return (kind, party_type) in (("Pay", "Customer"), ("Receive", "Supplier"))


@frappe.whitelist()
def party_open(company: str, party_type: str, party: str, kind: str | None = None):
	"""What a payment to or from this customer or supplier could settle, oldest first. A customer
	who is paying for a home by instalments is pointed out: that money is received in Collections,
	where it is counted against the instalment."""
	from erpnext.accounts.doctype.payment_entry.payment_entry import get_outstanding_reference_documents
	from erpnext.accounts.party import get_party_account

	company = one_company(company)
	_party(party_type, party)
	theirs = get_party_account(party_type, party, company)
	# every amount below is in the currency this customer's or supplier's account is kept in
	currency = one_account(theirs, company).account_currency or currency_of(company)
	if is_refund(kind, party_type):
		return {"rows": [], "plans": [], "refund": True, "currency": currency}
	found = get_outstanding_reference_documents({
		"company": company, "party_type": party_type, "party": party, "posting_date": nowdate(),
		"payment_type": "Receive" if party_type == "Customer" else "Pay",
		"party_account": theirs, "get_outstanding_invoices": True,
	}) or []
	rows = [
		{"voucher_type": r["voucher_type"], "voucher_no": r["voucher_no"], "date": r.get("posting_date"),
			"due": r.get("due_date"), "total": flt(r.get("invoice_amount"), 2),
			"outstanding": flt(r["outstanding_amount"], 2), "payment_term": r.get("payment_term"), "bill_no": r.get("bill_no")}
		for r in found if flt(r.get("outstanding_amount")) > 0
	]
	plans = []
	if party_type == "Customer":
		plans = frappe.get_all(
			"Sale Payment Plan", filters={"customer": party, "company": company}, pluck="name", limit=5
		)
	return {"rows": sorted(rows, key=lambda r: str(r["due"] or r["date"])), "plans": plans, "currency": currency}


def two_sides(amount, ours, theirs, base, other_amount=None, rate=None):
	"""A payment in more than one currency, as (amount on our account, amount on the other, rate of
	ours, rate of the other), the rates being what one unit is worth in the company's own currency.
	Nothing is looked up here. Two currencies: both amounts are given, as the bank slip has them, and
	the rate follows. One foreign currency on both sides: the rate is given, since the books are not
	kept in it."""
	if ours == base and theirs == base:
		return amount, amount, 1, 1
	if ours == theirs:
		rate = flt(rate, 9)
		if rate <= 0:
			frappe.throw(_("Give the rate: what 1 {0} was worth in {1} that day.").format(ours, base))
		return amount, amount, rate, rate
	if base not in (ours, theirs):
		frappe.throw(_("One side is in {0} and the other in {1}. Record it in two steps, through an account in {2}.").format(ours, theirs, base))
	other = flt(other_amount, 2)
	if other <= 0:
		frappe.throw(_("Give the amount in {0} as well.").format(theirs))
	return (amount, other, 1, amount / other) if ours == base else (amount, other, other / amount, 1)


@frappe.whitelist(methods=["POST"])
def record_payment(
	company: str, kind: str, amount: float | str | int, account: str, party_type: str | None = None,
	party: str | None = None, to_account: str | None = None, posting_date: str | None = None,
	mode_of_payment: str | None = None, reference_no: str | None = None, reference_date: str | None = None,
	settles: str | list | None = None, remarks: str | None = None,
	other_amount: float | str | int | None = None, rate: float | str | int | None = None,
):
	"""Money received, money paid, or money moved between two of our own accounts: one posted
	Payment Entry. `account` is ours: where it was received, or what it was paid from, and `amount`
	is in its currency. What `other_amount` and `rate` are for: see two_sides."""
	company = one_company(company)
	if kind not in ("Receive", "Pay", "Internal Transfer"):
		frappe.throw(_("Say whether this was received, paid or moved."))
	amount = flt(amount, 2)
	if amount <= 0:
		frappe.throw(_("Enter the amount."))
	day = day_of(posting_date)
	ours = one_account(account, company, ("Cash", "Bank"))
	reference_no = (reference_no or "").strip() or None
	pe = frappe.new_doc("Payment Entry")
	pe.update({
		"payment_type": kind, "company": company, "posting_date": day, "mode_of_payment": mode_of_payment or None,
		"reference_no": reference_no,
		"reference_date": getdate(reference_date or day) if reference_no else None,
	})
	both = [ours]
	if kind == "Internal Transfer":
		theirs = one_account(to_account, company, ("Cash", "Bank"))
		if theirs.name == ours.name:
			frappe.throw(_("Choose two different accounts."))
		both.append(theirs)
		pe.paid_from, pe.paid_to = ours.name, theirs.name
	else:
		from erpnext.accounts.party import get_party_account

		_party(party_type, party)
		theirs = one_account(get_party_account(party_type, party, company), company)
		both.append(theirs)
		pe.party_type, pe.party = party_type, party
		pe.paid_from, pe.paid_to = (theirs.name, ours.name) if kind == "Receive" else (ours.name, theirs.name)
	base = currency_of(company)
	mine, other, my_rate, other_rate = two_sides(
		amount, ours.account_currency or base, theirs.account_currency or base, base, other_amount, rate)
	first = (mine, my_rate, other, other_rate) if kind != "Receive" else (other, other_rate, mine, my_rate)
	pe.paid_amount, pe.source_exchange_rate, pe.received_amount, pe.target_exchange_rate = first
	if any(a.account_type == "Bank" for a in both) and not reference_no:
		frappe.throw(_("Give the transfer, cheque or deposit slip number, so that it can be matched to the bank statement."))
	if (remarks or "").strip():
		pe.custom_remarks, pe.remarks = 1, remarks.strip()
	pe.setup_party_account_field()
	pe.set_missing_values()
	left = other
	for r in rows_in(settles or [], _("What this settles")):
		part = flt(r.amount, 2)
		if part <= 0:
			continue
		if is_refund(kind, party_type):
			frappe.throw(_("Money going back to a customer, or coming back from a supplier, does not settle a bill."))
		left = flt(left - part, 2)
		pe.append("references", {
			"reference_doctype": r.voucher_type, "reference_name": r.voucher_no, "allocated_amount": part,
			"payment_term": r.payment_term or None,
		})
	if left < 0:
		frappe.throw(_("The bills chosen add up to more than the payment."))
	pe.set_missing_ref_details()
	pe.insert()
	if any(flt(r.exchange_gain_loss, 2) for r in pe.references) and not frappe.get_cached_value("Company", company, "exchange_gain_loss_account"):
		frappe.throw(_("The rate has moved since the bill, and {0} has no account for that gain or loss. Choose its Exchange Gain / Loss Account in ERPNext, on the company.").format(company))
	pe.submit()
	return {"voucher_type": "Payment Entry", "voucher_no": pe.name}


# ---- journal entries ------------------------------------------------------------------------


@frappe.whitelist()
def journals(
	company: str | None = None, from_date: str | None = None, to_date: str | None = None, status: str | None = "Current",
	kind: str | None = None,
):
	guard()
	names = [one_company(company)] if company else companies()
	start, end = dates(from_date, to_date)
	filters = {"company": ["in", names], "posting_date": ["between", [start, end]]}
	if kind:
		filters["voucher_type"] = kind
	_status_filter(filters, status)
	rows = frappe.get_list(
		"Journal Entry", filters=filters, order_by="posting_date desc, creation desc", limit=LISTED,
		fields=["name", "posting_date", "company", "voucher_type", "total_debit", "user_remark", "remark", "docstatus",
			"cheque_no", "owner", "is_system_generated"],
	)
	sides = {}
	if rows:
		for r in frappe.get_all(
			"Journal Entry Account", filters={"parent": ["in", [r.name for r in rows]]},
			fields=["parent", "account", "debit", "credit"], order_by="parent, idx",
		):
			sides.setdefault(r.parent, []).append(r)
	for r in rows:
		r.status = STATUS[r.docstatus]
		r.amount = flt(r.total_debit, 2)
		r.debits = list(dict.fromkeys(s.account for s in sides.get(r.name, []) if flt(s.debit)))
		r.credits = list(dict.fromkeys(s.account for s in sides.get(r.name, []) if flt(s.credit)))
		r.remarks = r.user_remark or r.pop("remark") or ""
	receipts.count(rows, name_key="name", voucher_type="Journal Entry")
	currencies = sorted({currency_of(c) for c in names})
	return {"rows": rows, "from": start, "to": end, "limited": len(rows) == LISTED,
		"currency": currencies[0] if len(currencies) == 1 else None, "kinds": JOURNALS}


@frappe.whitelist()
def journal_draft(name: str):
	"""A journal entry as the form fills itself with: a draft to go on with, or any entry to copy."""
	guard()
	doc = frappe.get_doc("Journal Entry", name)
	one_company(doc.company)
	doc.check_permission("read")
	return {
		"name": doc.name, "company": doc.company, "posting_date": doc.posting_date, "kind": doc.voucher_type,
		"remark": doc.user_remark, "reference_no": doc.cheque_no, "reference_date": doc.cheque_date,
		"modified": str(doc.modified), "draft": doc.docstatus == 0,
		"lines": [
			{"account": r.account, "party_type": r.party_type, "party": r.party, "debit": flt(r.debit, 2),
				"credit": flt(r.credit, 2), "remark": r.user_remark, "project": r.project}
			for r in doc.accounts
		],
	}


def all_shown(doc):
	"""Does the form here show everything this entry says? One tied to a bill, a payroll or
	a cost centre of its own would lose that if it were saved from here: it is changed in ERPNext."""
	centre = frappe.get_cached_value("Company", doc.company, "cost_center")
	return not cint(doc.multi_currency) and not any(
		r.reference_type or r.reference_name or r.is_advance == "Yes"
		or (r.cost_center and r.cost_center != centre)
		for r in doc.accounts
	)


def make_journal(company, day, kind, lines, remark=None, reference_no=None, reference_date=None, name=None, modified=None):
	"""Fill a Journal Entry, new or a draft. Every account must be this company's own, in its own
	currency; ERPNext checks the rest when it is saved."""
	doc = frappe.get_doc("Journal Entry", name, for_update=True) if name else frappe.new_doc("Journal Entry")
	if name:
		one_company(doc.company)
		doc.check_permission("write")
		if doc.docstatus != 0:
			frappe.throw(_("{0} was already posted. Cancel it, and make a new one.").format(name))
		if not all_shown(doc):
			frappe.throw(_("{0} is tied to a bill or something else that is not shown here. Change it in ERPNext.").format(name))
		if modified and str(doc.modified) != modified:
			frappe.throw(_("Somebody else saved this entry after you opened it. Open it again."))
	reference_no = (reference_no or "").strip() or None
	doc.update({
		"company": company, "posting_date": day, "voucher_type": kind, "user_remark": (remark or "").strip() or None,
		"cheque_no": reference_no, "cheque_date": getdate(reference_date or day) if reference_no else None,
		"is_opening": "Yes" if kind == "Opening Entry" else "No", "accounts": [],
	})
	centre = frappe.get_cached_value("Company", company, "cost_center")
	for r in lines:
		debit, credit = flt(r.debit, 2), flt(r.credit, 2)
		if not r.account and not debit and not credit:
			continue
		account = one_account(r.account, company)
		if account.is_group:
			frappe.throw(_("{0} is a heading. Choose an account under it.").format(account.name))
		if account.account_currency != currency_of(company):
			frappe.throw(_("{0} is kept in {1}. An entry in another currency is made in ERPNext, where its rate is set.")
				.format(account.name, account.account_currency))
		if debit < 0 or credit < 0 or (debit and credit):
			frappe.throw(_("Each line is either a debit or a credit, above zero ({0}).").format(account.name))
		if account.account_type in ("Receivable", "Payable") and not r.party:
			frappe.throw(_("Say which customer or supplier the line on {0} is for.").format(account.name))
		party = {}
		if r.party:
			if r.party_type != "Employee":
				_party(r.party_type, r.party)
			party = {"party_type": r.party_type, "party": r.party}
		doc.append("accounts", {
			"account": account.name, "debit_in_account_currency": debit, "credit_in_account_currency": credit,
			"cost_center": r.cost_center or centre, "user_remark": (r.remark or "").strip() or None,
			"project": budgets.one_project(r.project, company), **party,
		})
	if len(doc.accounts) < 2:
		frappe.throw(_("An entry has at least two lines: what was debited, and what was credited."))
	return doc


@frappe.whitelist(methods=["POST"])
def save_journal(
	company: str, lines: str | list, posting_date: str | None = None, kind: str = "Journal Entry",
	remark: str | None = None, reference_no: str | None = None, reference_date: str | None = None,
	name: str | None = None, modified: str | None = None, post: int | str | bool = 0,
):
	"""Save a journal entry, as a draft or straight into the ledger."""
	company = one_company(company)
	if kind not in JOURNALS:
		frappe.throw(_("{0} is not made by hand here.").format(kind))
	doc = make_journal(
		company, day_of(posting_date), kind, rows_in(lines, _("The lines")), remark, reference_no, reference_date,
		name, modified,
	)
	doc.save()
	warnings = budgets.post(doc) if cint(post) else []
	return {"voucher_type": "Journal Entry", "voucher_no": doc.name, "posted": doc.docstatus == 1, "warnings": warnings}


# ---- petty cash -----------------------------------------------------------------------------


@frappe.whitelist()
def petty_cash(company: str):
	"""The company's cash accounts: what the ledger says is in each, and when each was last counted."""
	from primeos.accounts_desk.api import cash_and_bank

	company = one_company(company)
	accounts = [a for a in cash_and_bank([company]) if a.kind == "Cash"]
	for a in accounts:
		# a box is counted in the money that is in it
		a.balance = flt(a.own if a.currency != currency_of(company) else a.balance, 2)
		a.counts = frappe.get_all(
			"Comment", order_by="creation desc", limit=10, fields=["content", "creation", "comment_by", "owner"],
			filters={"reference_doctype": "Account", "reference_name": a.account, "comment_type": "Info",
				"content": ["like", COUNTED + "%"]},
		)
		for c in a.counts:
			c.comment_by = c.comment_by or frappe.utils.get_fullname(c.owner)
			del c["owner"]
	return {"accounts": accounts, "company": company, "currency": currency_of(company)}


@frappe.whitelist(methods=["POST"])
def spend(
	company: str, account: str, expense_account: str, amount: float | str | int, remark: str,
	posting_date: str | None = None, reference_no: str | None = None, project: str | None = None,
):
	"""An expense paid from cash or straight from the bank: one posted Journal Entry."""
	company = one_company(company)
	project = budgets.one_project(project, company)
	paid_from = one_account(account, company, ("Cash", "Bank"))
	spent_on = one_account(expense_account, company)
	if spent_on.root_type != "Expense":
		frappe.throw(_("{0} is not an expense account.").format(spent_on.name))
	amount = flt(amount, 2)
	if amount <= 0:
		frappe.throw(_("Enter the amount."))
	if not (remark or "").strip():
		frappe.throw(_("Say what it was for."))
	bank = paid_from.account_type == "Bank"
	if bank and not (reference_no or "").strip():
		frappe.throw(_("Give the transfer or cheque number, so that it can be matched to the bank statement."))
	doc = make_journal(company, day_of(posting_date), "Bank Entry" if bank else "Cash Entry", [
		frappe._dict(account=spent_on.name, debit=amount), frappe._dict(account=paid_from.name, credit=amount),
	], remark, reference_no)
	for line in doc.accounts:
		line.project = project
	doc.insert()
	return {"voucher_type": "Journal Entry", "voucher_no": doc.name, "warnings": budgets.post(doc)}


@frappe.whitelist(methods=["POST"])
def count_cash(
	company: str, account: str, counted: float | str | int, note: str | None = None, difference_account: str | None = None
):
	"""Count the box. The count is written on the account's own history; if it differs and an
	account is given for the difference, the difference is posted so that the ledger says what is
	really there. Nothing is posted otherwise."""
	company = one_company(company)
	box = one_account(account, company, ("Cash",))
	frappe.has_permission("Journal Entry", "create", throw=True)
	# locked, so that two counts at once cannot both post the same difference
	frappe.db.get_value("Account", box.name, "name", for_update=True)
	# read as it is now, not as it was when this request began
	expected = flt(frappe.db.sql(
		"""select sum(debit_in_account_currency - credit_in_account_currency) from `tabGL Entry` where account = %s and is_cancelled = 0 and posting_date <= %s
		lock in share mode""", (box.name, nowdate()),
	)[0][0], 2)
	counted = flt(counted, 2)
	if counted < 0:
		frappe.throw(_("Enter what was counted."))
	difference = flt(counted - expected, 2)
	money = lambda v: fmt_money(v, currency=box.account_currency or currency_of(company))  # noqa: E731
	said = _("{0} {1}, the ledger said {2}, difference {3}.").format(
		COUNTED, money(counted), money(expected), money(difference))
	posted = None
	if difference and difference_account:
		other = one_account(difference_account, company)
		doc = make_journal(company, getdate(nowdate()), "Cash Entry", [
			frappe._dict(account=box.name, debit=max(difference, 0), credit=max(-difference, 0)),
			frappe._dict(account=other.name, debit=max(-difference, 0), credit=max(difference, 0)),
		], said)
		doc.insert()
		doc.submit()
		posted = doc.name
		said += " " + _("Posted as {0}.").format(posted)
	if (note or "").strip():
		said += " " + frappe.utils.strip_html(note.strip())[:300]
	frappe.get_doc("Account", box.name).add_comment("Info", frappe.utils.escape_html(said))
	return {"expected": expected, "counted": counted, "difference": difference, "voucher_no": posted}
