# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""The Management Panel: every department's dated work on one screen, and a word to the person
responsible when something is missed.

Each check below reads records the business already keeps and sorts them by one date into

- coming up: its day is near,
- waiting: somebody has to do something now,
- missed: the day has passed, or it has waited longer than the check allows.

These are plain rules, run by the scheduler every hour. No AI model is asked anything. The number of
days in each check is a starting point, not a policy anybody at the business set: a System Manager
changes it, or switches a check off, on the panel itself (Watch Settings keeps what was changed).

When a record is missed, the person responsible is told once in the bell (a Notification Log). If it
is still missed some days later (two unless changed), their manager is told once too. Watch Alert
remembers who was told; the memory goes when the record is no longer missed, so a later miss is told
again. Somebody with more than a few new misses in one check gets one notice that counts them.
Sample records are shown on the panel with their label and nobody is ever told about them, and nobody
is told about a record they may not open.

Overdue instalments and overdue construction stages are told by the daily alerts that were here
before (primeos/automation.py); the panel shows them and leaves the telling there.

A person sees on the panel only what they may read anyway: each check goes through the doctype's own
permissions and the person's companies."""

from urllib.parse import urlencode

import frappe
from frappe import _
from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
from frappe.utils import add_days, cint, cstr, date_diff, flt, fmt_money, get_datetime, getdate, now_datetime, nowdate
from frappe.utils.user import get_users_with_role

from primeos import plans
from primeos.accounts_desk import access as accounts_access
from primeos.demo import names as demo_names
from primeos.prime_os import reminders
from primeos.prime_os.access import allowed_companies, company_filters, company_scope
from primeos.prime_os.collections_report import _all_installment_rows
from primeos.prime_os.payment_plan_utils import TOLERANCE, money
from primeos.property import hidden

SOON, WAITING, MISSED = "soon", "waiting", "missed"
ORDER = {MISSED: 0, WAITING: 1, SOON: 2}
MOST = 500  # records of one check read for the panel
TELL = 10_000  # and for telling people, so that a long list never hides a new miss
FEW = 3  # more new misses than this in one check come as one notice
SHOWN = 5  # on the panel, under each check
LISTED = 200  # when a check is opened
MINE = 12
MAX_DAYS = 365
ENDED = 30  # days a contract that has ended stays on the panel
TOP = ["Super Admin"]  # told when there is no manager left to tell
ESCALATE = 2  # days before a manager is told, until the business sets its own

DEPARTMENTS = [
	{"key": "sales", "name": "Sales", "icon": "lucide-square-kanban"},
	{"key": "collections", "name": "Collections", "icon": "lucide-wallet"},
	{"key": "construction", "name": "Construction", "icon": "lucide-hammer"},
	{"key": "procurement", "name": "Procurement", "icon": "lucide-truck"},
	{"key": "accounts", "name": "Accounts", "icon": "lucide-calculator"},
	{"key": "legal", "name": "Legal", "icon": "lucide-scale"},
	{"key": "care", "name": "Customer care", "icon": "lucide-headset"},
	{"key": "people", "name": "People", "icon": "lucide-users-round"},
]

LEAD = ("Lead", "lead_name")
HOME = ("Property Unit", "unit_code")
CUSTOMER = ("Customer", "customer_name")
PROJECT = ("Project", "project_name")
SALES = ["Sales Manager"]
FINANCE = ["Finance Officer", "Finance Manager", "Accounts Manager"]
BOOKS = [*FINANCE, "Accounts User"]


def _day(value):
	return frappe.utils.formatdate(getdate(value), "d MMM yyyy") if value else ""


def _time(value):
	return frappe.utils.format_datetime(value, "d MMM yyyy, HH:mm") if value else ""


def _left_as_draft(key, doctype, section, title, what, missed, name, amount):
	"""A document of the books somebody began and nobody posted: the ledger does not have it."""
	return {
		"key": key, "dept": "accounts", "route": f"accounts/{section}", "doctype": doctype, "title": title, "what": what, "missed": missed,
		"filters": {"docstatus": 0}, "fields": [name, amount, "posting_date"], "links": {}, "date": "creation", "kind": "since", "days": 3,
		"label": lambda r: (r.get(name) or r.name, _("{0}, {1}").format(r.name, money(r.get(amount), r.company))),
		"who": [("owner", None)], "roles": BOOKS, "managers": FINANCE,
	}


