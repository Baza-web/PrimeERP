# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Asking to hold a home (DECISIONS D60). A buyer asks on their own private page; it waits as a Hold
Request, and the home stays on sale until somebody who may reserve homes agrees.

Agreeing makes an ordinary Reservation, with its own rules: it takes the home for one buyer only, ends by
itself on its last day, and is cancelled where reservations are. This file never changes a home. What the
buyer's page says afterwards is read from that reservation, so it cannot promise a hold that has ended."""

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, cint, cstr, getdate, now_datetime, nowdate

from primeos import plans
from primeos.demo import names as demo_names
from primeos.demo import registry as demo_registry
from primeos.prime_os.access import company_filters, company_scope, stored
from primeos.property import buyer_link

DOCTYPE = "Hold Request"
MAX_ASKED = 20  # by one link, those taken back too
MOST_DAYS = 30
SHOWN_DAYS = 30  # how long a decided one stays on the list


# ---- the buyer's side -----------------------------------------------------------------------------

def of_link(name):
	"""What became of each home asked for on a link: the last word on each, the newest first."""
	rows = frappe.get_all(
		DOCTYPE, filters={"buyer_link": name, "status": ["!=", "Withdrawn"]}, fields=["property_unit", "status", "asked_on", "reply", "reservation"],
		order_by="asked_on desc, creation desc", limit_page_length=0,
	) if name else []
	if not rows:
		return []
	codes = dict(frappe.get_all("Property Unit", filters={"name": ["in", [r.property_unit for r in rows]]}, fields=["name", "unit_code"], as_list=True))
	kept = {r.name: r for r in frappe.get_all(
		"Reservation", filters={"name": ["in", [r.reservation for r in rows if r.reservation]]}, fields=["name", "status", "expiry_date"],
	)}
	out = {}
	for r in rows:
		if r.property_unit in out:
			continue
		held = kept.get(r.reservation)
		status = r.status
		if status == "Held":
			status = {"Active": "Held", "Converted": "Signed"}.get(held.status if held else "", "Ended")
		out[r.property_unit] = {
			"code": codes.get(r.property_unit) or r.property_unit, "status": status, "asked_on": r.asked_on,
			# the words of the answer belong to the answer: they go when the hold does
			"reply": (r.reply or "") if status in ("Held", "Declined") else "",
			# a hold kept past its day, while its agreement is drawn up, has no day to give
			"until": held.expiry_date if held and status == "Held" and getdate(held.expiry_date) >= getdate(nowdate()) else None,
		}
	return list(out.values())


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=20, seconds=60 * 60)
def ask(token=None, n=0, phone=None, note=None, code=None):
	"""The buyer asks for the n-th home of their link to be held. One home waits at a time: asking for
	another moves the request."""
	from primeos.property import offer

	link, n = buyer_link._link(token), cint(n)
	# never from a printed code or a family page: they have no name
	if not link or not link.name or not 0 <= n < len(link.homes):
		return {"open": False}
	if frappe.session.user != "Guest":
		return {"open": True, "kept": False, "holds": of_link(link.name)}
	unit = buyer_link._unit(link, n)
	if not unit or not unit.project:
		return {"open": False}
	buyer_link.same_home(unit, code)
	if unit.status != "Available":
		frappe.throw(_("This home is not free to hold at the moment. Please ask us about it."))
	number = cstr(link.mobile).lstrip("+") or buyer_link.read_number(cstr(phone)[:30], unit.company)
	if not number:
		frappe.throw(_("Give a phone number we can call, like 077 123 4567."))
	if not offer.asked_to_hold(link, unit, note):
		place(link, unit, number, note)
	return {"open": True, "kept": True, "holds": of_link(link.name)}


def place(link, unit, number, note, offer=None):
	"""Write the request down: asked for here, or by accepting an offer (property/offer.py)."""
	# two taps are one request
	frappe.db.sql("select name from `tabBuyer Link` where name = %s for update", link.name)
	before = frappe.db.sql(f"select name, status, lead from `tab{DOCTYPE}` where buyer_link = %s order by asked_on desc for update", link.name, as_dict=True)
	waiting = next((r for r in before if r.status == "Waiting"), None)
	if not waiting and len(before) >= MAX_ASKED:
		frappe.throw(_("Please call us about this home."))
	in_registry = unit.name in demo_names("Property Unit")
	sample = bool(unit.is_sample_data) or in_registry
	owner = link.owner if link.owner and frappe.db.get_value("User", link.owner, "enabled") else None
	# the same person as the visit or the request before
	lead, new_lead = (offer.lead if offer else None) or next((r.lead for r in before if r.lead), None) or frappe.db.get_value("Site Visit", {"buyer_link": link.name}, "lead"), False
	if not lead:
		lead, new_lead = buyer_link._lead(link.buyer_name, number, link.email, unit, owner, sample)
	doc = frappe.get_doc(DOCTYPE, waiting.name, for_update=True) if waiting else frappe.new_doc(DOCTYPE)
	doc.update({
		"property_unit": unit.name, "project": unit.project, "company": unit.company, "buyer_link": link.name, "offer": offer.name if offer else None, "lead": lead, "buyer_name": link.buyer_name, "mobile": f"+{number}",
		"status": "Waiting", "asked_on": now_datetime(), "note": cstr(note).strip()[:500], "is_sample_data": 1 if sample else 0,
	})
	doc.save(ignore_permissions=True)
	if in_registry and new_lead:
		# made for a sample home: it goes when that goes, and the request with it
		demo_registry.add("Lead", lead)
	_tell(doc, owner, unit.unit_code)


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=20, seconds=60 * 60)
def take_back(token=None):
	"""The buyer no longer asks. A home that is held already is given back by the sales team."""
	link = buyer_link._link(token)
	if not link or not link.name:
		return {"open": False}
	if frappe.session.user != "Guest":
		return {"open": True, "kept": False, "holds": of_link(link.name)}
	let_go(link.name)
	return {"open": True, "kept": True, "holds": of_link(link.name)}


