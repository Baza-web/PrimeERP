# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""The books, read back: ledger, trial balance, statements and ageing.

Every report here is ERPNext's own report function, called with the dates and company the page
asks for. This module only checks who is asking, and hands the rows on in a shape the screens
share: no figure is worked out again. One thing is read here directly, the chart's balances, and
a test holds that to ERPNext's own balance of each account."""

import json

import frappe
from frappe import _
from frappe.utils import flt, formatdate, getdate, nowdate

from primeos.accounts_desk import receipts
from primeos.accounts_desk.access import currency_of, dates, guard, one_account, one_company

AGES = ("30", "60", "90", "120")
PARTY_TYPES = ("Customer", "Supplier")


def year_of(day, company):
	from erpnext.accounts.utils import get_fiscal_year

	name, start, end = get_fiscal_year(day, company=company)[:3]
	return frappe._dict(name=name, start=getdate(start), end=getdate(end))


def plain(label):
	"""ERPNext wraps the names of its total lines in quotes."""
	return (label or "").strip().strip("'")


def names_in(value):
	"""A list of names from the browser: JSON, or one name on its own."""
	if not value:
		return []
	if isinstance(value, str) and value.lstrip().startswith("["):
		value = json.loads(value)
	value = [value] if isinstance(value, str) else value
	if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
		frappe.throw(_("Give the accounts by name."))
	return value


# ---- general ledger -------------------------------------------------------------------------


def gl_report(company, start, end, accounts=None, party_type=None, party=None, voucher_no=None):
	from erpnext.accounts.report.general_ledger.general_ledger import execute

	filters = frappe._dict({
		"company": company, "from_date": start, "to_date": end, "show_remarks": 1,
		"categorize_by": "Categorize by Voucher (Consolidated)", "include_default_book_entries": 1,
	})
	if accounts:
		filters.account = json.dumps(accounts)
	if party_type and party:
		filters.party_type, filters.party = party_type, json.dumps([party])
	if voucher_no:
		filters.voucher_no = voucher_no
	return execute(filters)[1]


def ledger_rows(rows, running):
	"""ERPNext's lines, split into the opening, the entries, the totals and the closing."""
	entries, figures = [], {}
	for r in rows:
		if r.get("voucher_no"):
			entries.append({
				"date": r.get("posting_date"), "account": r.get("account"), "debit": flt(r.get("debit"), 2),
				"credit": flt(r.get("credit"), 2), "balance": flt(r.get("balance"), 2) if running else None,
				"voucher_type": r.get("voucher_type"), "voucher_no": r.get("voucher_no"),
				"party_type": r.get("party_type"), "party": r.get("party"), "against": r.get("against"),
				"remarks": "" if r.get("remarks") == "No Remarks" else (r.get("remarks") or "").removeprefix("Note: "),
			})
		elif r.get("account"):
			figures[len(figures)] = r
	# in order: opening, total, closing
	marks = list(figures.values())
	line = lambda r: {"debit": flt(r.get("debit"), 2), "credit": flt(r.get("credit"), 2)}  # noqa: E731
	opening, total, closing = (line(m) for m in (marks if len(marks) == 3 else [{}, {}, {}]))
	return {
		"rows": entries, "total": total,
		"opening": flt(opening["debit"] - opening["credit"], 2) if running else None,
		"closing": flt(closing["debit"] - closing["credit"], 2) if running else None,
	}