# kind "since": it waits from its date, and is missed after `days`.
# kind "due": it is coming up `ahead` days before its date, waits `days` after it, then is missed.
RULES = [
	{
		"key": "visit_requests", "dept": "sales", "route": "sales-pipeline", "doctype": "Site Visit",
		"title": "Visit requests to confirm",
		"what": "A buyer asked for a visit on their page, on a project's public page or from a QR code. Confirm it with them.",
		"missed": "A visit request is still not confirmed",
		"filters": {"status": "Requested"}, "fields": ["lead", "property_unit", "project", "scheduled_on", "conducted_by", "is_sample_data"],
		"links": {"lead": LEAD, "property_unit": HOME, "project": PROJECT}, "date": "requested_on", "kind": "since", "days": 1,
		# asked for a day that has come already
		"late": lambda r, now: bool(r.scheduled_on) and get_datetime(r.scheduled_on) < now,
		"label": lambda r: (r.lead_label, _("{0}, asked for {1}").format(r.property_unit_label or r.project_label, _time(r.scheduled_on))),
		"who": [("agent", "conducted_by"), ("lead_owner", "lead")], "roles": SALES, "managers": SALES,
	},
	{
		"key": "hold_requests", "dept": "sales", "route": "sales-pipeline?tab=holds", "doctype": "Hold Request",
		"title": "Homes buyers ask us to hold",
		"what": "A buyer asked on their page for a home to be held. Hold it for them, or tell them why not.",
		"missed": "A buyer still waits for an answer about holding a home",
		"filters": {"status": "Waiting"}, "fields": ["lead", "buyer_name", "property_unit", "asked_on", "is_sample_data"],
		"links": {"property_unit": HOME}, "date": "asked_on", "kind": "since", "days": 1,
		"label": lambda r: (r.buyer_name, _("Home {0}").format(r.property_unit_label)),
		"who": [("lead_owner", "lead")], "roles": SALES, "managers": SALES,
	},
	{
		"key": "offer_questions", "dept": "sales", "route": "sales-pipeline?tab=offers", "doctype": "Home Offer",
		"title": "Questions about an offer",
		"what": "A buyer asked something about the offer you sent. Answer on their page, or call them.",
		"missed": "A buyer still waits for an answer about their offer",
		"filters": {"waiting": 1}, "fields": ["lead", "buyer_name", "property_unit", "asked_on"],
		"links": {"property_unit": HOME}, "date": "asked_on", "kind": "since", "days": 1,
		"label": lambda r: (r.buyer_name, _("Home {0}").format(r.property_unit_label)),
		"who": [("lead_owner", "lead")], "roles": SALES, "managers": SALES,
	},
	{
		"key": "visit_outcomes", "dept": "sales", "route": "sales-pipeline", "doctype": "Site Visit",
		"title": "Visits and their outcome",
		"what": "Visits in the next days, and visits that took place with no outcome written down.",
		"missed": "A visit has no outcome written down",
		"filters": {"status": "Scheduled"}, "fields": ["lead", "property_unit", "project", "scheduled_on", "conducted_by", "is_sample_data"],
		"links": {"lead": LEAD, "property_unit": HOME, "project": PROJECT}, "date": "scheduled_on", "kind": "due", "ahead": 2, "days": 1,
		"label": lambda r: (r.lead_label, _("{0}, {1}").format(r.property_unit_label or r.project_label, _time(r.scheduled_on))),
		"who": [("agent", "conducted_by"), ("lead_owner", "lead")], "roles": SALES, "managers": SALES,
	},
	{
		"key": "new_leads", "dept": "sales", "route": "crm", "doctype": "Lead",
		"title": "New enquiries to follow up",
		"what": "Enquiries that are still new: nobody has moved them on since they came in.",
		"missed": "A new enquiry has had no follow-up",
		"filters": {"status": ["in", ["Lead", "Open"]]}, "drop": "_met_leads", "fields": ["lead_name", "lead_owner", "prime_project"],
		"links": {"prime_project": PROJECT}, "date": "creation", "kind": "since", "days": 2,
		"label": lambda r: (r.lead_name, r.prime_project_label),
		"who": [("user", "lead_owner")], "roles": SALES, "managers": SALES,
	},
	{
		"key": "follow_ups", "dept": "sales", "route": "meetings", "doctype": "Meeting Follow-up",
		"title": "Follow-ups after a meeting",
		"what": "Thank-yous, written answers, calls and next steps promised to buyers after a meeting.",
		"missed": "A follow-up after a meeting was missed",
		"filters": {"status": "Open"}, "fields": ["lead", "buyer_name", "kind", "about", "salesperson", "due_on"],
		# on its day it is for doing, not only coming up
		"links": {}, "date": "due_on", "kind": "due", "ahead": 1, "days": 0, "on_the_day": WAITING,
		"label": lambda r: (r.buyer_name, r.about if r.kind == "Next step" else _(r.kind)),
		"who": [("user", "salesperson")], "roles": SALES, "managers": SALES,
	},
	{
		"key": "open_meetings", "dept": "sales", "route": "meetings", "doctype": "Client Meeting",
		"title": "Meetings not finished",
		"what": "Meetings begun with the meeting guide and never finished. Follow-ups are only made when a meeting is finished.",
		"missed": "A meeting was not finished in the guide",
		"filters": {"finished": 0, "left_off": 0}, "fields": ["buyer_name", "project", "salesperson", "held_on"],
		"links": {"project": PROJECT}, "date": "held_on", "kind": "since", "days": 1,
		"label": lambda r: (r.buyer_name, r.project_label), "who": [("user", "salesperson")], "roles": SALES, "managers": SALES,
	},
	{
		"key": "discounts", "dept": "sales", "route": "sales-pipeline", "doctype": "Property Quotation",
		"title": "Discounts waiting for a decision",
		"what": "A salesperson asked for a discount. The buyer waits until it is approved or refused.",
		"missed": "A discount is still waiting for a decision",
		"filters": {"discount_status": "Pending Approval", "status": ["not in", ["Rejected", "Expired"]]}, "fields": ["property_unit", "discount_amount", "modified"],
		"links": {"property_unit": HOME}, "date": "modified", "kind": "since", "days": 2,
		"label": lambda r: (r.property_unit_label, _("Discount asked: {0}").format(money(r.discount_amount, r.company))),
		"who": [], "roles": SALES, "managers": TOP,
	},
	{
		"key": "quotations", "dept": "sales", "route": "sales-pipeline", "doctype": "Property Quotation",
		"title": "Quotations running out",
		"what": "Quotations not yet accepted, by their last day.",
		"missed": "A quotation has run out without an answer",
		"filters": {"status": ["in", ["Draft", "Sent"]], "valid_till": ["is", "set"]},
		"drop": "_sold_quotations", "fields": ["property_unit", "customer", "lead", "valid_till"],
		"links": {"property_unit": HOME, "customer": CUSTOMER, "lead": LEAD}, "date": "valid_till", "kind": "due", "ahead": 3, "days": 0,
		"label": lambda r: (r.property_unit_label, r.customer_label or r.lead_label),
		"who": [("owner", None)], "roles": SALES, "managers": SALES,
	},
	{
		"key": "reservations", "dept": "sales", "route": "sales-pipeline", "doctype": "Reservation",
		"title": "Reservations about to lapse",
		"what": "Homes held for a buyer, by the last day of the hold.",
		"missed": "A reservation has passed its last day",
		"filters": {"status": "Active", "expiry_date": ["is", "set"]}, "fields": ["property_unit", "customer", "sales_agent", "expiry_date"],
		"links": {"property_unit": HOME, "customer": CUSTOMER}, "date": "expiry_date", "kind": "due", "ahead": 3,
		# the daily job lets a lapsed hold go first; what is left has an agreement drawn up on it
		"days": 1,
		"label": lambda r: (r.property_unit_label, r.customer_label),
		"who": [("agent", "sales_agent")], "roles": SALES, "managers": SALES,
	},
	{
		"key": "instalments", "dept": "collections", "route": "collections?tab=reminders", "doctype": "Sale Payment Plan",
		"title": "Instalments from buyers",
		"what": "Instalments due in the next week, and those whose day has passed with money still owed.",
		"rows": "_instalments", "date": "due_date", "kind": "due", "ahead": 7, "days": 0, "told": "daily",
		"label": lambda r: (
			r.customer_label, _("{0}, instalment {1}: {2} owed").format(r.property_unit_label, r.installment_no, money(flt(r.amount) - flt(r.paid_amount), r.company))
		),
		"links": {"customer": CUSTOMER, "property_unit": HOME}, "who": [], "roles": FINANCE, "managers": TOP,
	},
	{
		"key": "promises", "dept": "collections", "route": "collections?tab=reminders", "doctype": "Sale Payment Plan",
		"title": "Promises to pay",
		"what": "Buyers who gave a day to pay by, and those whose day has passed with the money still owed.",
		"missed": "A buyer has not paid on the day they promised",
		"rows": "_promises", "date": "promised_on", "kind": "due", "ahead": 2, "days": 0, "on_the_day": WAITING,
		"label": lambda r: (r.customer_label, _("{0}: {1} owed").format(r.property_unit_label, money(r.owed, r.company))),
		"links": {"customer": CUSTOMER, "property_unit": HOME}, "who": [("owner", None)], "roles": FINANCE, "managers": FINANCE,
	},
	{
		"key": "milestones", "dept": "construction", "route": "construction", "doctype": "Construction Milestone",
		"title": "Construction stages",
		"what": "Stages to finish in the next two weeks, and stages past their target date.",
		"filters": {"status": ["!=", "Completed"], "target_date": ["is", "set"]}, "fields": ["milestone_name", "project", "target_date", "is_sample_data"],
		"links": {"project": PROJECT}, "date": "target_date", "kind": "due", "ahead": 14, "days": 0, "told": "daily",
		"label": lambda r: (r.milestone_name, r.project_label), "who": [], "roles": ["Project Manager"], "managers": TOP,
	},
	{
		"key": "deliveries", "dept": "procurement", "route": "procurement", "doctype": "Purchase Order",
		"title": "Deliveries from suppliers",
		"what": "Orders to be delivered in the next days, and orders past their delivery date.",
		"missed": "A delivery is late",
		"filters": {"docstatus": 1, "status": ["in", ["To Receive and Bill", "To Receive"]], "schedule_date": ["is", "set"]},
		"fields": ["supplier_name", "schedule_date"], "links": {}, "date": "schedule_date", "kind": "due", "ahead": 3, "days": 0,
		"label": lambda r: (r.supplier_name, r.name),
		"who": [("owner", None)], "roles": ["Procurement Officer", "Purchase Manager"], "managers": ["Purchase Manager"],
	},
	{
		"key": "bills", "dept": "accounts", "route": "accounts", "doctype": "Purchase Invoice",
		"title": "Supplier bills to pay",
		"what": "Bills due in the next week, and bills past their due date.",
		"missed": "A supplier bill is past its due date",
		"filters": {"docstatus": 1, "outstanding_amount": [">", 0], "due_date": ["is", "set"]},
		"fields": ["supplier_name", "due_date", "outstanding_amount"], "links": {}, "date": "due_date", "kind": "due", "ahead": 7, "days": 0,
		"label": lambda r: (r.supplier_name, _("{0} to pay").format(money(r.outstanding_amount, r.company))),
		"who": [], "roles": BOOKS, "managers": TOP,
	},
	{
		"key": "invoices", "dept": "accounts", "route": "accounts/customer-ageing", "doctype": "Sales Invoice",
		"title": "Invoices customers have not paid",
		"what": "Invoices due in the next week, and invoices past their due date with money still owed.",
		"missed": "A customer's invoice is past its due date",
		"filters": {"docstatus": 1, "outstanding_amount": [">", 0], "due_date": ["is", "set"]},
		"fields": ["customer_name", "due_date", "outstanding_amount"], "links": {}, "date": "due_date", "kind": "due", "ahead": 7, "days": 0,
		"label": lambda r: (r.customer_name, _("{0}, {1} owed").format(r.name, money(r.outstanding_amount, r.company))),
		"who": [], "roles": BOOKS, "managers": TOP,
	},
	{
		"key": "bank_lines", "dept": "accounts", "route": "accounts/bank-reconciliation", "doctype": "Bank Transaction",
		"title": "Bank lines not matched",
		"what": "Lines of a bank statement that no payment or entry in the books explains yet.",
		"missed": "A bank line is still not matched",
		"filters": {"docstatus": 1, "unallocated_amount": [">", 0]},
		"fields": ["bank_account", "description", "unallocated_amount", "currency"], "links": {}, "date": "date", "kind": "since", "days": 7,
		"label": lambda r: (
			cstr(r.description)[:80] or r.bank_account, _("{0}, {1} to match").format(r.bank_account, fmt_money(flt(r.unallocated_amount), currency=r.currency))
		),
		"who": [], "roles": BOOKS, "managers": FINANCE,
	},
	_left_as_draft(
		"draft_payments", "Payment Entry", "payments?status=Draft", "Payments not posted",
		"Payments begun and left as drafts. The ledger does not have them.", "A payment is still not posted", "party_name", "base_paid_amount",
	),
	_left_as_draft(
		"draft_entries", "Journal Entry", "journal-entries?status=Draft", "Journal entries not posted",
		"Journal entries begun and left as drafts. The ledger does not have them.", "A journal entry is still not posted", "title", "total_debit",
	),
	_left_as_draft(
		"draft_bills", "Purchase Invoice", "health-check", "Supplier bills not posted",
		"Bills written down and left as drafts. What is owed to suppliers is understated until they are posted.",
		"A supplier bill is still not posted", "supplier_name", "base_grand_total",
	),
	_left_as_draft(
		"draft_invoices", "Sales Invoice", "health-check", "Customer invoices not posted",
		"Invoices begun and left as drafts. The customer owes nothing in the books until they are posted.",
		"A customer's invoice is still not posted", "customer_name", "base_grand_total",
	),
	{
		"key": "contracts", "dept": "legal", "route": "legal", "doctype": "Contract",
		"title": "Contracts coming to an end",
		"what": "Signed contracts that end in the next 30 days, to renew or let go, and those that ended in the last 30.",
		"missed": "A contract has ended",
		# ERPNext marks a contract Inactive the night it ends: it is shown for a month after that
		"filters": lambda: {"docstatus": 1, "is_signed": 1, "end_date": [">=", add_days(nowdate(), -ENDED)]}, "fields": ["party_name", "party_type", "end_date"],
		"links": {}, "date": "end_date", "kind": "due", "ahead": 30, "days": 0,
		"label": lambda r: (r.party_name, _(r.party_type)), "who": [], "roles": ["Legal Officer"], "managers": TOP,
	},
	{
		"key": "issues", "dept": "care", "route": "customer-service", "doctype": "Issue",
		"title": "Customers' issues not answered",
		"what": "Issues customers raised that are still open.",
		"missed": "A customer's issue is still open",
		"filters": {"status": "Open"}, "fields": ["subject", "customer", "opening_date"],
		"links": {"customer": CUSTOMER}, "date": "opening_date", "kind": "since", "days": 3,
		"label": lambda r: (r.subject, r.customer_label), "who": [], "roles": ["Customer Service Officer"], "managers": TOP,
	},
	{
		"key": "handovers", "dept": "care", "route": "handover", "doctype": "Property Handover",
		"title": "Handovers of homes",
		"what": "Homes to hand over in the next week, and handovers past their date.",
		"missed": "A handover has passed its date",
		"filters": {"status": ["not in", ["Handed Over", "On Hold"]], "scheduled_date": ["is", "set"]},
		"fields": ["property_unit", "customer", "scheduled_date"], "links": {"property_unit": HOME, "customer": CUSTOMER},
		"date": "scheduled_date", "kind": "due", "ahead": 7, "days": 0,
		"label": lambda r: (r.property_unit_label, r.customer_label), "who": [], "roles": ["Customer Service Officer"], "managers": TOP,
	},
	{
		"key": "leave", "dept": "people", "route": "leave", "doctype": "Leave Application",
		"title": "Leave requests to answer",
		"what": "Staff asked for leave and wait for a yes or a no.",
		"missed": "A leave request is still waiting",
		"filters": {"status": "Open", "docstatus": 0}, "fields": ["employee_name", "leave_approver", "from_date"],
		"links": {}, "date": "creation", "kind": "since", "days": 2,
		"label": lambda r: (r.employee_name, _("From {0}").format(_day(r.from_date))),
		"who": [("user", "leave_approver")], "roles": ["HR Manager"], "managers": ["HR Manager"],
	},
]
BY_KEY = {rule["key"]: rule for rule in RULES}
# where the bell takes a person for a record of each kind
ROUTES = {
	# several checks may read one kind of record: the first one names its screen
	**{rule["doctype"]: rule["route"] for rule in reversed(RULES)},
	# the morning notice (morning.py) is about the person's own day
	"User": "workspace",
	"Payment Plan Installment Row": "collections?tab=reminders", "Sale Payment Plan": "collections?tab=reminders",
}


