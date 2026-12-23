# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Bank reconciliation: a statement from the bank, line by line, against the ledger.

The lines are ERPNext Bank Transactions on an ERPNext Bank Account, and matching is ERPNext's own
bank reconciliation: this reads the file the bank gives, and puts the two side by side."""

import csv
import io
import re
from collections import Counter

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, getdate, nowdate

from primeos.accounts_desk.access import currency_of, dates, guard, one_account, one_company
from primeos.accounts_desk.entries import rows_in

MOST_LINES = 2000
# the words banks use at the top of each column
HEADS = {
	"date": ("date", "transaction date", "txn date", "posting date", "value date", "post date", "trans date"),
	"description": ("description", "particulars", "narration", "details", "transaction details", "remarks", "memo"),
	"reference": ("reference", "ref", "ref no", "reference no", "reference number", "cheque no", "cheque number", "chq no"),
	"out": ("debit", "withdrawal", "withdrawals", "paid out", "money out", "dr", "debits", "debit amount"),
	"in": ("credit", "deposit", "deposits", "paid in", "money in", "cr", "credits", "credit amount"),
	"amount": ("amount", "transaction amount"),
}


def one_bank_account(name, ptype="read"):
	guard()
	row = frappe.db.get_value(
		"Bank Account", name, ["name", "account_name", "account", "company", "bank", "is_company_account"], as_dict=True
	) if isinstance(name, str) else None
	if not row or not row.account:
		frappe.throw(_("Choose one of the company's bank accounts."))
	one_company(row.company)
	frappe.has_permission("Bank Account", ptype, row.name, throw=True)
	return row


def one_line(name, ptype="read"):
	guard()
	doc = frappe.get_doc("Bank Transaction", name, for_update=ptype != "read")
	one_company(doc.company)
	doc.check_permission(ptype)
	return doc


@frappe.whitelist()
def bank_accounts(company: str):
	"""The company's bank accounts, and the ledger's bank accounts that have none set up yet."""
	company = one_company(company)
	rows = frappe.get_list(
		"Bank Account", filters={"company": company, "is_company_account": 1, "disabled": 0, "account": ["is", "set"]},
		fields=["name", "account_name", "account", "bank", "bank_account_no"], order_by="is_default desc, name",
	)
	taken = {r.account for r in rows}
	free = [
		a for a in frappe.get_all(
			"Account", filters={"company": company, "is_group": 0, "disabled": 0, "account_type": "Bank"},
			fields=["name", "account_name"], order_by="lft",
		) if a.name not in taken
	]
	return {"rows": rows, "free": free, "banks": frappe.get_all("Bank", pluck="name", order_by="name"),
		"currency": currency_of(company), "can_add_bank": bool(frappe.has_permission("Bank", "create"))}


@frappe.whitelist(methods=["POST"])
def add_bank_account(company: str, account: str, bank: str, account_name: str, bank_account_no: str | None = None):
	company = one_company(company)
	ledger = one_account(account, company, ("Bank",))
	bank = (bank or "").strip()
	if not bank or not (account_name or "").strip():
		frappe.throw(_("Give the bank and a name for the account."))
	if not frappe.db.exists("Bank", bank):
		frappe.get_doc({"doctype": "Bank", "bank_name": bank}).insert()
	doc = frappe.get_doc({
		"doctype": "Bank Account", "account_name": account_name.strip(), "bank": bank, "account": ledger.name,
		"company": company, "is_company_account": 1, "bank_account_no": (bank_account_no or "").strip() or None,
	}).insert()
	return {"name": doc.name}


@frappe.whitelist()
def lines(bank_account: str, from_date: str | None = None, to_date: str | None = None, show: str = "open"):
	"""The statement's lines, and how the ledger and the bank stand to each other on the last day."""
	from erpnext.accounts.report.bank_reconciliation_statement.bank_reconciliation_statement import execute

	account = one_bank_account(bank_account)
	start, end = dates(from_date, to_date)
	filters = {"bank_account": account.name, "docstatus": 1, "date": ["between", [start, end]]}
	rows = frappe.get_list(
		"Bank Transaction", filters=filters, order_by="date desc, creation desc", limit=MOST_LINES,
		fields=["name", "date", "description", "reference_number", "deposit", "withdrawal", "allocated_amount",
			"unallocated_amount", "status"],
	)
	matched = {}
	if rows:
		for p in frappe.get_all(
			"Bank Transaction Payments", filters={"parent": ["in", [r.name for r in rows]]},
			fields=["parent", "payment_document as voucher_type", "payment_entry as voucher_no", "allocated_amount as amount"],
		):
			matched.setdefault(p.parent, []).append(p)
	for r in rows:
		r.amount = flt(flt(r.deposit) - flt(r.withdrawal), 2)
		r.open = flt(r.unallocated_amount, 2) > 0
		r.matched = matched.get(r.name, [])
	still = [r for r in rows if r.open]
	data = [r for r in execute(frappe._dict(
		account=account.account, report_date=end, company=account.company, include_pos_transactions=1
	))[1] if r]
	uncleared = [r for r in data if r.get("payment_document")]
	return {
		"account": account, "rows": still if show == "open" else [r for r in rows if not r.open] if show == "done" else rows,
		"from": start, "to": end, "currency": frappe.get_cached_value("Account", account.account, "account_currency") or currency_of(account.company),
		"open": len(still), "open_amount": flt(sum(abs(r.unallocated_amount) for r in still), 2), "done": len(rows) - len(still),
		"ledger": flt(_balance(account.account, end), 2),
		"uncleared": [
			{"voucher_type": r.get("payment_document"), "voucher_no": r.get("payment_entry"), "date": r.get("posting_date"),
				"amount": flt(flt(r.get("debit")) - flt(r.get("credit")), 2), "against": r.get("against_account"),
				"reference": r.get("reference_no")}
			for r in uncleared
		],
		"expected": flt(flt(data[-1].get("debit")) - flt(data[-1].get("credit")), 2) if data else 0.0,
	}