@frappe.whitelist()
def general_ledger(
	company: str, from_date: str | None = None, to_date: str | None = None, account: str | list | None = None,
	party_type: str | None = None, party: str | None = None, voucher_no: str | None = None, cash: int | str = 0,
):
	"""Every line of the ledger between two days. With an account (a group stands for everything
	under it), or a customer or supplier, there is an opening and a running balance as well."""
	company = one_company(company)
	start, end = dates(from_date, to_date)
	accounts = names_in(account)
	if frappe.utils.cint(cash):
		accounts = frappe.get_all(
			"Account", filters={"company": company, "is_group": 0, "account_type": ["in", ["Cash", "Bank"]]}, pluck="name"
		)
	if frappe.utils.cint(cash) and not accounts:  # nothing to show, not everything
		return {"rows": [], "total": {"debit": 0, "credit": 0}, "opening": 0, "closing": 0, "company": company,
			"currency": currency_of(company), "from": start, "to": end, "accounts": []}
	for name in accounts:
		one_account(name, company)
	if party:
		_party(party_type, party)
	running = bool(accounts or party)
	out = ledger_rows(gl_report(company, start, end, accounts, party_type, party, voucher_no), running)
	receipts.count(out["rows"])
	return {**out, "company": company, "currency": currency_of(company), "from": start, "to": end, "accounts": accounts}


def _party(party_type, party):
	if party_type not in PARTY_TYPES or not isinstance(party, str) or not frappe.db.exists(party_type, party):
		frappe.throw(_("Choose a customer or a supplier."))
	frappe.has_permission(party_type, "read", party, throw=True)


# ---- trial balance and statements -----------------------------------------------------------


@frappe.whitelist()
def trial_balance(company: str, from_date: str | None = None, to_date: str | None = None, zero: int | str = 0):
	"""ERPNext's trial balance. It covers one financial year at a time, so a first day in an
	earlier year is moved up to the start of the year the last day is in."""
	from erpnext.accounts.report.trial_balance.trial_balance import execute

	company = one_company(company)
	start, end = dates(from_date, to_date)
	year = year_of(end, company)
	moved = start < year.start
	start = max(start, year.start)
	filters = frappe._dict({
		"company": company, "fiscal_year": year.name, "from_date": start, "to_date": end,
		"with_period_closing_entry_for_opening": 1, "with_period_closing_entry_for_current_period": 1,
		"include_default_book_entries": 1, "show_net_values": 1, "show_group_accounts": 1,
		"show_zero_values": frappe.utils.cint(zero),
	})
	keys = ("opening_debit", "opening_credit", "debit", "credit", "closing_debit", "closing_credit")
	rows, total = [], dict.fromkeys(keys, 0.0)
	for r in execute(filters)[1] or []:
		if not r:
			continue
		values = {k: flt(r.get(k), 2) for k in keys}
		if r.get("parent_account") is None and plain(r.get("account")) != r.get("account"):
			total = values
			continue
		rows.append({
			"account": r["account"], "label": r["account_name"], "indent": int(r.get("indent") or 0),
			"group": bool(r.get("is_group_account")), **values,
		})
	balanced = all(abs(total[a] - total[b]) < 0.005 for a, b in (keys[:2], keys[2:4], keys[4:]))
	return {
		"rows": rows, "total": total, "balanced": balanced, "company": company, "currency": currency_of(company),
		"from": start, "to": end, "year": year.name, "moved": moved,
	}


PERIODS = {"": "Yearly", "month": "Monthly", "quarter": "Quarterly"}


def statement(columns, data, skip_total=False):
	"""A statement's rows with one value for each period, whichever of ERPNext's reports it is."""
	periods = [
		{"key": c["fieldname"], "label": c["label"]} for c in columns
		if c.get("fieldtype") == "Currency" and not (skip_total and c["fieldname"] == "total")
	]
	rows = []
	for r in data or []:
		name = r.get("account") or r.get("section")
		if not name:
			continue
		label = r.get("account_name") or r.get("section_name") or name
		own = bool(r.get("account")) and plain(name) == name and not r.get("section")
		rows.append({
			"account": name if own else None, "accounts": r.get("accounts") or [],
			"label": plain(label), "indent": int(r.get("indent") or 0),
			"group": bool(r.get("is_group")), "total": not own and not r.get("accounts") and not r.get("indent"),
			"heading": all(r.get(p["key"]) is None for p in periods),
			"values": {p["key"]: (flt(r[p["key"]], 2) if r.get(p["key"]) is not None else None) for p in periods},
		})
	return periods, rows


