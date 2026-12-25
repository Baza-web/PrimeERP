# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Budgets: what may be spent on each kind of expense in a financial year, for the whole company or
for one project, against what the ledger says was spent.

Each one is an ERPNext Budget, and ERPNext does the checking whenever anything is posted, from here
or anywhere else. "The whole company" is the company's top cost centre, which stands for every one
under it."""

import frappe
from erpnext.accounts.doctype.budget.budget import BudgetError
from frappe import _
from frappe.utils import date_diff, flt, fmt_money, getdate, nowdate

from primeos.accounts_desk.access import currency_of, guard, one_account, one_company
from primeos.property import hidden

ACTIONS = ("Warn", "Stop")


def one_year(year):
	row = frappe.db.get_value(
		"Fiscal Year", year, ["name", "year_start_date as start", "year_end_date as end"], as_dict=True
	) if year and isinstance(year, str) else None
	if not row:
		frappe.throw(_("Choose a financial year."))
	return row


def year_of(day, company):
	"""The financial year a day falls in. One that is kept for some companies only is not everybody's."""
	return next(iter(frappe.db.sql(
		"""select y.name, y.year_start_date start, y.year_end_date end from `tabFiscal Year` y
		where y.disabled = 0 and %(day)s between y.year_start_date and y.year_end_date and (
			not exists (select 1 from `tabFiscal Year Company` c where c.parent = y.name)
			or exists (select 1 from `tabFiscal Year Company` c where c.parent = y.name and c.company = %(company)s))
		order by exists (select 1 from `tabFiscal Year Company` c where c.parent = y.name) desc, y.year_start_date desc limit 1""",
		{"day": day, "company": company}, as_dict=True,
	)), None)


def top_centre(company):
	return frappe.db.get_value("Cost Center", {"company": company, "is_group": 1, "parent_cost_center": ["is", "not set"]})


def projects_of(company):
	return frappe.get_all(
		"Project", filters=hidden.not_hidden("Project", {"company": company}), fields=["name", "project_name"],
		order_by="project_name",
	)


def one_project(project, company):
	if not project:
		return None
	if not isinstance(project, str) or project not in [p.name for p in projects_of(company)]:
		frappe.throw(_("Choose a project of {0}.").format(company))
	return project


def ledger(company, year, accounts=None, fresh=False):
	"""What the ledger says went on each expense account in the year, by project and cost centre. Closing
	the year's books empties the accounts; that is not money coming back, so it is left out. `fresh`
	reads what others have posted since this request began."""
	if accounts is not None and not accounts:
		return []
	return frappe.db.sql(
		f"""select gl.account, gl.project, gl.cost_center, sum(gl.debit - gl.credit) spent
		from `tabGL Entry` gl join `tabAccount` a on a.name = gl.account
		where gl.company = %(company)s and gl.is_cancelled = 0 and a.root_type = 'Expense'
			and gl.posting_date between %(start)s and %(end)s and gl.voucher_type != 'Period Closing Voucher'
			{"and gl.account in %(accounts)s" if accounts else ""}
		group by gl.account, gl.project, gl.cost_center {"lock in share mode" if fresh else ""}""",
		{"company": company, "start": year.start, "end": year.end, "accounts": tuple(accounts or ())}, as_dict=True,
	)


def centres_under(centre, company):
	"""The cost centres a budget stands for; None for the top one, which stands for everything."""
	if centre == top_centre(company):
		return None
	lft, rgt = frappe.db.get_value("Cost Center", centre, ["lft", "rgt"])
	return set(frappe.get_all("Cost Center", filters={"lft": [">=", lft], "rgt": ["<=", rgt]}, pluck="name"))


def add_up(lines, account, project=None, centres=None):
	return flt(sum(
		l.spent for l in lines
		if l.account == account and (l.project == project if project else centres is None or l.cost_center in centres)
	), 2)


def budget_rows(company, year, accounts=None, limits=False, fresh=False):
	"""Every posted budget line on an expense account of the company, with what was spent against it."""
	rows = frappe.db.sql(
		f"""select b.name budget, b.budget_against against, b.cost_center, b.project, p.project_name, ba.account, a.account_name,
			ba.budget_amount amount, if(b.primeos_limit = 1 or (b.applicable_on_booking_actual_expenses = 1
				and b.action_if_annual_budget_exceeded = 'Stop'), 'Stop', 'Warn') action
		from `tabBudget` b join `tabBudget Account` ba on ba.parent = b.name join `tabAccount` a on a.name = ba.account
		left join `tabProject` p on p.name = b.project
		where b.docstatus = 1 and b.company = %(company)s and b.fiscal_year = %(year)s and a.root_type = 'Expense'
			{"and ba.account in %(accounts)s" if accounts else ""} {"and b.primeos_limit = 1" if limits else ""}
		order by b.project is not null, p.project_name, b.cost_center, a.lft""",
		{"company": company, "year": year.name, "accounts": tuple(accounts or ())}, as_dict=True,
	)
	if not rows:
		return []
	top, gone, centres = top_centre(company), set(hidden.names()), {}
	lines = ledger(company, year, {r.account for r in rows}, fresh)
	out = []
	for r in rows:
		if r.project in gone and not limits:
			continue
		if r.cost_center and r.cost_center not in centres:
			centres[r.cost_center] = centres_under(r.cost_center, company)
		r.amount = flt(r.amount, 2)
		r.spent = add_up(lines, r.account, r.project, centres.get(r.cost_center))
		r.left = flt(r.amount - r.spent, 2)
		r.used = flt(r.spent / r.amount * 100, 1) if r.amount else None
		r.on = r.project_name or r.project or ("" if r.cost_center == top else r.cost_center)
		out.append(r)
	return out


