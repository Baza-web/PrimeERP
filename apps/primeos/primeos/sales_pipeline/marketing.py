# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Which advert brought the buyer (DECISIONS D66). Every advert, post, leaflet or stand has its own link
and QR code to the project's public page. What came of it is read from the records themselves, each buyer
once: the leads that came through it, those who came to see, reserved and signed."""

from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt

from primeos import plans
from primeos.prime_os.access import stored
from primeos.property import buyer_link, public_page, studio

DOCTYPE = "Marketing Link"
KINDS = ("Advert", "Post", "Print", "Event")
CAME = ("Scheduled", "Completed")  # a viewing that was agreed or has been held


def _path(page_path, code):
	return f"{page_path}?from={quote(code)}" if code else page_path


def _results(links, project):
	"""What came of each link: buyers, not records. A buyer with two reservations is one."""
	out = {name: {"leads": 0, "viewings": 0, "reserved": 0, "sold": 0, "value": 0.0} for name in links}
	leads = dict(frappe.get_all(
		"Lead", filters={"prime_marketing_link": ["in", links]}, fields=["name", "prime_marketing_link"], limit_page_length=0, as_list=True,
	)) if links else {}
	if not leads:
		return out
	for link in leads.values():
		out[link]["leads"] += 1
	for lead in set(frappe.get_all(
		"Site Visit", filters={"lead": ["in", list(leads)], "project": project, "status": ["in", CAME]}, pluck="lead", limit_page_length=0,
	)):
		out[leads[lead]]["viewings"] += 1
	buyers = dict(frappe.get_all("Customer", filters={"lead_name": ["in", list(leads)]}, fields=["name", "lead_name"], as_list=True, limit_page_length=0))
	if not buyers:
		return out
	homes = frappe.get_all("Property Unit", filters={"project": project}, pluck="name", limit_page_length=0) or [""]
	theirs = {"customer": ["in", list(buyers)], "property_unit": ["in", homes]}
	sales = frappe.get_all("Sales Agreement", filters={**theirs, "docstatus": 1}, fields=["customer", "sale_price"], limit_page_length=0)
	signed = {s.customer for s in sales}
	# whoever signed had reserved, whatever became of the reservation since
	held = set(frappe.get_all("Reservation", filters={**theirs, "status": ["in", ["Active", "Converted"]]}, pluck="customer", limit_page_length=0)) | signed
	for customer in held:
		out[leads[buyers[customer]]]["reserved"] += 1
	for customer in signed:
		out[leads[buyers[customer]]]["sold"] += 1
	for s in sales:
		out[leads[buyers[s.customer]]]["value"] += flt(s.sale_price)
	return out


@frappe.whitelist()
def board(project, archived=0):
	"""The public page of a project, and every link that leads to it with what came of it. The totals
	count the links that were put away too: their buyers are still buyers."""
	frappe.has_permission(DOCTYPE, "read", throw=True)
	page = public_page.settings(project)
	rows = frappe.get_list(
		DOCTYPE, filters={"project": page["project"]},
		fields=["name", "title", "kind", "channel", "sales_agent", "code", "spent", "archived", "opens", "last_opened", "creation"],
		order_by="creation desc", limit_page_length=0,
	)
	came = _results([r.name for r in rows], page["project"])
	for r in rows:
		r.update(came[r.name])
		r.opens, r.archived = cint(r.opens), bool(r.archived)
		r.plain = r.kind == "Page"
		r.path = _path(page["path"], None if r.plain else r.code) if page["path"] else None
		r.address = frappe.utils.get_url(r.path) if r.path else None
		r.pop("code")
	totals = {k: sum(flt(r[k]) for r in rows) for k in ("opens", "leads", "viewings", "reserved", "sold", "value", "spent")}
	put_away = sum(r.archived for r in rows)
	company = frappe.db.get_value("Project", page["project"], "company")
	return {
		"page": page, "rows": [r for r in rows if cint(archived) or not r.archived], "totals": totals, "currency": frappe.db.get_value("Company", company, "default_currency"),
		"put_away": put_away,
		"may_add": bool(plans.open_doctype(DOCTYPE) and frappe.has_permission(DOCTYPE, "create")),
	}


@frappe.whitelist(methods=["POST"])
def save(project=None, name=None, title=None, kind=None, channel=None, spent=None, archived=None):
	"""A new link, or a change to one."""
	if name:
		doc = stored(frappe._dict(doctype=DOCTYPE, name=cstr(name)), "write", lock=True)
	else:
		proj = studio._studio_project(project)
		doc = frappe.new_doc(DOCTYPE, project=proj.name)
		doc.check_permission("create")
	if doc.kind == "Page" and name:
		frappe.throw(_("This row counts those who came without an advert. It stays as it is."))
	if kind is not None:
		if kind not in KINDS:
			frappe.throw(_("Choose what it is: {0}.").format(", ".join(_(k) for k in KINDS)))
		doc.kind = kind
	for field, value in (("title", title), ("channel", channel)):
		if value is not None:
			doc.set(field, cstr(value).strip()[:100])
	if spent is not None:
		doc.spent = flt(spent)
	if archived is not None:
		doc.archived = 1 if cint(archived) else 0
	doc.save()
	return {"name": doc.name}


@frappe.whitelist()
def code(name):
	"""The QR code of one link, to show or print."""
	doc = stored(frappe._dict(doctype=DOCTYPE, name=cstr(name)), "read")
	key = frappe.db.get_value("Project Profile", {"project": doc.project}, "public_key")
	if not key:
		frappe.throw(_("Open the project's public page first."))
	address = frappe.utils.get_url(_path(public_page.PAGE + key, None if doc.kind == "Page" else doc.code))
	return {"title": doc.title, "address": address, "svg": buyer_link._square(address)}