def _balance(account, on):
	from erpnext.accounts.utils import get_balance_on

	return get_balance_on(account, on, in_account_currency=True)


# ---- reading the bank's file ----------------------------------------------------------------


def _number(text):
	"""1,234.50  (1,234.50)  -1234.5  1234.50 CR  1.234,50  .50. One that could be read two ways is
	refused, and its line is listed as not read."""
	text = (text or "").strip()
	if not text:
		return 0.0
	negative = text.startswith("(") or "-" in text or bool(re.search(r"\bdr\b", text, re.I))
	# the point after "Rs" is not a decimal point
	found = re.search(r"\d[\d.,' \u00a0]*|(?<![A-Za-z])[.,]\d+", text)
	if not found:
		raise ValueError(text)
	digits = re.sub(r"[' \u00a0]", "", found.group()).rstrip(".,")
	whole, part = digits, ""
	marks = [c for c in digits if c in ".,"]
	if marks:
		last = marks[-1]
		whole, part = digits.rsplit(last, 1)
		if len(set(marks)) == 1:
			grouped = bool(re.fullmatch(r"\d{1,3}([.,]\d{2,3})*[.,]\d{3}", digits))
			if last == "," and grouped or last == "." and grouped and len(marks) > 1:
				whole, part = digits, ""  # 1,234  1,23,456  1.234.567
			elif len(marks) > 1 or len(part) > 2:
				raise ValueError(text)
		elif marks.count(last) > 1:
			raise ValueError(text)
	number = float(f"{re.sub('[.,]', '', whole) or 0}.{part or 0}")
	return -number if negative else number


def _date(text, day_first):
	text = (text or "").strip()
	m = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", text)
	if m:
		return getdate(f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}")
	m = re.match(r"^(\d{1,2})[-/. ](\d{1,2})[-/. ](\d{2,4})", text)
	if m:
		a, b, y = int(m[1]), int(m[2]), int(m[3])
		day, month = (a, b) if day_first else (b, a)
		return getdate(f"{y + 2000 if y < 100 else y}-{month:02d}-{day:02d}")
	if re.match(r"^\d{1,2}[-/ ][A-Za-z]{3,9}[-/ ,]+\d{2,4}", text):
		return getdate(text)
	raise ValueError(text)


# how a bank says which way the money went, where every amount is written without a sign
SIDES = {"d": -1, "dr": -1, "debit": -1, "w": -1, "withdrawal": -1, "c": 1, "cr": 1, "credit": 1, "deposit": 1}


def _side(cell):
	return SIDES.get(re.sub(r"[^a-z]", "", (cell or "").lower()))