@frappe.whitelist()
def budgets(company: str, year: str | None = None):
	"""One company's budgets for a year, and what was spent with no budget at all."""
	company = one_company(company)
	year = one_year(year) if year else year_of(nowdate(), company)
	if not year:
		frappe.throw(_("There is no financial year for today. Add one in ERPNext first."))
	rows, today = budget_rows(company, year), getdate(nowdate())
	days = date_diff(year.end, year.start) + 1
	gone = min(max(date_diff(today, year.start) + 1, 0), days)
	planned = {r.account for r in rows if not r.on}
	whole = {}
	for l in ledger(company, year):
		whole[l.account] = whole.get(l.account, 0) + l.spent
	return {
		"rows": rows, "company": company, "currency": currency_of(company), "year": year,
		"gone": flt(gone / days * 100, 1),
		"budget": flt(sum(r.amount for r in rows if not r.on), 2), "spent": flt(sum(r.spent for r in rows if not r.on), 2),
		"unplanned": sorted(
			({"account": k, "spent": flt(v, 2)} for k, v in whole.items() if flt(v, 2) > 0 and k not in planned),
			key=lambda r: -r["spent"],
		),
	}


@frappe.whitelist()
def projects(company: str):
	"""The projects an expense or a budget can be for."""
	return projects_of(one_company(company))


@frappe.whitelist()
def last_year(company: str, account: str, year: str, project: str | None = None, budget: str | None = None):
	"""What went on this account in the year before, to help set the next figure."""
	company = one_company(company)
	account = one_account(account, company).name
	before = year_of(frappe.utils.add_days(one_year(year).start, -1), company)
	if not before:
		return None
	centre = budget and frappe.db.get_value("Budget", {"name": budget, "company": company}, "cost_center")
	return {"year": before.name, "spent": add_up(
		ledger(company, before, [account]), account, one_project(project, company), centre and centres_under(centre, company))}


@frappe.whitelist(methods=["POST"])
def set_budget(
	company: str, year: str, account: str, amount: float | str | int, project: str | None = None,
	action: str = "Warn", budget: str | None = None,
):
	"""Set, change or (with zero) take away the budget of one account. ERPNext keeps a posted budget as
	it was: a change cancels it and posts another, so what was agreed before can still be looked up."""
	guard()
	frappe.has_permission("Budget", "create", throw=True)
	company, year = one_company(company), one_year(year)
	# one at a time, so that two people cannot both set the first budget of an account
	frappe.db.get_value("Company", company, "name", for_update=True)
	row = one_account(account, company)
	if row.is_group or row.root_type != "Expense":
		frappe.throw(_("{0} is not an expense account.").format(row.name))
	amount = flt(amount, 2)
	if amount < 0:
		frappe.throw(_("A budget cannot be below zero."))
	if action not in ACTIONS:
		frappe.throw(_("Say what happens when it is passed."))
	if budget:
		old = frappe.get_doc("Budget", budget, for_update=True)
		if old.company != company or old.fiscal_year != year.name or old.docstatus != 1 or row.name not in [a.account for a in old.accounts]:
			frappe.throw(_("Somebody else changed this budget after you opened it. Open the page again."))
		project = one_project(old.project, company)
		old.check_permission("cancel")
		old.cancel()
		rest = [a for a in old.accounts if a.account != row.name]
		if rest:  # made in ERPNext with several accounts: the others stay as they were
			kept = frappe.copy_doc(old)
			kept.docstatus, kept.amended_from, kept.accounts = 0, old.name, []
			for a in rest:
				kept.append("accounts", {"account": a.account, "budget_amount": a.budget_amount})
			kept.insert()
			kept.submit()
		if not amount:
			return {"budget": None}
		doc = frappe.copy_doc(old)
		doc.docstatus, doc.amended_from, doc.accounts = 0, None if rest else old.name, []
	else:
		if not amount:
			frappe.throw(_("Enter the amount."))
		project = one_project(project, company)
		doc = frappe.new_doc("Budget")
		doc.update({
			"company": company, "fiscal_year": year.name, "budget_against": "Project" if project else "Cost Center",
			"project": project, "cost_center": None if project else top_centre(company),
		})
		same = {"company": company, "fiscal_year": year.name, "docstatus": ["<", 2],
			**({"project": project} if project else {"cost_center": doc.cost_center})}
		there = frappe.get_all("Budget", filters=[["Budget", k, *(v if isinstance(v, list) else ["=", v])] for k, v in same.items()]
			+ [["Budget Account", "account", "=", row.name]], pluck="name")
		if there:
			frappe.throw(_("{0} already has a budget for {1}. Change that one instead.").format(row.account_name, year.name))
	doc.update({"applicable_on_booking_actual_expenses": 1, "action_if_annual_budget_exceeded": "Warn",
		"primeos_limit": int(action == "Stop"),
		"action_if_accumulated_monthly_budget_exceeded": "Ignore" if not doc.monthly_distribution
			else doc.action_if_accumulated_monthly_budget_exceeded})
	doc.append("accounts", {"account": row.name, "budget_amount": amount})
	doc.insert()
	doc.submit()
	return {"budget": doc.name}


