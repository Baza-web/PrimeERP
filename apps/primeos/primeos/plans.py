# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Which parts of the product a business's subscription opens (DECISIONS.md, SaaS).

plans.json lists the features, each with the smallest plan that has it. The website draws its
comparison from the same file, so what is sold and what opens cannot drift apart.

The plan is kept in the site's own settings file (`primeos_plan` in site_config.json), written by
the server when it is chosen in the owner's console. It is not a record in the business's
database, so nobody at the business can change it, whatever roles they hold.

A site with no plan has everything: the sites set up before plans existed, Prime Group's included,
and the platform's own. A plan name this app does not know also closes nothing, and is refused
where it is written.

What a smaller plan closes: the screens (the app asks `closed()` through
saas_platform.api.context), the calls behind them (`check_request`) and the records themselves
(`has_permission`, `query_conditions`). Nothing is deleted: a business that moves up finds its
records as it left them. Administrator and the app's own background work are not held by it."""

import json
from contextlib import contextmanager
import os

import frappe

KEY = "primeos_plan"

# the calls behind each feature's screens, as the beginning of their names
METHODS = {
	"studio": [
		"primeos.property.studio.", "primeos.property.buyer_link.", "primeos.property.big_screen.", "primeos.sales_pipeline.meeting.", "primeos.sales_pipeline.answers.",
		"primeos.sales_pipeline.follow_up.", "primeos.sales_pipeline.meeting_report.", "primeos.property.family.", "primeos.property.interest.",
		"primeos.sales_pipeline.hold.", "primeos.property.offer.", "primeos.property.public_page.", "primeos.sales_pipeline.marketing.",
	],
	"agents": ["primeos.sales_pipeline.sales_agent_report."],
	"sales": ["primeos.sales_pipeline.discount_approval.", "primeos.sales_pipeline.pipeline.agreement_defaults"],
	"collections": [
		"primeos.prime_os.collections.", "primeos.prime_os.collections_report.", "primeos.prime_os.reminders.",
		"primeos.prime_os.payment_plan_builder.",
	],
	"currency": ["primeos.prime_os.currency_report.", "primeos.currency_sync."],
	"projects": ["primeos.prime_os.project_budget."],
	"construction": ["primeos.construction.timeline."],
	"people": ["primeos.prime_os.hr_report.", "primeos.prime_os.leave.", "primeos.prime_os.leave_desk."],
	"reports": ["primeos.prime_os.group_performance_report."],
}
# asked by a screen every plan has, or by one of a smaller plan than the rest of its module
ALWAYS = {"primeos.prime_os.project_budget.is_cost_approver"}


class NotInPlan(frappe.PermissionError):
	pass


_read = None


def listed():
	"""plans.json, read once."""
	global _read
	if _read is None:
		with open(os.path.join(os.path.dirname(__file__), "plans.json")) as f:
			_read = json.load(f)
	return _read


def names():
	return list(listed()["plans"])


def known(plan):
	"""The plan by that name, or "" for none and for a name that is not a plan."""
	plan = (plan or "").strip()
	return plan if plan in names() else ""


def offered():
	"""The plans for the owner's console, each with what it adds to the one before."""
	return [{"name": p, "adds": [f["name"] for f in listed()["features"] if f["from"] == p]} for p in names()]


def current():
	"""The plan this site is on; None where it has none."""
	return known(frappe.conf.get(KEY)) or None


def closed_features(plan):
	"""The features a plan does not have. None closes nothing."""
	order = names()
	if plan not in order:
		return []
	return [f for f in listed()["features"] if order.index(f["from"]) > order.index(plan)]


def _closed():
	"""What is closed on this site, worked out once for a request."""
	plan = None if getattr(frappe.local, "primeos_all_open", False) else current()
	kept = getattr(frappe.local, "primeos_closed", None)
	if kept is None or kept["plan"] != plan:
		off = closed_features(plan)
		kept = frappe.local.primeos_closed = {
			"plan": plan,
			"keys": {f["key"] for f in off},
			"doctypes": {d for f in off for d in f.get("doctypes") or []},
			"methods": [m for f in off for m in METHODS.get(f["key"], [])],
			"routes": [r for f in off for r in f["routes"]],
		}
	return kept


@contextmanager
def everything_open():
	"""For the system check: it goes through every flow, also those a smaller plan has closed."""
	before = getattr(frappe.local, "primeos_all_open", False)
	frappe.local.primeos_all_open = True
	frappe.local.primeos_closed = None
	try:
		yield
	finally:
		frappe.local.primeos_all_open = before
		frappe.local.primeos_closed = None


def has(key):
	return key not in _closed()["keys"]


def open_doctype(doctype):
	return doctype not in _closed()["doctypes"]


def closed():
	"""What the app needs to draw its menu: the plan, and what it closes."""
	kept = _closed()
	return {
		"plan": kept["plan"], "routes": kept["routes"], "doctypes": sorted(kept["doctypes"]),
		"features": [
			{"key": f["key"], "name": f["name"], "from": f["from"], "routes": f["routes"]} for f in closed_features(kept["plan"])
		],
	}


def _held():
	return frappe.session.user != "Administrator"


def check_request():
	"""before_request: a call behind a closed screen is refused, however it is addressed."""
	methods = _closed()["methods"]
	if not methods or not _held():
		return
	# both are looked at: Frappe runs `cmd` where there is one, whatever the address says
	for asked in (frappe.request.path if frappe.request else "", frappe.form_dict.get("cmd") or ""):
		if asked.rstrip("/").rsplit("/", 1)[-1] in ALWAYS:
			continue
		if any(start in asked for start in methods):
			frappe.throw("This is not part of your plan.", NotInPlan, title="Not in your plan")


def has_permission(doc, ptype=None, user=None, debug=False):
	"""For every doctype. Only ever refuses: None leaves the answer to the roles."""
	return False if doc.doctype in _closed()["doctypes"] else None


def query_conditions(user=None, doctype=None):
	if doctype in _closed()["doctypes"] and (user or frappe.session.user) != "Administrator":
		return "1 = 0"
	return ""


def one_company(doc, method=None):
	"""Company, before_insert: a second company needs the plan that has several."""
	if has("companies") or not _held():
		return
	if frappe.db.count("Company"):
		frappe.throw("Your plan is for one company. A plan with several companies opens this.", NotInPlan)


def set_plan(plan=None):
	"""Write the plan down on this site; empty opens everything. For the server's own use
	(saas_platform/run_job.py): it is not whitelisted."""
	from frappe.installer import update_site_config

	plan = (plan or "").strip()
	if plan and plan not in names():
		frappe.throw(f"There is no plan called {plan}.")
	# "None" is how update_site_config takes a setting out
	update_site_config(KEY, plan or "None")
	frappe.local.conf[KEY] = plan or None
	return {"plan": current()}
