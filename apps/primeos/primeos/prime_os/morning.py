# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""The morning summary on My Workspace (DECISIONS D47): what happened yesterday, what money is due,
what was missed and what waits for the person, in a few plain lines; and one notice in the bell before
work begins.

Every figure is counted from records at the moment it is read, and each line is there only for those
who may read its records, for their own companies. No AI model writes anything. Sample records are
counted on the screen, with a mark, and never in the notice."""

import frappe
from frappe import _
from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
from frappe.utils import add_days, cint, cstr, flt, getdate, nowdate
from frappe.utils.user import get_users_with_role

from primeos import plans
from primeos.demo import names as demo_names
from primeos.prime_os import watch
from primeos.prime_os.access import company_filters, company_scope
from primeos.prime_os.collections_report import _all_installment_rows
from primeos.prime_os.payment_plan_utils import TOLERANCE, money
from primeos.sales_pipeline import assistant, follow_up

# those who lead a department get the summary; everybody sees their own day
LEADERS = {
	"Super Admin", "System Manager", "Group Chief Executive Officer", "Group Chief Financial Officer", "Group Sales Director", "Company Sales Director",
	"Sales Manager", "Finance Manager", "Accounts Manager", "Project Manager",
}
SELLERS = {"Sales Executive", "Sales Manager", "Team Leader"}
ASKED = "primeos_morning_off"
# the sales assistant speaks for these buyer by buyer, for each record it has in its list
WITH_THE_BUYERS = {"visit_requests", "hold_requests", "offer_questions", "new_leads", "follow_ups", "quotations", "reservations"}
SAMPLE_FIELD = {"Site Visit", "Hold Request", "Construction Milestone"}


def _may(doctype):
	return plans.open_doctype(doctype) and frappe.db.table_exists(doctype) and frappe.has_permission(doctype, "read")


# (key, doctype, the day's filters, words for one, words for many, fields of the amount (the first less the others), screen)
def _yesterday(day):
	whole = ["between", [f"{day} 00:00:00", f"{day} 23:59:59"]]
	return (
		("enquiries", "Lead", {"creation": whole}, _("new enquiry"), _("new enquiries"), None, "crm"),
		("contacts", assistant.CONTACT, {"contacted_on": whole, "reached": 1}, _("buyer contacted"), _("buyers contacted"), None, "workspace"),
		("visits", "Site Visit", {"scheduled_on": whole, "status": "Completed"}, _("visit made"), _("visits made"), None, "sales-pipeline"),
		("meetings", "Client Meeting", {"held_on": whole, "left_off": 0}, _("meeting held"), _("meetings held"), None, "meetings"),
		("reserved", "Reservation", {"reserved_on": day, "status": ["!=", "Cancelled"]}, _("home reserved"), _("homes reserved"), None, "sales-pipeline"),
		("sold", "Sales Agreement", {"agreement_date": day, "docstatus": 1}, _("home sold"), _("homes sold"), ("sale_price", "discount_amount"), "sales-pipeline"),
		(
			"received", "Payment Entry", {"posting_date": day, "docstatus": 1, "payment_type": "Receive", "party_type": "Customer"},
			_("payment received"), _("payments received"), ("base_received_amount",), "collections",
		),
		("stages", "Construction Milestone", {"actual_completion_date": day, "status": "Completed"}, _("building stage finished"), _("building stages finished"), None, "construction"),
	)


def _sums(rows):
	"""Amounts are never added across currencies: one total for each currency there is."""
	totals = {}
	for company, amount in rows:
		currency = frappe.get_cached_value("Company", company, "default_currency") if company else None
		if currency and flt(amount):
			at = totals.setdefault(currency, [company, 0])
			at[1] += flt(amount)
	return [money(amount, company) for company, amount in totals.values()]


def _happened(scope, day, real_only):
	lines = []
	for key, doctype, filters, one, many, amount, route in _yesterday(day):
		if not _may(doctype):
			continue
		rows = frappe.get_list(
			doctype, filters={**filters, **company_filters(scope)}, fields=["name", "company", *(amount or ()), *(["is_sample_data"] if doctype in SAMPLE_FIELD else []), *(["about"] if key == "contacts" else [])], limit_page_length=5000,
		)
		sample = (demo_names(doctype) | {r.name for r in rows if r.get("is_sample_data")}) if rows else set()
		if real_only:
			rows = [r for r in rows if r.name not in sample]
		# somebody contacted twice is one buyer
		n = len({r.about for r in rows}) if key == "contacts" else len(rows)
		lines.append({
			"key": key, "n": n, "label": one if n == 1 else many, "amounts": _sums((r.company, flt(r[amount[0]]) - sum(flt(r[f]) for f in amount[1:])) for r in rows) if amount else [],
			"route": route, "sample": any(r.name in sample for r in rows),
		})
	return lines


def _money(scope, real_only):
	"""Instalments that fall due today and in the week, and those that are late. None for those who may
	not read them: "nothing is overdue" is said only to somebody who can know."""
	if not _may("Sale Payment Plan"):
		return None
	today, sample = getdate(nowdate()), demo_names("Sale Payment Plan")
	owed = [
		r for r in _all_installment_rows(scope)
		if r.due_date and flt(r.amount) - flt(r.paid_amount) > TOLERANCE and not (real_only and r.plan in sample)
	]
	week = getdate(add_days(today, 7))
	out = []
	for key, label, wanted in (
		("today", _("due today"), lambda d: d == today), ("week", _("due in the next 7 days"), lambda d: today < d <= week), ("late", _("overdue"), lambda d: d < today),
	):
		rows = [r for r in owed if wanted(getdate(r.due_date))]
		out.append({
			"key": key, "n": len(rows), "label": label, "amounts": _sums((r.company, flt(r.amount) - flt(r.paid_amount)) for r in rows),
			"route": "collections?tab=reminders", "sample": any(r.plan in sample for r in rows),
		})
	return out


def _leads_people(roles):
	return bool(roles & LEADERS)


def _yesterday_and_money(scope, real_only=False):
	return {"happened": _happened(scope, cstr(add_days(nowdate(), -1)), real_only), "money": _money(scope, real_only)}


@frappe.whitelist()
def summary(company=None):
	"""The person's morning: the summary for those who lead, and what waits for them."""
	roles = set(frappe.get_roles())
	scope, leader = company_scope(company), _leads_people(roles)
	sells = _may("Lead") and _may(assistant.CONTACT)
	covered = assistant.buyers(company, everyone=follow_up.is_manager()).covered if sells else set()

	def with_the_buyers(item):
		return item["rule"] in WITH_THE_BUYERS and item["name"] in covered

	panel = watch.look(company, with_the_buyers)
	missed = [
		{"key": d["key"], "name": _(d["name"]), "n": d["missed"], "first": next((i["title"] for r in d["rules"] for i in r["items"] if i["state"] == watch.MISSED), "")}
		for d in sorted(panel["departments"], key=lambda d: -d["missed"]) if d["missed"]
	]
	return {
		"leader": leader, "waiting": panel["mine"], "waiting_total": panel["mine_total"],
		**(_yesterday_and_money(scope) if leader else {"happened": [], "money": None}),
		# nothing could be read: there is nothing to say about it
		"missed": missed if leader and panel["departments"] else None,
		"missed_total": panel["totals"][watch.MISSED] if leader else 0,
		"today": nowdate(), "told": not cint(frappe.defaults.get_user_default(ASKED)),
		# only those who sell or lead have a notice to switch on or off
		"may_tell": leader or bool(roles & SELLERS and sells),
	}