# ---- when something is posted ---------------------------------------------------------------


class OverLimit(BudgetError):
	pass


def _quiet():
	"""ERPNext's own words about a budget are long and come first: ours say the same in one line."""
	frappe.local.message_log = [m for m in frappe.local.message_log if m.get("title") != _("Budget Exceeded")]


def check_limit(doc, method=None):
	"""GL Entry, on_submit: whatever is being posted, from any screen, may not go past a budget set as a
	limit. ERPNext's own "Stop" adds up only the branch the line is for, and also refuses an entry
	that takes a cost back; so a limit is kept here, and ERPNext is left to warn."""
	if doc.is_cancelled or doc.flags.from_repost or doc.voucher_type == "Period Closing Voucher" or flt(doc.debit) <= flt(doc.credit):
		return
	if frappe.get_cached_value("Account", doc.account, "root_type") != "Expense" or not frappe.db.exists(
		"Budget", {"company": doc.company, "docstatus": 1, "primeos_limit": 1}
	):
		return
	year = year_of(doc.posting_date, doc.company)
	if not year:
		return
	# two people posting at once take turns, and the second one counts what the first one posted
	frappe.db.sql("select name from `tabBudget` where company = %s and fiscal_year = %s and primeos_limit = 1 and docstatus = 1 for update",
		(doc.company, year.name))
	for r in budget_rows(doc.company, year, [doc.account], limits=True, fresh=True):
		centres = r.cost_center and centres_under(r.cost_center, doc.company)
		if r.left >= 0 or (r.project and r.project != doc.project) or (centres and doc.cost_center not in centres):
			continue
		_quiet()
		money = lambda v: fmt_money(v, currency=currency_of(doc.company))  # noqa: E731
		frappe.throw(
			_("{0} has a limit of {1} for {2}, and this would take it to {3}. Someone with full access to Accounts can raise it, under Budgets.")
			.format(f"{r.account_name} ({r.on})" if r.on else r.account_name, money(r.amount), year.name, money(r.spent)),
			OverLimit, title=_("Over the limit"),
		)


def post(doc, action="submit"):
	"""Post a document, or cancel it. A budget made in ERPNext itself, with its own "Stop", answers in
	ERPNext's words: said here in ours."""
	try:
		getattr(doc, action)()
	except OverLimit:
		raise
	except BudgetError:
		_quiet()
		frappe.throw(_("A budget set in ERPNext does not let this through. Someone with full access to Accounts can change it, under Budgets."), BudgetError)
	return over(doc) if action == "submit" else []


def over(doc):
	"""The budgets that a journal entry just posted has gone past, in words."""
	accounts = {r.account for r in doc.get("accounts") or [] if r.get("account") and flt(r.debit) > flt(r.credit)}
	year = accounts and frappe.db.exists("Budget", {"company": doc.company, "docstatus": 1}) and year_of(doc.posting_date, doc.company)
	if not year:
		return []
	projects = {r.get("project") for r in doc.accounts}
	money = lambda v: fmt_money(v, currency=currency_of(doc.company))  # noqa: E731
	return [
		_("{0} is over its budget for {1}: {2} spent of {3}.").format(
			f"{r.account_name} ({r.on})" if r.on else r.account_name, year.name, money(r.spent), money(r.amount))
		for r in budget_rows(doc.company, year, accounts) if r.left < 0 and (not r.project or r.project in projects)
	]


def passed(names):
	"""How many budgets of these companies have been passed this year, for the front page."""
	total = 0
	for c in names:
		year = frappe.db.exists("Budget", {"company": c, "docstatus": 1}) and year_of(nowdate(), c)
		total += sum(r.left < 0 for r in budget_rows(c, year)) if year else 0
	return total
