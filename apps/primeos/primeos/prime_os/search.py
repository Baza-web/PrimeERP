# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""The search box in the top bar (DECISIONS D48): one box that finds a buyer, a home, a project or a
paper by name, code, phone number or email, and shows what is on record about it.

It finds only what the person may read, in the companies they may see, and only what the business's
subscription opens. Every read goes through frappe.get_list."""

import re

import frappe
from frappe import _
from frappe.utils import cstr, format_date, getdate, nowdate

from primeos import plans
from primeos.demo import names as demo_names
from primeos.prime_os.access import company_filters, company_scope
from primeos.prime_os.crm_report import _customers_of
from primeos.prime_os.payment_plan_utils import money

READ, SHOWN = 60, 6  # looked at for each kind; shown of each kind
READ_WIDE = 1000  # of a kind that belongs to no company: those of other companies are left out after

# doctype, the heading, the field with its name, more fields to look in, fields with a phone number,
# fields to tell it apart by, the screen, the word that opens the record on that screen
KINDS = (
	("Lead", "Buyers", "lead_name", ("company_name", "email_id"), ("mobile_no", "phone", "whatsapp_no"), ("status", "prime_project"), "crm", "lead"),
	("Customer", "Customers", "customer_name", ("email_id",), ("mobile_no",), ("customer_type",), "crm", "customer"),
	("Property Unit", "Homes", "unit_code", (), (), ("status", "project"), "properties", "home"),
	("Project", "Projects", "project_name", (), (), ("status",), "projects", ""),
	("Property Quotation", "Quotations", "name", ("customer", "property_unit"), (), ("status", "customer", "property_unit"), "sales-pipeline", ""),
	("Reservation", "Reservations", "name", ("customer", "property_unit"), (), ("status", "customer", "property_unit"), "sales-pipeline", ""),
	("Sales Agreement", "Agreements", "name", ("customer", "property_unit"), (), ("customer", "property_unit"), "sales-pipeline", ""),
	("Sales Agent", "Sales agents", "agent_name", ("contact_email",), ("contact_phone",), ("agent_type",), "sales-agents", ""),
	("Supplier", "Suppliers", "supplier_name", ("email_id",), ("mobile_no",), ("supplier_group",), "procurement", ""),
	("Land Parcel", "Land", "parcel_name", ("location", "deed_reference"), (), ("status", "location"), "land-parcels", ""),
	("Issue", "Customer requests", "subject", ("customer",), (), ("status", "customer"), "customer-service", ""),
	("Contract", "Contracts", "party_name", (), (), ("status",), "legal", ""),
	("Employee", "People", "employee_name", (), ("cell_number",), ("designation",), "hr", ""),
)
BY_DOCTYPE = {k[0]: k for k in KINDS}
# belongs to no company of its own
GROUP_WIDE = ("Customer", "Supplier")


def _open(doctype, route=None):
	return (
		plans.open_doctype(doctype) and (not route or route not in plans.closed()["routes"])
		and bool(frappe.db.exists("DocType", doctype)) and frappe.has_permission(doctype, "read")
	)


def _digits(query):
	"""The end of a phone number that was typed any way people write one; "" for anything else."""
	if not re.fullmatch(r"[\d\s()+./-]+", query):
		return ""
	digits = re.sub(r"\D", "", query)
	return digits[-9:].lstrip("0") if len(digits) >= 5 else ""


def _by_phone(doctype, fields, digits, scope, read):
	where = " or ".join(f"regexp_replace(ifnull(`{f}`, ''), '[^0-9]', '') like %(tail)s" for f in fields)
	ours = "" if doctype in GROUP_WIDE or scope is None else "company in %(scope)s and"
	return frappe.db.sql_list(
		f"select name from `tab{doctype}` where {ours} ({where}) order by modified desc limit {read}", {"tail": f"%{digits}%", "scope": tuple(scope or ("",))},
	)


def _score(row, title, words, query):
	"""How well a record fits; None when a word is nowhere in it."""
	name, all_text = cstr(row.get(title)).lower(), " ".join(cstr(v) for v in row.values()).lower()
	if any(w not in all_text for w in words):
		return None
	if query in (name, cstr(row.name).lower()):
		return 4
	return 3 if name.startswith(query) else 2 if all(re.search(rf"\b{re.escape(w)}", name) for w in words) else 1


def _find(kind, query, words, digits, scope):
	doctype, _heading, title, more, phones, tells, _route, _word = kind
	fields = list(dict.fromkeys(["name", title, *more, *phones, *tells, *([] if doctype in GROUP_WIDE else ["company"])]))
	mine = {} if doctype in GROUP_WIDE else company_filters(scope)
	rows, numbered, read = [], set(), READ_WIDE if doctype == "Customer" and scope is not None else READ
	if digits and phones:
		numbered = set(_by_phone(doctype, phones, digits, scope, read))
		if numbered:
			rows = frappe.get_list(doctype, filters={"name": ["in", list(numbered)], **mine}, fields=fields, limit_page_length=read)
	# the longest word is the one that leaves the fewest to look through
	# (% and _ in it stand for anything here; _score asks for the very letters after)
	longest = f"%{max(words, key=len)}%"
	looked = [[doctype, f, "like", longest] for f in dict.fromkeys(["name", title, *more])]
	seen = {r.name for r in rows}
	for only in ([[doctype, title, "like", f"{query}%"]], None):
		filters = [[doctype, f, *(v if isinstance(v, list) else ["=", v])] for f, v in mine.items()]
		for r in frappe.get_list(
			doctype, filters=[*filters, *(only or [])], or_filters=None if only else looked, fields=fields, order_by="modified desc", limit_page_length=read,
		):
			if r.name not in seen:
				seen.add(r.name)
				rows.append(r)
	if doctype == "Customer":
		kept = {c.name for c in _customers_of(rows_with_owner(rows), scope, set())} if scope is not None and rows else None
		rows = rows if kept is None else [r for r in rows if r.name in kept]
	scored = [(4 if r.name in numbered else _score(r, title, words, query), r) for r in rows]
	return sorted(((s, r) for s, r in scored if s), key=lambda x: (-x[0], cstr(x[1].get(title)).lower()))


def rows_with_owner(rows):
	"""_customers_of looks at who entered a customer and the lead they came from."""
	return frappe.get_all("Customer", filters={"name": ["in", [r.name for r in rows]]}, fields=["name", "owner", "lead_name"])


@frappe.whitelist()
def find(query, company=None):
	"""What fits the words typed, by kind, the best first."""
	query = " ".join(cstr(query).lower().split())[:80]
	if len(query) < 2:
		return []
	scope, digits = company_scope(company), _digits(query)
	words = list(dict.fromkeys(query.split()))[:6]
	groups = []
	for kind in KINDS:
		doctype, heading, title, _more, _phones, tells, route, word = kind
		if not _open(doctype, route):
			continue
		try:
			found = _find(kind, query, words, digits, scope)
		except frappe.PermissionError:
			continue
		if not found:
			continue
		sample = demo_names(doctype)
		groups.append({
			"doctype": doctype, "heading": _(heading), "best": found[0][0], "more": max(0, len(found) - SHOWN),
			"rows": [
				{
					"doctype": doctype, "name": r.name, "title": cstr(r.get(title)) or r.name, "sample": r.name in sample,
					"about": " · ".join(filter(None, (_project_name(r[f]) if f in ("project", "prime_project") else cstr(r.get(f)) for f in tells if r.get(f)))),
					"to": f"{route}?{word}={frappe.utils.quote(r.name)}" if word else route,
				}
				for _s, r in found[:SHOWN]
			],
		})
	return sorted(groups, key=lambda g: -g["best"])


def _project_name(name):
	return cstr(frappe.get_cached_value("Project", name, "project_name")) or name


# ---- the card of one record ----------------------------------------------------------------------

def _day(value):
	return format_date(value, "d MMM yyyy") if value else ""


def _rows(doctype, filters, fields, scope, order_by, limit=3):
	if not _open(doctype):
		return []
	return frappe.get_list(doctype, filters={**filters, **company_filters(scope)}, fields=["name", "company", *fields], order_by=order_by, limit_page_length=limit)


def _of_buyer(lead, customers, scope):
	"""What a buyer has with the business, the most recent first."""
	facts = []
	if lead:
		for r in _rows("Site Visit", {"lead": lead, "status": ["in", ["Requested", "Scheduled"]], "scheduled_on": [">=", nowdate()]}, ["scheduled_on", "property_unit", "status"], scope, "scheduled_on asc", 1):
			facts.append((_("Next visit"), " · ".join(filter(None, [_day(r.scheduled_on), r.property_unit, _("not confirmed yet") if r.status == "Requested" else ""]))))
		for r in _rows("Meeting Follow-up", {"lead": lead, "status": "Open"}, ["kind", "about", "due_on"], scope, "due_on asc", 1):
			facts.append((_("Next follow-up"), f"{r.about if r.kind == 'Next step' else _(r.kind)} · {_day(r.due_on)}"))
	# written down about the lead they were or the customer they became
	for r in _rows("Buyer Contact", {"about_type": ["in", ["Lead", "Customer"]], "about": ["in", [n for n in (lead, *customers) if n]]}, ["contacted_on", "how", "reached", "note"], scope, "contacted_on desc", 1):
		facts.append((_("Last contact"), " · ".join(filter(None, [_day(r.contacted_on), r.how, "" if r.reached else _("no answer"), r.note]))))
	if customers:
		who = {"customer": ["in", customers]}
		for r in _rows("Sales Agreement", {**who, "docstatus": 1}, ["property_unit", "sale_price", "discount_amount", "agreement_date"], scope, "agreement_date desc"):
			facts.append((_("Bought"), f"{r.property_unit} · {money((r.sale_price or 0) - (r.discount_amount or 0), r.company)} · {_day(r.agreement_date)}"))
		for r in _rows("Reservation", {**who, "status": "Active"}, ["property_unit", "expiry_date"], scope, "expiry_date asc"):
			facts.append((_("Reserved"), f"{r.property_unit} · {_('until {0}').format(_day(r.expiry_date))}"))
	offers = {}
	for who in ({"customer": ["in", customers]} if customers else None, {"lead": lead} if lead else None):
		for r in _rows("Property Quotation", {**who, "status": ["in", ["Draft", "Sent"]]}, ["property_unit", "final_price", "valid_till", "modified"], scope, "modified desc") if who else []:
			offers[r.name] = r
	for r in sorted(offers.values(), key=lambda r: r.modified, reverse=True)[:3]:
		over = r.valid_till and getdate(r.valid_till) < getdate(nowdate())
		facts.append((_("Quotation"), f"{r.property_unit} · {money(r.final_price, r.company)} · {(_('ran out {0}') if over else _('until {0}')).format(_day(r.valid_till))}"))
	return facts


@frappe.whitelist()
def card(doctype, name):
	"""What is on record about one thing that was found."""
	from primeos.property.buyer_link import read_number

	if doctype not in ("Lead", "Customer", "Property Unit"):
		frappe.throw(_("There is no such card."))
	kind = BY_DOCTYPE[doctype]
	if not _open(doctype, kind[6]):
		frappe.throw(_("You do not have access to this record."), frappe.PermissionError)
	scope, name = company_scope(), cstr(name)
	filters = {"name": name, **({} if doctype in GROUP_WIDE else company_filters(scope))}
	found = frappe.get_list(doctype, filters=filters, pluck="name", limit_page_length=1)
	if doctype == "Customer" and found and scope is not None:
		found = _customers_of(rows_with_owner([frappe._dict(name=name)]), scope, set())
	if not found:
		frappe.throw(_("You do not have access to this record."), frappe.PermissionError)
	doc = frappe.get_doc(doctype, name)
	out = {"facts": [], "mobile": "", "email": ""}
	if doctype == "Property Unit":
		where = " · ".join(filter(None, [doc.get("tower"), _("Floor {0}").format(doc.floor_no) if doc.get("floor_no") else "", doc.get("view")]))
		facts = [
			(_("Project"), _project_name(doc.project) if doc.project else ""), (_("Where"), where), (_("Status"), _(doc.status) + (f" ({_('demo')})" if doc.get("status_is_demo") else "")),
			(_("Type"), cstr(frappe.get_cached_value("Unit Type", doc.unit_type, "type_name")) if doc.unit_type else ""),
			(_("Size"), _("{0} sq ft").format(f"{doc.size_sqft:,.0f}") if doc.size_sqft else ""),
			(_("Price"), money(doc.list_price, doc.company) + (f" ({_('demo')})" if doc.get("price_is_demo") else "") if doc.list_price else ""),
		]
		for r in _rows("Reservation", {"property_unit": name, "status": "Active"}, ["customer", "expiry_date"], scope, "expiry_date asc", 1):
			facts.append((_("Reserved for"), f"{r.customer} · {_('until {0}').format(_day(r.expiry_date))}"))
		for r in _rows("Sales Agreement", {"property_unit": name, "docstatus": 1}, ["customer", "agreement_date"], scope, "agreement_date desc", 1):
			facts.append((_("Sold to"), f"{r.customer} · {_day(r.agreement_date)}"))
	else:
		lead = name if doctype == "Lead" else doc.lead_name
		customers = [name] if doctype == "Customer" else frappe.get_list("Customer", filters={"lead_name": name}, pluck="name") if frappe.has_permission("Customer", "read") else []
		company = doc.get("company") or (scope[0] if scope else frappe.defaults.get_user_default("Company"))
		out["mobile"] = next((n for n in (read_number(doc.get(f), company) for f in ("whatsapp_no", "mobile_no", "phone") if doc.get(f)) if n), "")
		out["email"] = doc.get("email_id") or ""
		facts = [
			(_("Status"), _(doc.status) if doctype == "Lead" else ""), (_("Asked about"), _project_name(doc.prime_project) if doc.get("prime_project") else ""),
			(_("Looked after by"), cstr(frappe.get_cached_value("User", doc.lead_owner, "full_name")) if doc.get("lead_owner") else ""),
			(_("Phone"), doc.get("mobile_no") or doc.get("phone") or doc.get("whatsapp_no")), (_("Email"), out["email"]),
			*_of_buyer(lead, customers, scope),
		]
	out["facts"] = [{"label": label, "value": value} for label, value in facts if value]
	return out
