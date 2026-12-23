"""What the nightly check of each business found (primeos/system_check), for the console's Checks tab.

Only a platform site answers, and only to a platform admin. The business itself is never told
that it was checked, or what was found: nothing about it is kept on, or can be read from, its own
site."""

import json

import frappe
from frappe.utils import cint, get_datetime, now_datetime, time_diff_in_seconds

from primeos.saas_platform.api import _note, _require_admin, _tenant, this_site

HISTORY = 14  # how many runs of each business the tab lists
# a check that has not answered after this long is not going to
GIVE_UP_AFTER = 15 * 60


def _run(row, checks=False):
	out = {
		"name": row.name, "at": row.creation, "passed": row.passed, "failed": row.failed, "seconds": row.seconds,
		"by_hand": cint(row.by_hand), "sample_data": cint(row.sample_data), "problem": row.problem or None,
	}
	if checks:
		out["checks"] = json.loads(row.checks or "[]")
	return out


@frappe.whitelist()
def overview():
	"""Every business with its last run in full, and its earlier runs as counts."""
	_require_admin()
	out = []
	for t in frappe.get_all(
		"Tenant", filters={"site": ["!=", this_site()], "status": ["in", ("Live", "Suspended")]},
		fields=["name", "business_name", "status", "check_wanted", "checked_on"], order_by="business_name",
	):
		runs = frappe.get_all(
			"Tenant Check Run", filters={"tenant": t.name}, order_by="creation desc, name desc", limit=HISTORY,
			fields=["name", "creation", "passed", "failed", "seconds", "by_hand", "sample_data", "problem"],
		)
		last = None
		if runs:
			last = _run(frappe.get_doc("Tenant Check Run", runs[0].name), checks=True)
		started = get_datetime(t.checked_on) if t.checked_on else None
		waiting = started and (not runs or get_datetime(runs[0].creation) < started)
		running = bool(waiting) and time_diff_in_seconds(now_datetime(), started) < GIVE_UP_AFTER
		out.append({
			"site": t.name, "business_name": t.business_name, "status": t.status, "can_check": t.status == "Live",
			"wanted": cint(t.check_wanted), "running": running,
			"no_answer": str(started) if waiting and not running else None,
			"last": last, "history": [_run(r) for r in runs],
		})
	return out


@frappe.whitelist()
def read(name):
	"""One earlier run, in full."""
	_require_admin()
	if not isinstance(name, str) or not frappe.db.exists("Tenant Check Run", name):
		frappe.throw("That check is not kept any more.", frappe.DoesNotExistError)
	return _run(frappe.get_doc("Tenant Check Run", name), checks=True)


@frappe.whitelist(methods=["POST"])
def check_now(tenant):
	"""Ask for a check. The server does it within a minute or two."""
	doc = _tenant(tenant)
	if doc.site == this_site() or doc.status != "Live":
		frappe.throw("Only a business that is running can be checked.")
	if not doc.check_wanted:
		doc.check_wanted = 1
		doc.save(ignore_permissions=True)
		_note(doc, "Asked for a check")
	return {"site": doc.site, "wanted": 1}
