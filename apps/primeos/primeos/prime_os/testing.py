# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Test helpers shared by PRIME OS test modules."""

import frappe


def call_doc_method_as_api(doc, method, overrides=None, **args):
	"""Run a whitelisted document method the way the HTTP API does when the caller posts the
	document itself (`run_doc_method` with `docs`): Frappe checks read on the stored record, then
	runs the method on the caller's copy. `overrides` are the field values the caller tampers with."""
	from frappe.handler import run_doc_method

	copy = frappe.get_doc(doc.doctype, doc.name).as_dict()
	copy.update(overrides or {})
	had_request = hasattr(frappe.local, "request")
	previous = getattr(frappe.local, "request", None)
	frappe.local.request = frappe._dict(method="POST")
	try:
		return run_doc_method(method=method, docs=frappe.as_json(copy), args=frappe.as_json(args) if args else None)
	finally:
		if had_request:
			frappe.local.request = previous
		else:
			del frappe.local.request