def _range(company, start, end, by, **more):
	year_of(start, company), year_of(end, company)
	return frappe._dict({
		"company": company, "filter_based_on": "Date Range", "period_start_date": start, "period_end_date": end,
		"periodicity": PERIODS.get(by, "Yearly"), "include_default_book_entries": 1, **more,
	})


@frappe.whitelist()
def profit_and_loss(company: str, from_date: str | None = None, to_date: str | None = None, by: str = ""):
	from erpnext.accounts.report.profit_and_loss_statement.profit_and_loss_statement import execute

	company = one_company(company)
	start, end = dates(from_date, to_date)
	columns, data, _message, _chart, summary = execute(_range(company, start, end, by, accumulated_values=0))[:5]
	periods, rows = statement(columns, data, skip_total=False)
	if len(periods) == 2 and periods[1]["key"] == "total":
		periods = periods[:1]  # one period and its total say the same thing twice
	figures = [flt(s["value"], 2) for s in summary if s.get("type") != "separator"]
	return {
		"periods": periods, "rows": rows, "company": company, "currency": currency_of(company),
		"from": start, "to": end,
		"summary": dict(zip(("income", "expense", "profit"), figures, strict=False)),
	}


@frappe.whitelist()
def balance_sheet(company: str, on: str | None = None):
	"""What the business owns and owes on one day."""
	from erpnext.accounts.report.balance_sheet.balance_sheet import execute

	company = one_company(company)
	day = getdate(on or nowdate())
	year = year_of(day, company)
	columns, data, message, _chart, summary = execute(_range(company, year.start, day, "", accumulated_values=1))[:5]
	periods, rows = statement(columns, data, skip_total=True)
	key = periods[-1]["key"]
	for p in periods:
		p["label"] = formatdate(day)
	figures = [flt(s["value"], 2) for s in summary if s.get("type") != "separator"]
	total = dict(zip(("assets", "liabilities", "equity", "profit"), figures, strict=False))
	other = flt(total.get("liabilities")) + flt(total.get("equity")) + flt(total.get("profit"))
	unclosed = _opening_difference(message)
	return {
		"periods": periods, "rows": rows, "company": company, "currency": currency_of(company), "on": day,
		"from": year.start, "key": key, "summary": total, "note": unclosed,
		"balanced": abs(flt(total.get("assets")) - other) < 0.01,
	}


def _opening_difference(message):
	return frappe.utils.strip_html(message) if message else ""


@frappe.whitelist()
def cash_flow(company: str, from_date: str | None = None, to_date: str | None = None, by: str = ""):
	"""Where the cash came from and went. ERPNext works from the profit to the change in cash; the
	opening and closing are what the cash and bank accounts really held."""
	from erpnext.accounts.report.cash_flow.cash_flow import execute

	company = one_company(company)
	start, end = dates(from_date, to_date)
	filters = _range(company, start, end, by, accumulated_values=0, show_opening_and_closing_balance=1)
	columns, data = execute(filters)[:2]
	periods, rows = statement(columns, data)
	if len(periods) == 2 and periods[1]["key"] == "total":
		periods = periods[:1]
	first, last = ([p["key"] for p in periods if p["key"] != "total"][i] for i in (0, -1))
	# a span of more than a year has a column for each part of it, and ERPNext gives no total
	summed = lambda r: flt(sum(flt(r["values"].get(p["key"])) for p in periods if p["key"] != "total"), 2)  # noqa: E731
	# the last three lines are opening, net change (a second time) and closing
	opening, change, closing = rows[-3:]
	opening["label"], closing["label"] = _("Cash at the start"), _("Cash at the end")
	opening["total"] = closing["total"] = True
	profit = next((r for r in rows if r["label"] == plain(_("Profit for the year"))), None)
	if profit:
		profit.update({"profit": True, "label": _("Profit for the period")})
	return {
		"periods": periods, "rows": rows[:-3] + [opening, closing], "company": company,
		"currency": currency_of(company), "from": start, "to": end,
		"summary": {"opening": flt(opening["values"].get(first), 2), "change": summed(change), "closing": flt(closing["values"].get(last), 2)},
	}