def let_go(link):
	"""Take back what waits on a link. How many there were: none where somebody has answered already."""
	rows = frappe.db.sql(f"select name, offer from `tab{DOCTYPE}` where buyer_link = %s and status = 'Waiting' for update", link)
	for row in rows:
		frappe.db.set_value(DOCTYPE, row[0], "status", "Withdrawn")
		if row[1]:  # the offer they had said yes to is open again, for as long as it is valid
			frappe.db.set_value("Home Offer", {"name": row[1], "status": "Accepted"}, {"status": "Open", "accepted_on": None})
	return len(rows)


def _tell(doc, owner, code):
	"""The salesperson hears of it at once, in the bell."""
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	if owner and owner not in ("Administrator", "Guest"):
		enqueue_create_notification([owner], {
			"type": "Alert", "document_type": DOCTYPE, "document_name": doc.name,
			"subject": (_("{0} says yes to the offer of home {1}.") if doc.offer else _("{0} asks us to hold home {1}.")).format(frappe.utils.escape_html(doc.buyer_name), code),
		}, dedupe_on=["document_type", "document_name", "subject"])


# ---- the sales team's side ------------------------------------------------------------------------

def _may_decide():
	return bool(plans.open_doctype("Reservation") and frappe.has_permission("Reservation", "create"))


def _customer(lead):
	return frappe.db.get_value("Customer", {"lead_name": lead}) if lead else None


def _quoted_to(offer):
	"""The customer an accepted offer was quoted to: the home is held for them, whatever the number says."""
	return frappe.db.get_value("Home Offer", offer, "customer") if offer else None


@frappe.whitelist()
def requests(company=None):
	"""Those that wait, the one that waits longest first, and those decided lately."""
	fields = ["name", "property_unit", "project", "company", "buyer_link", "offer", "lead", "buyer_name", "mobile", "status", "asked_on", "note", "is_sample_data", "decided_by", "decided_on", "reservation", "reply"]
	# also of a project that is hidden: its buyers keep their pages, so they still wait for an answer (D49)
	filters = company_filters(company_scope(company))
	waiting = frappe.get_list(DOCTYPE, filters={**filters, "status": "Waiting"}, fields=fields, order_by="asked_on asc", limit_page_length=200)
	decided = frappe.get_list(
		DOCTYPE, filters={**filters, "status": ["in", ["Held", "Declined"]], "decided_on": [">=", add_days(nowdate(), -SHOWN_DAYS)]},
		fields=fields, order_by="decided_on desc", limit_page_length=100,
	)
	rows, may = waiting + decided, _may_decide()
	units = {u.name: u for u in frappe.get_all(
		"Property Unit", filters={"name": ["in", list({r.property_unit for r in rows})]}, fields=["name", "unit_code", "status", "status_is_demo", "price_is_demo"],
	)} if rows else {}
	projects = dict(frappe.get_all("Project", filters={"name": ["in", list({r.project for r in rows if r.project})]}, fields=["name", "project_name"], as_list=True)) if rows else {}
	kept = {r.name: r for r in frappe.get_all(
		"Reservation", filters={"name": ["in", [r.reservation for r in rows if r.reservation]]}, fields=["name", "status", "expiry_date"],
	)} if rows else {}
	links = {r.name: r for r in frappe.get_all(
		"Buyer Link", filters={"name": ["in", [r.buyer_link for r in rows if r.buyer_link]]}, fields=["name", "mobile", "email", "owner"],
	)} if rows else {}
	leads = {r.name: r for r in frappe.get_list(
		"Lead", filters={"name": ["in", [r.lead for r in rows if r.lead]]}, fields=["name", "mobile_no", "email_id", "company_name"], limit_page_length=0,
	)} if rows and frappe.has_permission("Lead", "read") else {}
	names = dict(frappe.get_all("User", filters={"name": ["in", list({r.decided_by for r in rows} | {x.owner for x in links.values()} - {None})]}, fields=["name", "full_name"], as_list=True)) if rows else {}
	for r in rows:
		unit = units.get(r.property_unit) or frappe._dict()
		buyer_link._as_it_is(unit)
		link, lead, held = links.get(r.buyer_link) or frappe._dict(), leads.get(r.lead) or frappe._dict(), kept.get(r.reservation)
		r.update({
			"code": unit.unit_code or r.property_unit, "home_status": unit.status, "demo_price": bool(unit.price_is_demo), "project_name": projects.get(r.project) or "",
			"mobile": cstr(r.mobile or link.mobile).lstrip("+") or buyer_link.read_number(lead.mobile_no, r.company) or "", "email": link.email or lead.email_id or "",
			"person": names.get(link.owner) or "", "decided_by_name": names.get(r.decided_by) or "",
			"until": held.expiry_date if held else None, "held_status": held.status if held else None,
			"others": sum(1 for o in waiting if o.property_unit == r.property_unit and o.name != r.name),
			# a home is held for a customer: a buyer who is not one yet becomes one with the hold
			"needs_group": r.status == "Waiting" and not (_quoted_to(r.offer) or _customer(r.lead)), "on_record": _somebody_else(r) if may and r.status == "Waiting" else None, "is_company": bool(lead.company_name),
		})
		r.pop("buyer_link")
	return {"rows": rows, "waiting": len(waiting), "may_decide": may, "first": add_days(nowdate(), 1), "last": add_days(nowdate(), MOST_DAYS), "usual": add_days(nowdate(), 7)}


