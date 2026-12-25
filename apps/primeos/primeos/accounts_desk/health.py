# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Are the books sound, right now? Each line is a question with an answer worked out when the page
is opened, and the entries behind a wrong one."""

import frappe
from frappe import _
from frappe.utils import flt, nowdate

from primeos.accounts_desk import receipts
from primeos.accounts_desk.access import currency_of, one_company
from primeos.accounts_desk.api import cash_and_bank

SHOWN = 20


@frappe.whitelist()
def health(company: str):
	company = one_company(company)
	checks = [
		_balanced(company), _each_entry(company), _party_ledger(company), _invoices_posted(company), _party_named(company),
		_opening(company), _cash_below_zero(company), _drafts(company), _bank_lines(company),
		_receipts(company),
	]
	return {"checks": checks, "company": company, "currency": currency_of(company),
		"wrong": sum(c["state"] == "bad" for c in checks), "waiting": sum(c["state"] == "wait" for c in checks)}


def _check(title, state, says, rows=None, section=None):
	"""`state`: good; bad (the books are wrong); wait (nothing is wrong, somebody has work to do)."""
	return {"title": title, "state": state, "says": says, "rows": (rows or [])[:SHOWN], "more": max(len(rows or []) - SHOWN, 0),
		"section": section}


def _vouchers(rows):
	return [{"voucher_type": r["voucher_type"], "voucher_no": r["voucher_no"], "text": r.get("text"),
		"amount": flt(r.get("amount"), 2)} for r in rows]


def _balanced(company):
	debit, credit = frappe.db.sql(
		"select sum(debit), sum(credit) from `tabGL Entry` where company = %s and is_cancelled = 0", company
	)[0]
	debit, credit = flt(debit, 2), flt(credit, 2)
	return _check(
		_("The ledger balances"), "good" if abs(debit - credit) < 0.01 else "bad",
		{"text": _("Debits {0}, credits {1}."), "money": [debit, credit]}, section="trial-balance",
	)


def _each_entry(company):
	from erpnext.accounts.report.voucher_wise_balance.voucher_wise_balance import execute

	rows = execute(frappe._dict(company=company, from_date="2000-01-01", to_date="2199-12-31"))[1]
	rows = [{**r, "amount": flt(r.debit) - flt(r.credit)} for r in rows if abs(flt(r.debit) - flt(r.credit)) >= 0.01]
	return _check(
		_("Every entry balances on its own"), "bad" if rows else "good",
		{"text": _("These have more on one side than on the other.") if rows else _("Each document's debits equal its credits.")},
		_vouchers(rows),
	)


def _party_ledger(company):
	"""What customers and suppliers owe is kept twice by ERPNext: in the ledger, and document by
	document. The two have to agree, or the ageing is not the balance sheet."""
	from erpnext.accounts.report.general_and_payment_ledger_comparison.general_and_payment_ledger_comparison import (
		execute,
	)

	rows = execute(frappe._dict(company=company, account=None, voucher_no=None, period_start_date=None,
		period_end_date=None, party_type=None, party=None))[1]
	rows = [r for r in rows if abs(flt(r.get("gl_balance")) - flt(r.get("pl_balance"))) >= 0.01]
	return _check(
		_("The ageing agrees with the ledger"), "bad" if rows else "good",
		{"text": _("These count differently in the two.") if rows
			else _("What each customer and supplier owes is the same in both.")},
		_vouchers([{**r, "amount": flt(r.get("gl_balance")) - flt(r.get("pl_balance")),
			"text": r.get("party")} for r in rows]),
	)


def _invoices_posted(company):
	rows = []
	for doctype, amount in (("Sales Invoice", "base_grand_total"), ("Purchase Invoice", "base_grand_total"),
		("Payment Entry", "base_paid_amount"), ("Journal Entry", "total_debit")):
		rows += frappe.db.sql(
			f"""select '{doctype}' voucher_type, d.name voucher_no, d.{amount} amount from `tab{doctype}` d
			where d.docstatus = 1 and d.company = %s and d.{amount} != 0
				{"and d.is_opening != 'Yes'" if "Invoice" in doctype else ""}
				and not exists (select 1 from `tabGL Entry` g where g.voucher_type = '{doctype}' and g.voucher_no = d.name)""",
			company, as_dict=True,
		)
	return _check(
		_("Everything posted is in the ledger"), "bad" if rows else "good",
		{"text": _("These were posted, and the ledger has nothing for them.") if rows
			else _("Every invoice, payment and journal entry that was posted has its lines.")},
		_vouchers(rows),
	)


def _party_named(company):
	rows = frappe.db.sql(
		"""select g.voucher_type, g.voucher_no, sum(g.debit - g.credit) amount, g.account text
		from `tabGL Entry` g join `tabAccount` a on a.name = g.account
		where g.company = %s and g.is_cancelled = 0 and a.account_type in ('Receivable', 'Payable')
			and ifnull(g.party, '') = '' group by g.voucher_type, g.voucher_no, g.account""",
		company, as_dict=True,
	)
	return _check(
		_("Every receivable and payable names somebody"), "bad" if rows else "good",
		{"text": _("Nobody is named on these, so nobody can be asked for the money.") if rows
			else _("Each line has its customer or supplier.")},
		_vouchers(rows),
	)


def _opening(company):
	rows = frappe.db.sql(
		"""select g.account, sum(g.debit - g.credit) amount from `tabGL Entry` g join `tabAccount` a on a.name = g.account
		where g.company = %s and g.is_cancelled = 0 and a.account_type = 'Temporary' group by g.account
		having abs(sum(g.debit - g.credit)) >= 0.01""",
		company, as_dict=True,
	)
	return _check(
		_("The opening balances are complete"), "wait" if rows else "good",
		{"text": _("{0} still holds an amount: some opening balances have not been entered.").format(rows[0].account), "money": []}
		if rows else {"text": _("Nothing is left in the temporary opening account.")},
		[{"account": r.account, "amount": flt(r.amount, 2)} for r in rows], section="journal-entries",
	)


def _cash_below_zero(company):
	rows = [a for a in cash_and_bank([company]) if a.kind == "Cash" and flt(a.balance, 2) < 0]
	return _check(
		_("No cash box is below zero"), "bad" if rows else "good",
		{"text": _("More was paid out of these than was ever put in: something was not written down.") if rows
			else _("Each cash account holds zero or more.")},
		[{"account": a.account, "amount": flt(a.balance, 2)} for a in rows], section="petty-cash",
	)


def _drafts(company):
	rows = []
	for doctype, amount, date in (("Sales Invoice", "base_grand_total", "posting_date"),
		("Purchase Invoice", "base_grand_total", "posting_date"), ("Payment Entry", "base_paid_amount", "posting_date"),
		("Journal Entry", "total_debit", "posting_date")):
		if frappe.has_permission(doctype, "read"):
			rows += [
				{"voucher_type": doctype, "voucher_no": r.name, "amount": r.amount, "text": frappe.utils.formatdate(r.date)}
				for r in frappe.get_list(doctype, filters={"company": company, "docstatus": 0},
					fields=["name", f"{amount} as amount", f"{date} as date"], order_by=f"{date} asc", limit=200)
			]
	return _check(
		_("Drafts waiting to be posted"), "wait" if rows else "good",
		{"text": _("These are written but not posted, so no figure counts them yet.") if rows else _("There are no drafts.")},
		_vouchers(rows),
	)


def _bank_lines(company):
	n = frappe.db.count("Bank Transaction", {"company": company, "docstatus": 1, "unallocated_amount": [">", 0],
		"date": ["<=", nowdate()]})
	return _check(
		_("Bank lines still to match"), "wait" if n else "good",
		{"text": _("{0} lines from the bank are not matched to an entry.").format(n) if n
			else _("No line from the bank is waiting to be matched.")},
		section="bank-reconciliation",
	)


def _receipts(company):
	rows = receipts.without(company)
	return _check(
		_("Expenses have their receipts"), "wait" if rows else "good",
		{"text": _("These were paid in the last {0} days and nobody has added a receipt. Open one to add its photo.").format(receipts.RECENT)
			if rows else _("Each expense of the last {0} days has a paper with it.").format(receipts.RECENT)},
		_vouchers(rows),
	)