# ---- ageing and statements of account -------------------------------------------------------


def _aged(company, party_type, on=None, party=None):
	module = "accounts_receivable" if party_type == "Customer" else "accounts_payable"
	filters = frappe._dict({
		"company": company, "report_date": getdate(on or nowdate()), "ageing_based_on": "Due Date",
		"age_as_on": "Report Date", "range": ", ".join(AGES),
	})
	if party:
		filters.party_type, filters.party = party_type, [party]
	return module, filters


def _open_items(company, party_type, on=None, party=None):
	module, filters = _aged(company, party_type, on, party)
	return [
		r for r in frappe.get_attr(f"erpnext.accounts.report.{module}.{module}.execute")(filters)[1]
		if r.get("voucher_no") and r.get("party_type") == party_type and abs(flt(r.get("outstanding"))) >= 0.005
	]


def _late_days(row, on):
	due = row.get("due_date") or row.get("posting_date")
	return (getdate(on or nowdate()) - getdate(due)).days if due else 0


def aged_parties(company, party_type, on=None):
	"""One line for each customer or supplier with something open: what is not due, and how late
	the rest is. Built from the lines of ERPNext's own receivable or payable report."""
	out = {}
	for r in _open_items(company, party_type, on):
		row = out.setdefault(r.party, {
			"party": r.party, "name": None, "outstanding": 0.0, "advance": 0.0, "not_due": 0.0, "late": 0.0,
			"b1": 0.0, "b2": 0.0, "b3": 0.0, "b4": 0.0, "b5": 0.0, "items": 0,
		})
		amount, days = flt(r.outstanding), _late_days(r, on)
		row["outstanding"] += amount
		row["items"] += 1
		if amount < 0:
			row["advance"] -= amount  # paid ahead, or a credit note: it is not late
		elif days <= 0:
			row["not_due"] += amount
		else:
			row["late"] += amount
			row[f"b{1 + sum(days > int(a) for a in AGES)}"] += amount
	field = "customer_name" if party_type == "Customer" else "supplier_name"
	names = dict(frappe.get_all(
		party_type, filters={"name": ["in", list(out)]}, fields=["name", field], as_list=True
	)) if out else {}
	for row in out.values():
		row["name"] = names.get(row["party"]) or row["party"]
		for k, v in row.items():
			if isinstance(v, float):
				row[k] = flt(v, 2)
	return sorted(out.values(), key=lambda r: -r["outstanding"])


@frappe.whitelist()
def ageing(company: str, party_type: str, on: str | None = None):
	company = one_company(company)
	if party_type not in PARTY_TYPES:
		frappe.throw(_("Choose customers or suppliers."))
	rows = aged_parties(company, party_type, on)
	keys = ("not_due", "b1", "b2", "b3", "b4", "b5", "advance", "outstanding", "late")
	return {
		"rows": rows, "total": {k: flt(sum(r[k] for r in rows), 2) for k in keys}, "company": company,
		"currency": currency_of(company), "on": getdate(on or nowdate()),
	}