# ---- what is set ---------------------------------------------------------------------------------

def _doc():
	"""The settings, with the days before a manager is told at their starting value until somebody sets
	them: the hourly check writes its time here first, and after that an unset number reads as 0."""
	doc = frappe.get_doc("Watch Settings")
	if not frappe.db.sql("select 1 from `tabSingles` where doctype = 'Watch Settings' and field = 'escalate_after'"):
		doc.escalate_after = ESCALATE
	return doc


def _settings():
	doc = _doc()
	return frappe._dict(
		quiet=bool(cint(doc.quiet)), escalate_after=cint(doc.escalate_after), last_run=doc.last_run,
		rules={row.rule: row for row in doc.rules},
	)


def _days(rule, settings):
	row = settings.rules.get(rule["key"])
	return cint(row.days) if row else rule["days"]


def _off(rule, settings):
	row = settings.rules.get(rule["key"])
	return bool(row and cint(row.off))


def _there(rule):
	"""The business has this kind of record at all: its plan includes it and its app is installed."""
	return (
		plans.open_doctype(rule["doctype"]) and rule["route"].split("?")[0].split("/")[0] not in plans.closed()["routes"]
		and frappe.db.table_exists(rule["doctype"])
	)


def _route(route):
	"""The screen a person deals with it on. The Accounts department is not open to everybody who may
	read a bill; Finance is."""
	if (route or "").split("/")[0] == "accounts" and not (accounts_access.is_on() and accounts_access.has_access()):
		return "finance"
	return route


