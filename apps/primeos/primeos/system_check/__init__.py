# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Checks that one business's system adds up.

Run on a business's own site by the server (infra/server/tenant_provision.py, through
saas_platform/run_job.py), every night and when the platform admin presses "Check now". Two sorts:

  invariants.py   looks at the site's own records and reads only: a sold home has a signed
                  agreement, instalments add up to the price, the books balance, and so on
  flows.py        goes through every flow on made-up records (land, a sale, payments, handover,
                  buying, contracts), with the refusals that must happen, and rolls it all back

Nothing is written on the business's site: no record, no log line, no menu entry. The answer goes
to the platform's site, where only the platform admin sees it (`Tenant Check Run`). It names
records by their numbers and never says a person's name. See docs/DECISIONS.md D20."""

import time

import frappe

TIME_LIMIT = 300  # seconds for the whole run; what is left then is said not to have been looked at


def run(time_limit=TIME_LIMIT):
	"""Every check, as a list of {area, check, ok, detail, seconds}, with the counts."""
	from primeos.system_check import flows, invariants

	started = time.monotonic()
	deadline = started + min(float(time_limit or TIME_LIMIT), 3600)
	checks = invariants.run(deadline) + flows.run(deadline)
	return {
		"seconds": round(time.monotonic() - started, 1),
		"passed": sum(1 for c in checks if c["ok"]),
		"failed": sum(1 for c in checks if not c["ok"]),
		"sample_data": bool(frappe.db.count("Demo Record")),
		"checks": checks,
	}


def result(area, check, ok, detail="", seconds=0.0):
	return {"area": area, "check": check, "ok": bool(ok), "detail": (detail or "")[:600], "seconds": round(seconds, 2)}
