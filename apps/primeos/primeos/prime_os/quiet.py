# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Working on a site without anybody hearing of it.

Loading or removing sample data, and trying the flows out for the system check, go through the
app's real code, which sends emails, queues background work and hands out document numbers. Inside
`quiet()` none of that leaves the process:

  - no email, message or webhook is made, and nothing is put on a queue;
  - deleting a record leaves no note of it and no copy in the bin;
  - with `on_insert`, the caller is told of every document made;
  - with `keep_nothing`, `frappe.db.commit` does nothing and numbers are counted in memory, so the
    caller can roll everything back and leave no trace and no gap in the numbering. It also takes
    no lock on the numbering table, so nobody else's work waits for it."""

from contextlib import contextmanager
from unittest.mock import patch

import frappe
from frappe.model.document import Document

# numbers handed out in `keep_nothing` start here, far from any real one
BORROWED_FROM = 90_000_000


class _NoQueue:
	"""Stands in for the background queue and forgets what it is given."""

	def enqueue_call(self, *args, **kwargs):
		return None


@contextmanager
def quiet(on_insert=None, keep_nothing=False):
	real_insert = Document.insert
	counters = {}

	def insert(doc, *args, **kwargs):
		result = real_insert(doc, *args, **kwargs)
		if on_insert:
			on_insert(doc)
		return result

	def borrowed_number(key, digits):
		counters[key] = counters.get(key, 0) + 1
		return str(BORROWED_FROM + counters[key]).zfill(digits)

	nothing = lambda *args, **kwargs: None  # noqa: E731
	patches = [
		patch("frappe.sendmail", nothing),
		patch("frappe.utils.background_jobs.get_queue", lambda *a, **k: _NoQueue()),
		patch("frappe.utils.background_jobs._check_queue_size", nothing),
		patch("frappe.model.delete_doc.insert_feed", nothing),
		patch("frappe.model.delete_doc.add_to_deleted_document", nothing),
		patch.object(Document, "insert", insert),
		# a notice to Slack or by SMS, and a webhook, go out by themselves
		patch.object(Document, "run_notifications", nothing),
		patch("frappe.integrations.doctype.webhook._add_webhook_to_queue", nothing),
	]
	if keep_nothing:
		patches += [
			patch.object(frappe.local.db, "commit", nothing),
			patch("frappe.model.naming.getseries", borrowed_number),
			# what desk search finds is handed over outside the database, so rolling back would not undo it
			patch("frappe.utils.global_search.sync_value_in_queue", nothing),
		]
	muted = frappe.flags.mute_emails
	frappe.flags.mute_emails = True
	started = []
	try:
		for p in patches:
			p.start()
			started.append(p)
		yield
	finally:
		for p in reversed(started):
			p.stop()
		frappe.flags.mute_emails = muted