def _to(route, company, day):
	"""The screen, opened where the record is. A screen of the Accounts department shows one company and
	some days: without them, last month's draft of another company would not be in sight."""
	if not route.startswith("accounts/"):
		return route
	more = {"company": company, **({"from": cstr(getdate(day).replace(day=1))} if day else {})}
	return route + ("&" if "?" in route else "?") + urlencode({k: v for k, v in more.items() if v})


# ---- reading one check ---------------------------------------------------------------------------

def state(kind, when, days, ahead=0, today=None):
	"""(state, days late). A day ahead counts as negative days late; None when it is not yet near."""
	if not when:
		return None, 0
	late = date_diff(today or nowdate(), getdate(when))
	if kind == "since":
		return (MISSED if late > days else WAITING), late
	if late <= 0:
		return (SOON if -late <= ahead else None), late
	return (MISSED if late > days else WAITING), late


def _instalments(scope, fetch):
	"""Instalments with money still owed, as rows like any other check's."""
	return [
		frappe._dict(row, name=row.row_name, owner=None)
		for row in _all_installment_rows(scope)
		if row.due_date and flt(row.paid_amount) < flt(row.amount) - TOLERANCE
	]


def _promises(scope, fetch):
	return reminders.promises(scope)


def _sold_quotations(names):
	"""Quotations that led to a reservation: they were answered, whatever they still say."""
	return set(frappe.get_all(
		"Reservation", filters={"quotation": ["in", names], "status": ["in", ["Active", "Converted"]]}, pluck="quotation",
	)) if names else set()