def _side_column(rows, taken):
	"""The column that says debit or credit, by what is in it: banks name it a dozen ways."""
	for i in range(max(map(len, rows), default=0)):
		said = [r[i] for r in rows if i < len(r) and r[i].strip()]
		if i not in taken and said and all(_side(c) for c in said):
			return i
	return None


def _columns(row):
	found = {}
	for i, cell in enumerate(row):
		name = re.sub(r"\(.*?\)|[^a-z ]", " ", (cell or "").lower())
		name = " ".join(name.split())
		for key, words in HEADS.items():
			if key not in found and name in words:
				found[key] = i
				break
	return found if "date" in found and ("amount" in found or "in" in found or "out" in found) else None


def parse(text, day_first=True):
	"""The lines of a bank's CSV file, and the ones that could not be read (with why)."""
	text = (text or "").lstrip("\ufeff")
	sample = text[:4000]
	delimiter = max([",", ";", "\t"], key=sample.count)
	head, out, problems = None, [], []
	table = []
	for number, row in enumerate(csv.reader(io.StringIO(text), delimiter=delimiter), 1):
		if head is None:
			head = _columns(row)
		elif head["date"] < len(row) and row[head["date"]].strip():  # else: totals, or the end of the page
			table.append((number, row))
	side = _side_column([r for _n, r in table], head.values()) if head and "amount" in head else None
	for number, row in table:
		cell = lambda key: (row[head[key]].strip() if key in head and head[key] < len(row) else "")  # noqa: B023, E731
		try:
			day = _date(cell("date"), day_first)
			if "amount" not in head:
				amount = abs(_number(cell("in"))) - abs(_number(cell("out")))
			else:
				amount = _number(cell("amount"))
				if side is not None and amount:
					amount = abs(amount) * _side(row[side] if side < len(row) else "")
		except Exception:
			problems.append({"line": number, "text": " | ".join(row)[:160]})
			continue
		if not flt(amount, 2):
			continue
		out.append({
			"date": str(day), "description": cell("description")[:1000], "reference": cell("reference")[:140],
			"amount": flt(amount, 2),
		})
		if len(out) > MOST_LINES:
			frappe.throw(_("That file has more than {0} lines. Take a shorter period.").format(MOST_LINES))
	if head is None:
		frappe.throw(_("No row of column names was found. The file needs a date column and an amount, or money in and money out."))
	return out, problems


def _key(date, description, reference, amount):
	return (str(date), " ".join((description or "").split()).lower(), (reference or "").strip().lower(), flt(amount, 2))


def _new_only(account, found, locked=False):
	"""Leave out the lines already brought in. Two alike in one file are two lines: each stored one
	stands for one of them, so the same file read twice adds nothing. `locked`: read what is stored
	at this moment, not as it was when this request began."""
	if not found:
		return []
	days = [f["date"] for f in found]
	stored = Counter(
		_key(r.date, r.description, r.reference_number, flt(r.deposit) - flt(r.withdrawal))
		for r in frappe.db.sql(
			"""select date, description, reference_number, deposit, withdrawal from `tabBank Transaction`
			where bank_account = %s and docstatus = 1 and date between %s and %s""" + (" for update" if locked else ""),
			(account.name, min(days), max(days)), as_dict=True,
		)
	)
	new = []
	for f in found:
		key = _key(f["date"], f["description"], f["reference"], f["amount"])
		if stored[key]:
			stored[key] -= 1
		else:
			new.append(f)
	return new


@frappe.whitelist(methods=["POST"])
def read_statement(bank_account: str, text: str, day_first: int | str | bool = 1):
	"""Read the bank's file and say what would be added. Nothing is stored yet."""
	account = one_bank_account(bank_account)
	found, problems = parse(text, bool(cint(day_first)))
	new = _new_only(account, found)
	return {"rows": new, "already": len(found) - len(new), "problems": problems[:20], "unread": len(problems)}


