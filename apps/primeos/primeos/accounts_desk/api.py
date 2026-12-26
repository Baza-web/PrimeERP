# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""The front page of the Accounts department: what is in the bank, what is owed, what was earned
and spent, and what needs somebody's attention. Each figure is the one the page behind it shows."""

import frappe
from frappe import _
from frappe.utils import add_days, add_months, flt, get_first_day, get_last_day, getdate, nowdate

from primeos.accounts_desk import budgets
from primeos.accounts_desk.access import companies, currency_of, dates, guard, has_access, is_on, one_company
from primeos.accounts_desk.reports import aged_parties

DRAFTS = ("Journal Entry", "Payment Entry", "Sales Invoice", "Purchase Invoice")


@frappe.whitelist()
def context():
	"""For the menu: is there an Accounts department here for this person, and what may they do in
	it. Says no more than no to anyone else, so any signed-in person may ask."""
	if not (is_on() and has_access()):
		return {"on": False}
	can = lambda doctype, ptype="create": bool(frappe.has_permission(doctype, ptype))  # noqa: E731
	names = companies()
	return {
		"on": True,
		"today": nowdate(),  # the business's day, which may not be the browser's
		"companies": [{"name": c, "currency": currency_of(c)} for c in names],
		"can": {
			"pay": can("Payment Entry") and can("Payment Entry", "submit"),
			"journal": can("Journal Entry"),
			"post": can("Journal Entry", "submit"),
			"account": can("Account"),
			"asset": can("Asset"),
			"budget": can("Budget") and can("Budget", "submit"),
			"bank_account": can("Bank Account"),
			"statement": can("Bank Transaction") and can("Bank Transaction", "submit"),
			"sales_tax": can("Sales Taxes and Charges Template"),
			"purchase_tax": can("Purchase Taxes and Charges Template"),
		},
	}


def cash_and_bank(names, on=None):
	"""Every cash and bank account of these companies and what the ledger says is in it: `balance` in
	the company's own currency, `own` in the account's."""
	if not names:
		return []
	return frappe.db.sql(
		"""
		select a.name account, a.account_name, a.account_type kind, a.company,
			a.account_currency currency, coalesce(sum(gl.debit - gl.credit), 0) balance,
			coalesce(sum(gl.debit_in_account_currency - gl.credit_in_account_currency), 0) own
		from `tabAccount` a
		left join `tabGL Entry` gl on gl.account = a.name and gl.is_cancelled = 0 and gl.posting_date <= %(on)s
		where a.account_type in ('Cash', 'Bank') and a.is_group = 0 and a.company in %(names)s
			and (a.disabled = 0 or gl.name is not null)
		group by a.name order by a.company, a.lft
		""",
		{"names": tuple(names), "on": getdate(on or nowdate())}, as_dict=True,
	)


def earned_and_spent(names, start, end, by=""):
	"""Income and expense in the ledger between two days: the same entries ERPNext's own profit and
	loss reads (a year's closing entry is not income or expense, nor is another finance book)."""
	group = {"": "'all'", "month": "date_format(gl.posting_date, '%%Y-%%m')", "company": "gl.company",
		"account": "gl.account"}[by]
	rows = frappe.db.sql(
		f"""
		select {group} k, a.root_type root, max(a.account_name) label, max(gl.company) company,
			sum(gl.credit - gl.debit) amount
		from `tabGL Entry` gl join `tabAccount` a on a.name = gl.account
		where gl.is_cancelled = 0 and gl.company in %(names)s and gl.posting_date between %(start)s and %(end)s
			and a.root_type in ('Income', 'Expense') and gl.voucher_type != 'Period Closing Voucher'
			and ifnull(gl.finance_book, '') = ''
		group by k, a.root_type
		""",
		{"names": tuple(names), "start": start, "end": end}, as_dict=True,
	)
	out = {}
	for r in rows:
		into = out.setdefault(r.k, {"income": 0.0, "expense": 0.0, "label": r.label, "company": r.company})
		into[r.root.lower()] += flt(r.amount) if r.root == "Income" else -flt(r.amount)
	return out


def _money(row):
	income, expense = flt((row or {}).get("income"), 2), flt((row or {}).get("expense"), 2)
	return {"income": income, "expense": expense, "profit": flt(income - expense, 2)}