def _met_leads(names):
	"""Leads somebody has sat down with: what follows a meeting has its own check."""
	return set(frappe.get_all("Client Meeting", filters={"lead": ["in", names], "finished": 1}, pluck="lead")) if names else set()


def _labels(rule, rows):
	"""The names people know records by: a home's code, a customer's name."""
	for field, (doctype, shown) in rule["links"].items():
		ids = {row.get(field) for row in rows if row.get(field)}
		known = dict(frappe.get_all(doctype, filters={"name": ["in", list(ids)]}, fields=["name", shown], as_list=True)) if ids else {}
		for row in rows:
			row[f"{field}_label"] = known.get(row.get(field)) or row.get(field) or ""


def _found(rule, scope, fetch, settings, today=None, most=MOST):
	"""The records of one check that are coming up, waiting or missed, the most pressing first."""
	if rule.get("rows"):
		rows = globals()[rule["rows"]](scope, fetch)
		sample = demo_names("Sale Payment Plan")
		for row in rows:
			row.sample = row.plan in sample
	else:
		filters = rule["filters"]() if callable(rule["filters"]) else rule["filters"]
		rows = fetch(
			rule["doctype"], filters=hidden.not_hidden(rule["doctype"], {**filters, **company_filters(scope)}) if rule["doctype"] in hidden.IN_PROJECT else {**filters, **company_filters(scope)},
			fields=list(dict.fromkeys(["name", "owner", "company", "creation", rule["date"], *rule["fields"]])),
			order_by=f"`{rule['date']}` asc", limit_page_length=most,
		)
		sample = demo_names(rule["doctype"])
		for row in rows:
			row.sample = row.name in sample or bool(row.get("is_sample_data"))
			# a visit asked for before that date was kept
			row[rule["date"]] = row.get(rule["date"]) or row.creation
		if rule.get("drop"):
			gone = globals()[rule["drop"]]([row.name for row in rows])
			rows = [row for row in rows if row.name not in gone]
	days, now = _days(rule, settings), now_datetime()
	kept = []
	for row in rows:
		row.state, row.late = state(rule["kind"], row.get(rule["date"]), days, rule.get("ahead", 0), today)
		if row.state == WAITING and rule.get("late") and rule["late"](row, now):
			row.state = MISSED
		if row.state == SOON and not row.late and rule.get("on_the_day"):
			row.state = rule["on_the_day"]
		if row.state:
			kept.append(row)
	_labels(rule, kept)
	kept.sort(key=lambda r: (ORDER[r.state], -r.late if r.state != SOON else -r.late))
	return kept