@frappe.whitelist(methods=["POST"])
def add_statement(bank_account: str, rows: str | list):
	"""Store the lines that were read. Each becomes a submitted Bank Transaction; the ledger does
	not change."""
	account = one_bank_account(bank_account)
	found = []
	for r in rows_in(rows, _("The statement"))[: MOST_LINES + 1]:
		if not flt(r.amount, 2):
			continue
		found.append({"date": str(getdate(r.date)), "description": str(r.description or "")[:1000],
			"reference": str(r.reference or "")[:140], "amount": flt(r.amount, 2)})
	if any(getdate(f["date"]) > getdate(nowdate()) for f in found):
		frappe.throw(_("A line is dated in the future. Check whether the day or the month comes first."))
	# locked, so that the same file sent twice at once is still stored once
	frappe.db.get_value("Bank Account", account.name, "name", for_update=True)
	new = _new_only(account, found, locked=True)
	for f in new:
		doc = frappe.get_doc({
			"doctype": "Bank Transaction", "bank_account": account.name, "company": account.company, "date": f["date"],
			"description": f["description"], "reference_number": f["reference"] or None,
			"deposit": max(f["amount"], 0), "withdrawal": max(-f["amount"], 0),
			"currency": frappe.get_cached_value("Account", account.account, "account_currency"),
		})
		doc.insert()
		doc.submit()
	return {"added": len(new), "already": len(found) - len(new)}


# ---- matching -------------------------------------------------------------------------------


@frappe.whitelist()
def matches(line: str):
	"""Entries this line could be, the likeliest first. ERPNext finds them; an entry for exactly
	the amount is marked."""
	from erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool import get_linked_payments

	doc = one_line(line)
	day = getdate(doc.date)
	found = get_linked_payments(
		doc.name, ["payment_entry", "journal_entry"], from_date=add_days(day, -120), to_date=add_days(day, 30)
	)
	rows = []
	for v in found:
		amount = flt(v.get("paid_amount"), 2)
		if amount <= 0:
			continue
		rows.append({
			"voucher_type": v["doctype"], "voucher_no": v["name"], "amount": amount, "date": v.get("posting_date"),
			"reference": v.get("reference_no"), "party": v.get("party"),
			"exact": abs(amount - flt(doc.unallocated_amount, 2)) < 0.005,
			"away": abs((getdate(v.get("posting_date") or day) - day).days),
		})
	rows.sort(key=lambda r: (not r["exact"], r["away"]))
	return {"rows": rows[:50], "left": flt(doc.unallocated_amount, 2)}


@frappe.whitelist(methods=["POST"])
def match(line: str, vouchers: str | list):
	from erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool import reconcile_vouchers

	doc = one_line(line, "write")
	chosen = rows_in(vouchers, _("The entries"))
	if not chosen:
		frappe.throw(_("Choose the entry this line is."))
	for v in chosen:
		if v.voucher_type not in ("Payment Entry", "Journal Entry"):
			frappe.throw(_("Choose a payment or a journal entry."))
		if frappe.db.get_value(v.voucher_type, v.voucher_no, "company") != doc.company:
			frappe.throw(_("{0} is another company's.").format(v.voucher_no), frappe.PermissionError)
	reconcile_vouchers(doc.name, frappe.as_json([
		{"payment_doctype": v.voucher_type, "payment_name": v.voucher_no} for v in chosen
	]))
	return _after(doc.name)


def _after(name):
	row = frappe.db.get_value("Bank Transaction", name, ["status", "unallocated_amount"], as_dict=True)
	return {"status": row.status, "left": flt(row.unallocated_amount, 2)}


@frappe.whitelist(methods=["POST"])
def unmatch(line: str):
	one_line(line, "write").remove_payment_entries()
	return _after(line)


@frappe.whitelist(methods=["POST"])
def post_line(line: str, account: str):
	"""A line the ledger does not have yet (bank charges, interest): post it to an account, and
	match the two."""
	from erpnext.accounts.doctype.bank_reconciliation_tool.bank_reconciliation_tool import create_journal_entry_bts

	doc = one_line(line, "write")
	other = one_account(account, doc.company)
	if other.is_group or other.account_type in ("Receivable", "Payable"):
		frappe.throw(_("Money from a customer or to a supplier is recorded under Payments, then matched here."))
	if flt(doc.allocated_amount):
		frappe.throw(_("Part of this line is matched already. Undo that first."))
	create_journal_entry_bts(
		doc.name, reference_number=doc.reference_number or doc.name, reference_date=str(doc.date),
		posting_date=str(doc.date), entry_type="Bank Entry", second_account=other.name,
	)
	return _after(doc.name)


@frappe.whitelist(methods=["POST"])
def remove_line(line: str):
	"""Take out a line that should not have been brought in. Its match, if any, is undone."""
	one_line(line, "cancel").cancel()
	return {"removed": line}