def _attention(names, cash, owed, owing):
	"""What somebody should look at, worst first. Only what is true now is listed."""
	out = []

	def add(tone, text, section, **query):
		out.append({"tone": tone, "text": text, "section": section, "query": query})

	for a in cash:
		if a.kind == "Cash" and flt(a.balance, 2) < 0:
			add("bad", _("{0} is below zero: more was paid out than was ever put in.").format(a.account),
				"petty-cash", company=a.company)
	if owed["overdue"]:
		add("warn", _("{0} customers are past their due date.").format(owed["overdue"])
			if owed["overdue"] > 1 else _("1 customer is past the due date."), "customer-ageing")
	if owing["overdue"]:
		add("warn", _("{0} suppliers are waiting past their due date.").format(owing["overdue"])
			if owing["overdue"] > 1 else _("1 supplier is waiting past the due date."), "supplier-ageing")
	over = budgets.passed(names)
	if over:
		add("warn", _("{0} budgets for this year have been passed.").format(over)
			if over > 1 else _("1 budget for this year has been passed."), "budgets")
	for doctype in DRAFTS:
		if not frappe.has_permission(doctype, "read"):
			continue
		n = frappe.db.count(doctype, {"docstatus": 0, "company": ["in", names]})
		if not n:
			continue
		section = {"Journal Entry": "journal-entries", "Payment Entry": "payments"}.get(doctype)
		label = {"Journal Entry": _("journal entries"), "Payment Entry": _("payments"),
			"Sales Invoice": _("sales invoices"), "Purchase Invoice": _("supplier bills")}[doctype]
		add("info", _("Drafts of {0} waiting to be posted: {1}. No figure counts them yet.").format(label, n),
			section, **({"status": "Draft"} if section else {}))
	lines = frappe.db.count("Bank Transaction", {
		"docstatus": 1, "company": ["in", names], "unallocated_amount": [">", 0],
	})
	if lines:
		add("info", _("Bank statement lines not matched to an entry: {0}.").format(lines), "bank-reconciliation")
	return out


@frappe.whitelist()
def overview(company: str | None = None, from_date: str | None = None, to_date: str | None = None):
	"""One company, or all of this person's companies added together where they keep their books in
	one currency. Books in different currencies are never added up."""
	guard()
	names = [one_company(company)] if company else companies()
	start, end = dates(from_date, to_date)
	currencies = sorted({currency_of(c) for c in names})
	if len(currencies) != 1:
		return {"choose_company": True, "currencies": currencies}

	today = getdate(nowdate())
	cash = cash_and_bank(names)
	owed, owing = (_owed(names, kind) for kind in ("Customer", "Supplier"))
	period = _money(earned_and_spent(names, start, end).get("all"))
	first = getdate(add_months(get_first_day(today), -5))
	months = earned_and_spent(names, first, today, "month")
	trend = []
	for i in range(6):
		day = getdate(add_months(first, i))
		trend.append({"month": day.strftime("%Y-%m"), **_money(months.get(day.strftime("%Y-%m")))})
	spent = [
		{"account": k, "label": v["label"], "company": v["company"], "value": flt(v["expense"], 2)}
		for k, v in earned_and_spent(names, start, end, "account").items() if flt(v["expense"], 2) > 0
	]
	by_company = earned_and_spent(names, start, end, "company") if len(names) > 1 else {}
	return {
		"companies": names, "currency": currencies[0], "from": start, "to": end,
		"cash": {
			"cash": flt(sum(a.balance for a in cash if a.kind == "Cash"), 2),
			"bank": flt(sum(a.balance for a in cash if a.kind == "Bank"), 2),
			"accounts": [a for a in cash if flt(a.balance, 2)],
		},
		"receivable": owed, "payable": owing,
		"period": period,
		"trend": trend,
		"last_month": {"from": getdate(add_months(get_first_day(today), -1)), "to": getdate(get_last_day(add_months(today, -1)))},
		"spent": sorted(spent, key=lambda r: -r["value"])[:8],
		"by_company": sorted(
			({"company": k, "value": _money(v)["profit"]} for k, v in by_company.items()), key=lambda r: -r["value"]
		),
		"attention": _attention(names, cash, owed, owing),
		"recent": recent(names),
	}


def _owed(names, party_type):
	"""What is owed on one side, from the same ageing report its page shows."""
	total = advance = late = 0.0
	overdue = 0
	for c in names:
		for row in aged_parties(c, party_type):
			if row["outstanding"] < 0:
				advance -= row["outstanding"]
				continue
			total += row["outstanding"]
			late += row["late"]
			overdue += 1 if row["late"] > 0 else 0
	return {"total": flt(total, 2), "advance": flt(advance, 2), "late": flt(late, 2), "overdue": overdue}


def recent(names, limit=10):
	"""The latest entries in the ledger, one line for each document."""
	return frappe.db.sql(
		"""
		select voucher_type, voucher_no, company, max(posting_date) posting_date, max(creation) made,
			sum(debit) amount, max(ifnull(party, '')) party, max(left(ifnull(remarks, ''), 140)) remarks
		from `tabGL Entry` where is_cancelled = 0 and company in %(names)s
			and posting_date >= %(since)s
		group by voucher_type, voucher_no, company
		order by posting_date desc, made desc limit %(limit)s
		""",
		{"names": tuple(names), "limit": limit, "since": add_days(nowdate(), -400)}, as_dict=True,
	)