def _person(kind, value, row, known):
	if kind == "owner":
		return row.owner
	if not value:
		return None
	if kind == "user":
		return value
	key = (kind, value)
	if key not in known:
		known[key] = (
			frappe.db.get_value("Sales Agent", value, "user") if kind == "agent" else frappe.db.get_value("Lead", value, "lead_owner")
		)
	return known[key]


def _people(rule, row, known):
	"""Whose job the record is, by name: the first of the rule's people that the record has."""
	for kind, field in rule["who"]:
		user = _person(kind, row.get(field) if field else None, row, known)
		if user and _may(rule, row, user, known):
			return [user]
	return []


def _once(known, key, read):
	if key not in known:
		known[key] = read()
	return known[key]


def _may(rule, row, user, known):
	"""May this person open the record: they are still here, it is of a company of theirs (one of no
	company is for those who see every company), and their roles let them read it."""
	if user in ("Administrator", "Guest") or not _once(known, ("enabled", user), lambda: frappe.db.get_value("User", user, "enabled")):
		return False
	theirs = _once(known, ("companies", user), lambda: allowed_companies(user))
	if theirs is not None and row.company not in theirs:
		return False
	return bool(frappe.has_permission(rule["doctype"], "read", doc=row.plan if rule.get("rows") else row.name, user=user))


def _holders(roles, rule, row, known):
	"""Those who hold one of the roles and may open the record."""
	users = set()
	for role in roles:
		users.update(_once(known, ("role", role), lambda role=role: get_users_with_role(role)))
	return sorted(u for u in users if _may(rule, row, u, known))


def _item(rule, row, mine):
	title, detail = rule["label"](row)
	return {
		"name": row.name, "title": cstr(title) or row.name, "detail": cstr(detail), "when": cstr(getdate(row.get(rule["date"]))),
		"late": row.late, "state": row.state, "kind": rule["kind"], "mine": mine, "sample": bool(row.sample), "route": _to(_route(rule["route"]), row.company, row.get("posting_date") or row.get(rule["date"])), "rule": rule["key"],
		"check": rule["title"],
	}


def _told(rule, days, settings):
	"""In words: when it counts as missed and who hears of it."""
	if rule["kind"] == "since":
		limit = _("Missed after waiting {0} days.").format(days) if days != 1 else _("Missed after waiting one day.")
	else:
		limit = (
			_("Missed the day after its date.") if not days
			else _("Missed one day after its date.") if days == 1
			else _("Missed {0} days after its date.").format(days)
		)
	if rule.get("told") == "daily":
		return limit + " " + _("Those who hold the role are told once, by the daily check.")
	if settings.quiet:
		return limit + " " + _("Nobody is told: telling is switched off.")
	later = settings.escalate_after
	return limit + " " + (
		_("The person responsible is told, and their manager {0} days later if it is still missed.").format(later)
		if later else _("The person responsible and their manager are told.")
	)


def _mine(rule, row, known, roles):
	people = _people(rule, row, known)
	return frappe.session.user in people if people else bool(roles & set(rule["roles"]))


