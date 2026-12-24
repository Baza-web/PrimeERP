# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Automation engine (Phase 7 — Intelligence & Automation, scoped to "advanced reports +
automation" per the user's own choice for this phase: no BRD item or mockup exists for an
"automation engine" either, so this stays deliberately small and grounded rather than invent a
rules engine or escalation policy nobody has asked for).

Two real alerts, each reusing logic that already exists and is already tested elsewhere in this
app — never a fabricated SLA or a made-up threshold:

- Overdue Collections: `payment_plan_utils.is_overdue()`, the definition the reports count by too:
  money still owed on an instalment whose due date has passed, part paid or not.
- Overdue Construction Milestone: a milestone whose `target_date` has passed and whose `status`
  is not yet "Completed" — the same fields the Construction screen and Group Performance Report
  already read.

Each finding is delivered as a Frappe `Notification Log` entry (the same bell-icon mechanism
already in the Desk/AppShell — no separate notification system invented) to every enabled user
holding the relevant role, via Frappe's own `enqueue_create_notification` helper. Collections
goes to `Finance Officer`/`Finance Manager` (ORG_SETUP.md's existing roles); milestones go to
`Project Manager`. Each alert fires once per record per recipient (`dedupe_on` keyed on the
record's own name) — not a repeating daily nag. A repeating or escalating reminder policy (how
often, when to escalate to whom) is a real business decision nobody has made yet, so this
deliberately stops at a single, honest notice rather than invent one.

Run via `bench --site <site> execute primeos.automation.run_daily_alerts`, or (wired into
hooks.py's `scheduler_events`) automatically once a day.
"""

import frappe
from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification
from frappe.utils import flt, getdate, nowdate
from frappe.utils.user import get_users_with_role

from primeos.demo import names as demo_names
from primeos.prime_os.collections_report import _all_installment_rows
from primeos.prime_os.payment_plan_utils import is_overdue, money
from primeos.property import hidden


def run_daily_alerts():
	_alert_overdue_collections()
	_alert_overdue_milestones()


def _alert_overdue_collections():
	sample = demo_names("Sale Payment Plan")  # nobody is chased for a made-up payment
	overdue = [r for r in _all_installment_rows() if r.plan not in sample and is_overdue(r)]
	if not overdue:
		return
	users = list(set(get_users_with_role("Finance Officer")) | set(get_users_with_role("Finance Manager")))
	if not users:
		return

	for row in overdue:
		outstanding = flt(row.amount) - flt(row.paid_amount)
		enqueue_create_notification(
			users,
			{
				"type": "Alert",
				"document_type": "Payment Plan Installment Row",
				"document_name": row.row_name,
				"subject": frappe._(
					"Overdue: installment #{0} for {1} ({2}): {3} outstanding"
				).format(row.installment_no, row.customer, row.property_unit, money(outstanding, row.company)),
				"email_content": frappe._(
					"Installment #{0} ({1}) on Sale Payment Plan {2} for {3} was due {4} and is not yet paid in full."
				).format(row.installment_no, row.period_label, row.plan, row.customer, row.due_date),
			},
			dedupe_on=["document_type", "document_name"],
		)


def _alert_overdue_milestones():
	today = getdate(nowdate())
	milestones = frappe.get_all(
		"Construction Milestone",
		# sample (placeholder) stages never raise real alerts, nor those of a project out of sight
		filters=hidden.not_hidden("Construction Milestone", {"status": ["!=", "Completed"], "is_sample_data": 0}),
		fields=["name", "project", "milestone_name", "target_date", "status"],
	)
	sample = demo_names("Construction Milestone")
	overdue = [m for m in milestones if m.name not in sample and m.target_date and getdate(m.target_date) < today]
	if not overdue:
		return
	users = get_users_with_role("Project Manager")
	if not users:
		return

	for milestone in overdue:
		enqueue_create_notification(
			users,
			{
				"type": "Alert",
				"document_type": "Construction Milestone",
				"document_name": milestone.name,
				"subject": frappe._("Overdue milestone: {0} ({1})").format(
					milestone.milestone_name, milestone.project
				),
				"email_content": frappe._(
					"Milestone \"{0}\" on project {1} was due {2} and is still {3}."
				).format(milestone.milestone_name, milestone.project, milestone.target_date, milestone.status),
			},
			dedupe_on=["document_type", "document_name"],
		)