@frappe.whitelist(methods=["POST"])
def tell_me(on):
	"""The person wants the notice each morning, or not."""
	frappe.defaults.set_user_default(ASKED, 0 if cint(on) else 1)
	return {"told": bool(cint(on))}


# ---- the notice ----------------------------------------------------------------------------------

def _words(user):
	"""The notice of one person, or None on a day with nothing to say. Runs as that person."""
	roles, said = set(frappe.get_roles()), []
	if roles & SELLERS and _may("Lead") and _may(assistant.CONTACT):
		rows = assistant.buyers(real_only=True).rows
		if rows:
			said.append(
				(_("One buyer to contact today: {0}. {1}") if len(rows) == 1 else _("{2} buyers to contact today. First {0}: {1}")).format(
					rows[0]["name"], rows[0]["reasons"][0]["why"], len(rows),
				)
			)
	if _leads_people(roles):
		got = _yesterday_and_money(company_scope(), real_only=True)
		told = [f"{line['n']} {line['label']}" + (f" ({', '.join(line['amounts'])})" if line["amounts"] else "") for line in got["happened"] if line["n"]]
		if told:
			said.append(_("Yesterday: {0}.").format(", ".join(told)))
		due = [f"{', '.join(line['amounts'])} {line['label']}" for line in got["money"] or [] if line["n"] and line["key"] != "week"]
		if due:
			said.append(_("Money: {0}.").format(", ".join(due)))
	return " ".join(said) or None


def send():
	"""Before work begins, by the scheduler: a large team takes longer than its own jobs may."""
	if not watch._settings().quiet:
		frappe.enqueue("primeos.prime_os.morning.tell_everybody", queue="long", timeout=3000, job_id="primeos-morning", deduplicate=True)


def tell_everybody():
	"""One notice for each person who sells or leads, and has something to hear."""
	if watch._settings().quiet:
		return
	people, before = set(), frappe.session.user
	for role in sorted(LEADERS | SELLERS):
		if frappe.db.exists("Role", role):
			people.update(get_users_with_role(role))
	for user in sorted(people - {"Administrator", "Guest"}):
		if cint(frappe.defaults.get_user_default(ASKED, user)) or not frappe.db.get_value("User", user, "enabled"):
			continue
		old = frappe.get_all("Notification Log", filters={"for_user": user, "document_type": "User", "document_name": user, "type": "Alert"}, fields=["name", "creation", "read"], order_by="creation desc", limit_page_length=5)
		if old and getdate(old[0].creation) == getdate(nowdate()):
			continue
		frappe.db.savepoint("morning")
		try:
			frappe.set_user(user)
			words = _words(user)
		except Exception:
			words = None
			frappe.db.rollback(save_point="morning")
			frappe.log_error(title="The morning notice of one person could not be written")
		finally:
			frappe.set_user(before)
		# yesterday's morning is over, read or not
		for log in old:
			if not log.read:
				frappe.db.set_value("Notification Log", log.name, "read", 1, update_modified=False)
		if words:
			enqueue_create_notification([user], {
				"type": "Alert", "document_type": "User", "document_name": user, "subject": _("Good morning. {0}").format(words),
				"email_content": _("Open My Workspace to see your day."),
			})
		if not frappe.flags.in_test:
			frappe.db.commit()