# ---- the panel -----------------------------------------------------------------------------------

@frappe.whitelist()
def panel(company=None):
	"""Every check the person may see, by department, with what waits for the person themselves."""
	return look(company)


def look(company=None, shown_elsewhere=None):
	"""`shown_elsewhere(item)`: what the screen shows in another place is left out of the person's own."""
	scope = company_scope(company)
	settings = _settings()
	roles, known = set(frappe.get_roles()), {}
	departments = {d["key"]: {**d, "rules": [], "soon": 0, "waiting": 0, "missed": 0} for d in DEPARTMENTS}
	mine, off, failed = [], [], []
	for rule in RULES:
		if not _there(rule) or not frappe.has_permission(rule["doctype"], "read"):
			continue
		if _off(rule, settings):
			off.append({"key": rule["key"], "title": _(rule["title"])})
			continue
		try:
			rows = _found(rule, scope, frappe.get_list, settings)
		except Exception:
			# one check that cannot be read does not take the others with it
			frappe.log_error(title=f"Management Panel: {rule['key']} could not be read")
			failed.append(_(rule["title"]))
			continue
		counts = {SOON: 0, WAITING: 0, MISSED: 0}
		items = []
		for row in rows:
			counts[row.state] += 1
			own = row.state != SOON and _mine(rule, row, known, roles)
			if len(items) < SHOWN or own:
				item = _item(rule, row, own)
				if len(items) < SHOWN:
					items.append(item)
				if own and not (shown_elsewhere and shown_elsewhere(item)):
					mine.append(item)
		dept = departments[rule["dept"]]
		for key, n in counts.items():
			dept[key] += n
		dept["rules"].append({
			"key": rule["key"], "title": _(rule["title"]), "what": _(rule["what"]), "route": _route(rule["route"]), "kind": rule["kind"], **counts,
			"items": items, "more": len(rows) >= MOST, "told": _told(rule, _days(rule, settings), settings),
		})
	shown = [d for d in departments.values() if d["rules"]]
	mine.sort(key=lambda i: (ORDER[i["state"]], -i["late"]))
	return {
		"departments": shown, "mine": mine[:MINE], "mine_total": len(mine),
		"totals": {key: sum(d[key] for d in shown) for key in (SOON, WAITING, MISSED)},
		"checked": cstr(now_datetime()), "last_run": cstr(settings.last_run or ""), "quiet": settings.quiet,
		"escalate_after": settings.escalate_after, "can_set": "System Manager" in roles,
		"off": off if "System Manager" in roles else [], "failed": failed,
	}


@frappe.whitelist()
def items(rule, company=None):
	"""All the records of one check, for whoever may read them, with how the check is set."""
	spec = BY_KEY.get(rule)
	if not spec or not _there(spec):
		frappe.throw(_("There is no such check."))
	frappe.has_permission(spec["doctype"], "read", throw=True)
	settings = _settings()
	roles, known = set(frappe.get_roles()), {}
	rows = [] if _off(spec, settings) else _found(spec, company_scope(company), frappe.get_list, settings)
	return {
		"key": spec["key"], "title": _(spec["title"]), "what": _(spec["what"]), "route": _route(spec["route"]), "kind": spec["kind"],
		"days": _days(spec, settings), "default_days": spec["days"], "off": _off(spec, settings), "fixed": spec.get("told") == "daily",
		"told": _told(spec, _days(spec, settings), settings),
		"items": [_item(spec, row, row.state != SOON and _mine(spec, row, known, roles)) for row in rows[:LISTED]],
		"total": len(rows), "more": len(rows) >= MOST,
	}


@frappe.whitelist(methods=["POST"])
def set_rule(rule, days=None, off=0):
	"""Change how long a check allows, or switch it off. For a System Manager."""
	frappe.only_for("System Manager")
	spec = BY_KEY.get(rule)
	if not spec:
		frappe.throw(_("There is no such check."))
	days = spec["days"] if days in (None, "") else cint(days)
	if not 0 <= days <= MAX_DAYS:
		frappe.throw(_("Days must be between 0 and {0}.").format(MAX_DAYS))
	if spec.get("told") == "daily":
		# counted as overdue the same way everywhere else in the system
		days = spec["days"]
	doc = _doc()
	row = next((r for r in doc.rules if r.rule == rule), None) or doc.append("rules", {"rule": rule})
	row.days, row.off = days, 1 if cint(off) else 0
	doc.save()
	return {"days": days, "off": bool(row.off)}


@frappe.whitelist(methods=["POST"])
def set_telling(quiet=0, escalate_after=None):
	"""Switch the telling on or off, and set after how many days a manager hears. For a System Manager."""
	frappe.only_for("System Manager")
	doc = _doc()
	doc.quiet = 1 if cint(quiet) else 0
	if escalate_after not in (None, ""):
		if not 0 <= cint(escalate_after) <= MAX_DAYS:
			frappe.throw(_("Days must be between 0 and {0}.").format(MAX_DAYS))
		doc.escalate_after = cint(escalate_after)
	doc.save()
	return {"quiet": bool(doc.quiet), "escalate_after": cint(doc.escalate_after)}