def _somebody_else(doc):
	"""The name we have on record with the buyer's number, if it is not the name on their page: a number
	can be shared, or mistyped, and a home must not be reserved for the wrong person unseen."""
	same = lambda v: " ".join(cstr(v).split()).casefold()  # noqa: E731
	lead = frappe.db.get_value("Lead", doc.lead, ["lead_name", "company_name"], as_dict=True) if doc.lead and not _quoted_to(doc.offer) else None
	customer = frappe.db.get_value("Customer", {"lead_name": doc.lead}, "customer_name") if lead else None
	if not lead or same(doc.buyer_name) in {same(lead.lead_name), same(customer)}:
		return None
	return customer or lead.lead_name or lead.company_name


def _open(name, home):
	if not _may_decide():
		frappe.throw(_("Only somebody who may reserve homes can answer this."), frappe.PermissionError)
	doc = stored(frappe._dict(doctype=DOCTYPE, name=cstr(name)), "read", lock=True)
	company_scope(doc.company)
	if doc.status != "Waiting":
		frappe.throw(_("This request was already answered, or the buyer took it back."))
	if doc.property_unit != home:
		# they asked for another home while this one was on the screen
		frappe.throw(_("The buyer asks for another home now. Look at the list again."))
	return doc


def _decide(doc, status, reply, **more):
	frappe.db.set_value(DOCTYPE, doc.name, {
		"status": status, "reply": cstr(reply).strip()[:300], "decided_by": frappe.session.user, "decided_on": now_datetime(), **more,
	})


@frappe.whitelist(methods=["POST"])
def approve(name, home=None, until=None, reply=None, customer_group=None, customer_type=None, person=None):
	"""Hold the home for this buyer until a day: a Reservation, made the way every other is. `home` is the
	one on the screen. Where the number belongs to another name, `person` says whom it is for: "Known", the
	person on record, or "New", somebody we do not have yet."""
	doc = _open(name, home)
	try:
		until = getdate(until)
	except Exception:
		until = None
	if not until or not getdate(add_days(nowdate(), 1)) <= until <= getdate(add_days(nowdate(), MOST_DAYS)):
		frappe.throw(_("Hold it for one to {0} days.").format(MOST_DAYS))
	if other := _somebody_else(doc):
		if person not in ("Known", "New"):
			frappe.throw(_("Their number belongs to {0}. Say whom the home is held for.").format(other))
		if person == "New":
			doc.lead = buyer_link.new_lead(doc.buyer_name, cstr(doc.mobile).lstrip("+"), None, frappe.get_doc("Property Unit", doc.property_unit), None, bool(doc.is_sample_data))
			frappe.db.set_value(DOCTYPE, doc.name, "lead", doc.lead, update_modified=False)
	customer = _quoted_to(doc.offer) or _customer(doc.lead)
	if not customer:
		# whoever may reserve a home may make its buyer a customer, which a sales manager's own role leaves out
		from primeos.prime_os.crm_report import _become_customer, _open_lead

		if not customer_group:
			frappe.throw(_("Choose what kind of customer they are."))
		customer = _become_customer(_open_lead(doc.lead), customer_group, customer_type)
	owner = frappe.db.get_value("Buyer Link", doc.buyer_link, "owner") if doc.buyer_link else None
	held = frappe.get_doc({
		"doctype": "Reservation", "property_unit": doc.property_unit, "customer": customer, "reserved_on": nowdate(), "expiry_date": until,
		"sales_agent": frappe.db.get_value("Sales Agent", {"user": owner}) if owner else None,
	}).insert()
	_decide(doc, "Held", reply, reservation=held.name)
	return {"reservation": held.name, "until": held.expiry_date}


@frappe.whitelist(methods=["POST"])
def decline(name, home=None, reply=None):
	"""The home stays on sale, and the buyer's page says so with these words."""
	doc = _open(name, home)
	_decide(doc, "Declined", reply)
	return {"ok": True}