@frappe.whitelist()
def open_items(company: str, party_type: str, party: str, on: str | None = None):
	"""The invoices and payments behind one line of the ageing."""
	company = one_company(company)
	_party(party_type, party)
	rows = []
	for r in _open_items(company, party_type, on, party):
		rows.append({
			"voucher_type": r.voucher_type, "voucher_no": r.voucher_no, "date": r.posting_date, "due": r.due_date,
			"invoiced": flt(r.invoiced, 2), "paid": flt(flt(r.paid) + flt(r.credit_note), 2),
			"outstanding": flt(r.outstanding, 2), "late_days": max(_late_days(r, on), 0) if r.outstanding > 0 else 0,
		})
	return {"rows": rows, "outstanding": flt(sum(r["outstanding"] for r in rows), 2), "currency": currency_of(company)}


@frappe.whitelist()
def party_statement(
	company: str, party_type: str, party: str, from_date: str | None = None, to_date: str | None = None
):
	"""A statement of account: what was owed at the start, each invoice and payment, and what is
	owed at the end. For a supplier the signs are turned round, so what we owe them is positive."""
	company = one_company(company)
	_party(party_type, party)
	start, end = dates(from_date, to_date)
	out = ledger_rows(gl_report(company, start, end, None, party_type, party), True)
	sign = 1 if party_type == "Customer" else -1
	for r in out["rows"]:
		r["balance"] = flt(sign * r["balance"], 2)
	out["opening"], out["closing"] = flt(sign * out["opening"], 2), flt(sign * out["closing"], 2)
	field = "customer_name" if party_type == "Customer" else "supplier_name"
	aged = next((r for r in aged_parties(company, party_type, end) if r["party"] == party), None)
	return {
		**out, "company": company, "currency": currency_of(company), "from": start, "to": end, "ageing": aged,
		"party_type": party_type, "party": party, "name": frappe.db.get_value(party_type, party, field),
	}


# ---- chart of accounts ----------------------------------------------------------------------


@frappe.whitelist()
def chart(company: str):
	"""Every account in the order of the chart, with what it holds today. A group holds what is
	under it."""
	company = one_company(company)
	rows = frappe.get_all(
		"Account", filters={"company": company}, order_by="lft",
		fields=["name", "account_name", "account_number", "parent_account", "is_group", "root_type", "account_type",
			"account_currency", "disabled", "freeze_account", "lft", "rgt"],
	)
	held = dict(frappe.db.sql(
		"""select account, sum(debit - credit) from `tabGL Entry`
		where is_cancelled = 0 and company = %s and posting_date <= %s group by account""",
		(company, nowdate()),
	))
	open_groups = []
	for r in rows:
		while open_groups and open_groups[-1].rgt < r.lft:
			open_groups.pop()
		r.indent = len(open_groups)
		r.balance = 0.0
		amount = flt(held.get(r.name))
		sign = 1 if r.root_type in ("Asset", "Expense") else -1
		for group in [*open_groups, r]:
			group.balance += sign * amount
		r.used = r.name in held
		if r.is_group:
			open_groups.append(r)
	for r in rows:
		r.balance = flt(r.balance, 2)
		del r["lft"], r["rgt"]
	return {"rows": rows, "company": company, "currency": currency_of(company)}


@frappe.whitelist()
def accounts(company: str, kinds: str | None = None, roots: str | None = None):
	"""The accounts of a company that can be posted to, for choosing one."""
	company = one_company(company)
	filters = {"company": company, "is_group": 0, "disabled": 0}
	if kinds:
		filters["account_type"] = ["in", [k.strip() for k in kinds.split(",")]]
	if roots:
		filters["root_type"] = ["in", [k.strip() for k in roots.split(",")]]
	return frappe.get_all(
		"Account", filters=filters, order_by="lft",
		fields=["name", "account_name", "account_number", "root_type", "account_type", "account_currency"],
	)


@frappe.whitelist()
def years():
	"""The financial years there are, newest first, for the date presets."""
	guard()
	rows = frappe.get_all(
		"Fiscal Year", filters={"disabled": 0}, fields=["name", "year_start_date", "year_end_date"],
		order_by="year_start_date desc",
	)
	return [{"name": r.name, "start": r.year_start_date, "end": r.year_end_date} for r in rows]