# ---- telling people ------------------------------------------------------------------------------

def notify():
	"""Every hour: tell whoever is responsible for each record that has become missed."""
	settings, known = _settings(), {}
	for rule in RULES:
		# while nobody is to be told, who was told before is kept: they are not told again afterwards
		if rule.get("told") == "daily" or settings.quiet or _off(rule, settings) or not _there(rule):
			continue
		frappe.db.savepoint("watch_rule")
		try:
			_tell_all(rule, settings, known)
		except Exception:
			# the other checks still tell; a check that fails says so in the error log
			frappe.db.rollback(save_point="watch_rule")
			frappe.log_error(title=f"Management Panel: {rule['key']} could not tell anybody")
		if not frappe.flags.in_test:
			frappe.db.commit()
	frappe.db.set_single_value("Watch Settings", "last_run", now_datetime())


def _tell_all(rule, settings, known):
	missed = {
		row.name: row for row in _found(rule, None, frappe.get_all, settings, most=TELL) if row.state == MISSED and not row.sample
	}
	told = {}
	for alert in frappe.get_all("Watch Alert", filters={"rule": rule["key"]}, fields=["name", "reference_name", "level", "told", "creation"]):
		if alert.reference_name in missed:
			told.setdefault(alert.reference_name, {})[alert.level] = alert
		else:
			# done, or no longer missed: a later miss is told afresh
			frappe.delete_doc("Watch Alert", alert.name, ignore_permissions=True, force=True)
	# (level, person) -> the records to tell them of
	news = {}
	for name, row in missed.items():
		for level, users in _to_tell(rule, row, told.get(name, {}), settings, known):
			_remember(rule, row, level, users)
			for user in users:
				news.setdefault((level, user), []).append(row)
	for (level, user), rows in news.items():
		_send(rule, level, user, rows)


def _to_tell(rule, row, before, settings, known):
	"""Who hears of the record now: [(1, those responsible), (2, their managers)], or part of that."""
	out = []
	if 1 not in before:
		users = _people(rule, row, known) or _holders(rule["roles"], rule, row, known)
		out.append((1, users))
		first, since = set(users), 0
	else:
		first, since = set(cstr(before[1].told).split()), date_diff(nowdate(), getdate(before[1].creation))
	if 2 not in before and since >= settings.escalate_after:
		managers = [u for u in _holders(rule["managers"], rule, row, known) if u not in first]
		out.append((2, managers or [u for u in _holders(TOP, rule, row, known) if u not in first]))
	return out


def _send(rule, level, user, rows):
	"""One notice a record, or one that counts them when there are many."""
	def notice(subject, name=None):
		enqueue_create_notification([user], {
			"type": "Alert", "document_type": rule["doctype"], "document_name": name,
			"subject": _("Still not done. {0}").format(subject) if level == 2 else subject,
			"email_content": _("{0} Open the Management Panel to see it with everything else that waits.").format(_(rule["what"])),
		})

	if len(rows) > FEW:
		return notice(_("{0}: {1} records. Open the Management Panel to see them.").format(_(rule["missed"]), len(rows)))
	for row in rows:
		title, detail = rule["label"](row)
		title = cstr(title) or row.name
		notice(f"{_(rule['missed'])}: {title} ({detail})" if detail else f"{_(rule['missed'])}: {title}", row.get("plan") or row.name)


def _remember(rule, row, level, users):
	frappe.get_doc({
		"doctype": "Watch Alert", "rule": rule["key"], "reference_name": row.name, "level": level, "told": "\n".join(users),
	}).insert(ignore_permissions=True)


# ---- the bell ------------------------------------------------------------------------------------

@frappe.whitelist()
def bell():
	"""What the person has been told lately, newest first."""
	user = frappe.session.user
	rows = frappe.get_all(
		"Notification Log", filters={"for_user": user}, fields=["name", "subject", "creation", "read", "document_type", "document_name"],
		order_by="creation desc", limit_page_length=20,
	)
	for row in rows:
		row.subject = frappe.utils.strip_html(cstr(row.subject))
		doctype, name = row.pop("document_type"), row.pop("document_name")
		row.route = _route(ROUTES.get(doctype))
		if name and (row.route or "").startswith("accounts/"):
			at = frappe.db.get_value(doctype, name, ["company", "date" if doctype == "Bank Transaction" else "posting_date"])
			row.route = _to(row.route, *at) if at else row.route
		row.read = bool(row.read)
	return {"unread": frappe.db.count("Notification Log", {"for_user": user, "read": 0}), "rows": rows}


@frappe.whitelist(methods=["POST"])
def seen(name=None):
	"""Mark one notice of the person's own as read, or all of them."""
	filters = {"for_user": frappe.session.user, "read": 0}
	if name:
		filters["name"] = cstr(name)
	for log in frappe.get_all("Notification Log", filters=filters, pluck="name", limit_page_length=500):
		frappe.db.set_value("Notification Log", log, "read", 1, update_modified=False)
	return bell()
