# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""A home offered to one buyer, on a page of their own (DECISIONS D67): the home, its view, the price, the
payments by date, and the day until which it stands. They can say yes to it, or ask something first.

`terms`, `example`, `make`, `board`, `answer` and `withdraw` are the sales team's. `read`, `opened`, `accept`,
`take_back` and `ask` are the buyer's: each takes the offer's token, signed like a buyer link's. An offer has
a Buyer Link beside it, which gives it the pictures, the walk through the home, the visit to book and the
salesperson to answer to; an offer whose link no longer opens is closed with it.

What was offered is written down once, when it is made, and nothing changes it afterwards. The price is the
list price of the home, or that of a quotation whose discount is settled: never a figure typed here. A demo
price, or the made-up price of a sample home, is never offered to a buyer: a colleague can look at the
example, which is kept nowhere.

Saying yes sells nothing and holds nothing. It writes a Hold Request (sales_pipeline/hold.py), and somebody
who may reserve homes agrees to it or not. What the page says afterwards is read from the records, so it
cannot promise a home that went to somebody else."""

import hmac
import json

import frappe
from frappe import _
from frappe.rate_limiter import rate_limit
from frappe.utils import add_days, add_to_date, cint, cstr, flt, formatdate, getdate, now_datetime, nowdate

from primeos import plans
from primeos.demo import names as demo_names
from primeos.prime_os.access import company_filters, company_scope, stored
from primeos.property import buyer_link, studio

DOCTYPE = "Home Offer"
PAGE = "/prime-os/offer/"
MARK = "o."
DEFAULT_DAYS = 14
MAX_DAYS = 60
LINK_DAYS = 30  # the walk through the home stays open at least this long
MAX_TALK = 30
SHOWN = 200
SETTLED = ("No Discount", "Approved")
# what the page needs of an offer that stands; the others only say what became of it
STANDS = ("Open", "Accepted", "Declined", "Held", "Signed")


# ---- what is offered ------------------------------------------------------------------------------

def _may_offer():
	frappe.has_permission("Buyer Link", "create", throw=True)
	frappe.has_permission(DOCTYPE, "read", throw=True)


def _quotation(name, unit=None):
	"""The quotation an offer is made from, if this colleague may read it and it can be offered as it is."""
	doc = frappe.get_doc("Property Quotation", name)
	doc.check_permission("read")
	if unit and doc.property_unit != unit:
		frappe.throw(_("This quotation is for another home."))
	return doc


def _price(unit, quotation=None):
	"""(the price, why it cannot be offered or "")."""
	price = flt(quotation.final_price if quotation else unit.list_price)
	if cint(unit.price_is_demo) or (quotation and cint(quotation.price_is_demo)):
		why = _("This is a demo price. Put in the real price first, then offer the home.")
	elif cint(unit.is_sample_data) or unit.name in demo_names("Property Unit"):
		why = _("This home is sample data. It cannot be offered to a buyer.")
	elif price <= 0:
		why = _("This home has no price yet.")
	elif quotation and quotation.discount_status not in SETTLED:
		why = _("The discount on this quotation is not approved yet.")
	elif quotation and flt(quotation.quoted_price) != flt(unit.list_price):
		why = _("The list price has changed since this quotation. Write a new one, then offer the home.")
	elif quotation and quotation.status in ("Rejected", "Expired"):
		why = _("This quotation has ended.")
	elif quotation and quotation.valid_till and getdate(quotation.valid_till) < getdate(nowdate()):
		why = _("This quotation was valid until {0}.").format(formatdate(quotation.valid_till))
	elif unit.status != "Available":
		why = _("{0} is {1}. Choose another home.").format(unit.unit_code, _(unit.status))
	else:
		why = ""
	return price, why


def _plans(unit, price):
	if price <= 0 or not frappe.has_permission("Payment Plan Template", "read"):
		return []
	return studio.plans_at(price, frappe.get_list("Payment Plan Template", **studio._templates_for(unit.project)))


def _currency(company):
	return frappe.db.get_value("Company", company, "default_currency")


@frappe.whitelist()
def terms(property_unit=None, quotation=None):
	"""What can be offered for a home today, for the form: the price, the payment plans, and why not."""
	_may_offer()
	quoted = _quotation(quotation) if quotation else None
	unit = studio._home_for_sale(quoted.property_unit if quoted else property_unit)
	price, why = _price(unit, quoted)
	customer = frappe.db.get_value("Customer", quoted.customer, ["customer_name", "mobile_no", "email_id"], as_dict=True) if quoted else None
	return {
		"property_unit": unit.name, "code": unit.unit_code, "price": price or None, "list_price": flt(unit.list_price) or None,
		"currency": _currency(unit.company), "why": why, "demo": bool(unit.price_is_demo or unit.is_sample_data),
		"plans": [{"name": p["name"], "title": p["title"], "rows": p["rows"]} for p in _plans(unit, price)],
		"buyer": {"name": customer.customer_name, "mobile": customer.mobile_no or "", "email": customer.email_id or ""} if customer else None,
		"last": quoted.valid_till if quoted else None,
		# the same home may be offered to two buyers: the first whose yes is agreed to has it
		"others": frappe.db.count(DOCTYPE, {"property_unit": unit.name, "status": ["in", ["Open", "Accepted"]], "valid_until": [">=", nowdate()]}),
	}


def _look(unit, buyer, contact_name, contact_phone, until):
	"""The home as the buyer's page shows it, for a colleague who looks before anything is made."""
	link = frappe._dict(
		name=None, qr=False, family=None, homes=[unit.name], buyer_name=buyer, expires_on=until, show_price=0, payment_plan=None,
		contact_name=contact_name, contact_phone=contact_phone,
	)
	return buyer_link.page_of(link, buyer_link._unit(link), None)


@frappe.whitelist()
def example(property_unit=None, quotation=None, buyer_name=None, days=DEFAULT_DAYS, payment_plan=None, words=None, contact_name=None, contact_phone=None):
	"""The page as a buyer would see it, kept nowhere and sent to nobody. Also with a demo price: it says so."""
	_may_offer()
	quoted = _quotation(quotation) if quotation else None
	unit = studio._home_for_sale(quoted.property_unit if quoted else property_unit)
	price, why = _price(unit, quoted)
	if price <= 0:
		frappe.throw(why)
	plan = next((p for p in _plans(unit, price) if p["name"] == payment_plan), None)
	until = add_days(nowdate(), min(max(cint(days), 0), MAX_DAYS))
	return {
		"open": True, "example": True, "demo": bool(unit.price_is_demo or unit.is_sample_data),
		"offer": {
			"state": "Open", "buyer": cstr(buyer_name).strip()[:100] or _("your buyer"), "price": price, "list_price": flt(unit.list_price), "currency": _currency(unit.company),
			"payments": plan["rows"] if plan else [], "words": cstr(words).strip()[:600],
			"offered_on": nowdate(), "valid_until": until, "days_left": (getdate(until) - getdate(nowdate())).days, "accepted_on": None, "until": None, "reply": "", "talk": [],
		},
		"walk": None, "page": _look(unit, cstr(buyer_name).strip()[:100], cstr(contact_name).strip()[:100], buyer_link.read_number(cstr(contact_phone)[:30], unit.company) or "", until),
	}


@frappe.whitelist(methods=["POST"])
def make(property_unit=None, quotation=None, buyer_name=None, mobile=None, email=None, days=DEFAULT_DAYS, payment_plan=None, words=None, contact_name=None, contact_phone=None):
	"""Offer a home to a buyer. Their page is made; the salesperson sends its link."""
	_may_offer()
	quoted = _quotation(quotation) if quotation else None
	unit = studio._home_for_sale(quoted.property_unit if quoted else property_unit)
	price, why = _price(unit, quoted)
	if why:
		frappe.throw(why)
	days = cint(days)
	# one made on the last day of its quotation ends that day
	least = 0 if quoted and quoted.valid_till and getdate(quoted.valid_till) == getdate(nowdate()) else 1
	if not least <= days <= MAX_DAYS:
		frappe.throw(_("An offer stands for 1 to {0} days.").format(MAX_DAYS))
	until = getdate(add_days(nowdate(), days))
	if quoted and quoted.valid_till and until > getdate(quoted.valid_till):
		frappe.throw(_("The quotation is valid until {0}. The offer cannot stand longer.").format(formatdate(quoted.valid_till)))
	plan = None
	if payment_plan:
		plan = next((p for p in _plans(unit, price) if p["name"] == payment_plan), None)
		if not plan:
			frappe.throw(_("Choose a payment plan of this project."))
	number = buyer_link.whatsapp_number(mobile, unit.company)
	if not number:
		# a yes has to reach somebody we can call back
		frappe.throw(_("Give the buyer's phone number."))
	link = buyer_link.create(
		unit.name, buyer_name, mobile=mobile, email=email, days=max(days, LINK_DAYS), contact_name=contact_name, contact_phone=contact_phone,
	)
	customer = quoted.customer if quoted else None
	lead = frappe.db.get_value("Customer", customer, "lead_name") if customer else None
	lead = lead or buyer_link.known_lead(number, None, unit.company)
	if not lead and not customer:
		lead = buyer_link.new_lead(link["buyer_name"], number, link["email"], unit, frappe.session.user, False)
	doc = frappe.get_doc({
		"doctype": DOCTYPE, "property_unit": unit.name, "project": unit.project, "company": unit.company, "buyer_link": link["name"],
		"lead": lead, "customer": customer, "quotation": quoted.name if quoted else None, "buyer_name": link["buyer_name"],
		"status": "Open", "offered_on": nowdate(), "valid_until": until, "currency": _currency(unit.company), "price": price, "list_price": flt(unit.list_price),
		"plan_title": plan["title"] if plan else "", "payments": frappe.as_json(plan["rows"], indent=None) if plan else "", "words": cstr(words).strip()[:600],
	}).insert(ignore_permissions=True)
	return _rows([doc])[0]


# ---- what became of it ----------------------------------------------------------------------------

def _states(offers):
	"""{offer: (state, until, reply, whether its price still stands)}, from the offer, the request it became
	and the reservations.

	Open, Accepted (the team has not answered yet), Declined, Held (reserved for this buyer), Signed,
	Taken (the home is no longer free), Ended (its day has passed), Withdrawn."""
	if not offers:
		return {}
	homes = list({o.property_unit for o in offers})
	units = {u.name: u for u in frappe.get_all("Property Unit", filters={"name": ["in", homes]}, fields=["name", "status", "status_is_demo"])}
	for unit in units.values():
		buyer_link._as_it_is(unit)
	kept = frappe.get_all(
		"Reservation", filters={"property_unit": ["in", homes], "status": ["in", ["Active", "Converted"]]},
		fields=["name", "property_unit", "customer", "customer.lead_name as lead", "customer.mobile_no as mobile", "company", "status", "expiry_date"], order_by="`tabReservation`.creation desc", limit_page_length=0,
	)
	for r in kept:
		r.number = buyer_link.read_number(r.mobile, r.company) if r.mobile else ""
	numbers = {r.name: cstr(r.mobile).lstrip("+") for r in frappe.get_all(
		"Buyer Link", filters={"name": ["in", [o.buyer_link for o in offers if o.buyer_link]]}, fields=["name", "mobile"],
	)} if kept else {}
	asked = {}
	for r in frappe.get_all(
		"Hold Request", filters={"offer": ["in", [o.name for o in offers]], "status": ["!=", "Withdrawn"]}, fields=["offer", "status", "reply", "reservation"],
		order_by="asked_on desc, creation desc", limit_page_length=0,
	):
		asked.setdefault(r.offer, r)
	today, out = getdate(nowdate()), {}
	for o in offers:
		ask, unit = asked.get(o.name) or frappe._dict(), units.get(o.property_unit) or frappe._dict()
		mine = next((r for r in kept if r.property_unit == o.property_unit and (
			r.name == ask.reservation or (o.customer and r.customer == o.customer) or (o.lead and r.lead == o.lead) or (r.number and r.number == numbers.get(o.buyer_link))
		)), None)
		until, reply, over = None, "", getdate(o.valid_until) < today
		if o.status == "Withdrawn":
			state = "Withdrawn"
		elif mine and mine.status == "Converted":
			state = "Signed"
		elif mine:
			state, reply = "Held", cstr(ask.reply) if ask.status == "Held" else ""
			until = mine.expiry_date if mine.expiry_date and getdate(mine.expiry_date) >= today else None
		elif unit.status != "Available":
			state = "Taken"
		elif o.status == "Accepted" and ask.status == "Waiting":
			state = "Accepted"
		elif o.status == "Accepted" and ask.status == "Declined" and not over:
			state, reply = "Declined", cstr(ask.reply)
		else:
			state = "Ended" if over else "Open"
		# a home kept or sold at another price, after the offer had ended, does not bring its price back
		out[o.name] = (state, until, reply, state in STANDS and (not over or state == "Accepted" or ask.status == "Held"))
	return out


def _talk(offer):
	try:
		said = json.loads(offer.talk or "[]")
	except ValueError:
		return []
	return said if isinstance(said, list) else []


# ---- the buyer's side -----------------------------------------------------------------------------

def token_of(name):
	return f"{MARK}{name}-{buyer_link._signature(MARK + name)}"


def _offer(token, lock=False):
	"""(the offer, its buyer link) a token opens, or (None, None)."""
	name, _dash, signature = cstr(token if isinstance(token, str) else "").rpartition("-")
	if not name.startswith(MARK) or not hmac.compare_digest(signature.encode(), buyer_link._signature(name).encode()):
		return None, None
	offer = frappe.db.get_value(DOCTYPE, name[len(MARK):], "*", as_dict=True, for_update=lock)
	link = buyer_link._link(buyer_link.token_of(offer.buyer_link)) if offer and offer.buyer_link else None
	return (offer, link) if link else (None, None)


def _shown(offer, link):
	"""The offer as its page shows it now. One that no longer stands shows no price."""
	state, until, reply, stands = _states([offer])[offer.name]
	out = {
		"state": state, "buyer": offer.buyer_name, "offered_on": offer.offered_on, "valid_until": offer.valid_until,
		"days_left": (getdate(offer.valid_until) - getdate(nowdate())).days, "accepted_on": offer.accepted_on if state in ("Accepted", "Declined", "Held") else None,
		"until": until, "reply": reply, "talk": [{k: t.get(k) for k in ("us", "name", "words", "on")} for t in _talk(offer)],
	}
	if stands:
		out.update({
			"price": flt(offer.price), "list_price": flt(offer.list_price), "currency": offer.currency, "payments": json.loads(offer.payments) if offer.payments else [], "words": offer.words or "",
		})
	return out


@frappe.whitelist(allow_guest=True)
def read(token=None):
	offer, link = _offer(token)
	unit = buyer_link._unit(link) if offer else None
	if not unit:
		return {"open": False}
	walk = buyer_link.token_of(link.name)
	return {"open": True, "example": False, "demo": False, "offer": _shown(offer, link), "walk": buyer_link.PAGE + walk, "page": buyer_link.page_of(link, unit, walk)}


@frappe.whitelist(allow_guest=True, methods=["POST"])
def opened(token=None):
	"""The page says it has been opened. A colleague looking at it, signed in, is not the buyer."""
	offer, _link = _offer(token)
	if offer and frappe.session.user == "Guest":
		now = now_datetime()
		frappe.db.sql(
			f"""update `tab{DOCTYPE}` set opens = opens + 1, first_opened = ifnull(first_opened, %(now)s), last_opened = %(now)s
			where name = %(name)s and (last_opened is null or last_opened < %(before)s)""",
			{"now": now, "name": offer.name, "before": add_to_date(now, minutes=-buyer_link.SAME_VISIT_MINUTES)},
		)
	return {"ok": True}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=20, seconds=60 * 60)
def accept(token=None):
	"""The buyer says yes. It waits, as a request to hold the home, for somebody who may reserve homes."""
	offer, link = _offer(token, lock=True)
	unit = buyer_link._unit(link) if offer else None
	if not unit:
		return {"open": False}
	if frappe.session.user != "Guest":
		return {"open": True, "kept": False, "offer": _shown(offer, link)}
	state = _states([offer])[offer.name][0]
	if state not in ("Open", "Declined"):
		# two taps, or something that changed while the page was open: it shows what is so now
		return {"open": True, "kept": state in ("Accepted", "Held", "Signed"), "offer": _shown(offer, link)}
	_say_yes(offer, link, unit, _("Says yes to the offer: {0}, valid until {1}."))
	return {"open": True, "kept": True, "offer": _shown(offer, link)}


def _say_yes(offer, link, unit, words, note=""):
	from primeos.sales_pipeline import hold

	words = words.format(f"{offer.currency} {flt(offer.price):,.0f}", formatdate(offer.valid_until))
	hold.place(link, unit, cstr(link.mobile).lstrip("+"), " ".join(filter(None, [words, cstr(note).strip()])), offer)
	offer.update({"status": "Accepted", "accepted_on": offer.accepted_on or now_datetime()})
	frappe.db.set_value(DOCTYPE, offer.name, {"status": offer.status, "accepted_on": offer.accepted_on})


def asked_to_hold(link, unit, note):
	"""The buyer asks for the home on the page of the walk, which has no word of the offer that goes with it:
	where that stands, this is their yes to it. False where there is none."""
	name = frappe.db.get_value(DOCTYPE, {"buyer_link": link.name, "property_unit": unit.name})
	offer = frappe.db.get_value(DOCTYPE, name, "*", as_dict=True, for_update=True) if name else None
	if not offer or _states([offer])[name][0] not in ("Open", "Accepted", "Declined"):
		return False
	_say_yes(offer, link, unit, _("Asks for the home, offered at {0}, valid until {1}."), note)
	return True


def promised(reservation):
	"""The price a home was offered at, where this reservation is our answer to the buyer's yes. Nobody typed
	it: it was the list price of the day, or a discount somebody had approved. So the agreement may be drawn
	up at it, whatever the price list says by then."""
	held = frappe.db.get_value("Hold Request", {"reservation": reservation, "status": "Held", "offer": ["is", "set"]}, ["offer", "property_unit"], as_dict=True) if reservation else None
	return flt(frappe.db.get_value(DOCTYPE, {"name": held.offer, "property_unit": held.property_unit, "status": "Accepted"}, "price")) if held else 0


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=20, seconds=60 * 60)
def take_back(token=None):
	"""They think again, before anybody here has answered. The offer stands until its day."""
	from primeos.sales_pipeline import hold

	offer, link = _offer(token, lock=True)
	if not offer:
		return {"open": False}
	kept = frappe.session.user == "Guest" and _states([offer])[offer.name][0] == "Accepted"
	# somebody may have agreed to it in between
	kept = kept and hold.let_go(link.name)
	if kept:
		offer.update({"status": "Open", "accepted_on": None})
	return {"open": True, "kept": kept, "offer": _shown(offer, link)}


@frappe.whitelist(allow_guest=True, methods=["POST"])
@rate_limit(limit=20, seconds=60 * 60)
def ask(token=None, words=None):
	"""A question about the offer, for the salesperson to answer on the page or by phone."""
	offer, link = _offer(token, lock=True)
	if not offer:
		return {"open": False}
	words = cstr(words).strip()[:500]
	if not words:
		frappe.throw(_("Write your question."))
	if frappe.session.user != "Guest":
		return {"open": True, "kept": False, "offer": _shown(offer, link)}
	talk = _talk(offer)
	if len(talk) >= MAX_TALK:
		frappe.throw(_("Please call us about this home."))
	talk.append({"us": False, "name": offer.buyer_name, "words": words, "on": cstr(now_datetime())[:16]})
	offer.talk = frappe.as_json(talk, indent=None)
	values = {"talk": offer.talk, "waiting": 1}
	if not offer.waiting:
		values["asked_on"] = now_datetime()
	frappe.db.set_value(DOCTYPE, offer.name, values)
	_tell(offer, link)
	return {"open": True, "kept": True, "offer": _shown(offer, link)}


def _tell(offer, link):
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	if link.owner and link.owner not in ("Administrator", "Guest") and frappe.db.get_value("User", link.owner, "enabled"):
		enqueue_create_notification([link.owner], {
			"type": "Alert", "document_type": DOCTYPE, "document_name": offer.name,
			"subject": _("{0} asks about the offer of home {1}.").format(
				frappe.utils.escape_html(offer.buyer_name), frappe.db.get_value("Property Unit", offer.property_unit, "unit_code"),
			),
		}, dedupe_on=["document_type", "document_name", "subject"])


def preview(path):
	"""What WhatsApp shows of the link: the project and its picture. Never the buyer's name, nor the price."""
	if not path.startswith(PAGE):
		return None
	out = {"share_title": _("An offer for you"), "share_text": "", "share_image": ""}
	offer, link = _offer(path[len(PAGE):].strip("/"))
	unit = buyer_link._unit(link) if offer else None
	if unit:
		project = frappe.db.get_value("Project", unit.project, "project_name") if unit.project else ""
		out["share_title"] = _("Your home at {0}").format(project) if project else _("Your home")
		out["share_text"] = _("An offer prepared for you.")
		cover = next((m["url"] for m in buyer_link._shown(link, unit, "")[0] if m["view_type"] == "Photo"), "")
		if cover.startswith("/files/"):
			out["share_image"] = frappe.utils.get_url(cover)
	return out


# ---- the sales team's side ------------------------------------------------------------------------

def _rows(offers):
	states = _states(offers)
	links = {r.name: r for r in frappe.get_all(
		"Buyer Link", filters={"name": ["in", [o.buyer_link for o in offers if o.buyer_link]]}, fields=["name", "mobile", "email", "owner", "contact_name", "expires_on", "switched_off"],
	)} if offers else {}
	units = {u.name: u for u in frappe.get_all("Property Unit", filters={"name": ["in", list({o.property_unit for o in offers})]}, fields=["name", "unit_code", "list_price"])} if offers else {}
	projects = dict(frappe.get_all("Project", filters={"name": ["in", list({o.project for o in offers if o.project})]}, fields=["name", "project_name"], as_list=True)) if offers else {}
	people = dict(frappe.get_all("User", filters={"name": ["in", list({r.owner for r in links.values()})]}, fields=["name", "full_name"], as_list=True)) if links else {}
	out = []
	for o in offers:
		link, unit = links.get(o.buyer_link) or frappe._dict(), units.get(o.property_unit) or frappe._dict()
		state, until, reply, _stands = states[o.name]
		works = bool(link) and not link.switched_off and getdate(link.expires_on) >= getdate(nowdate())
		out.append({
			"name": o.name, "buyer": o.buyer_name, "property_unit": o.property_unit, "code": unit.unit_code or o.property_unit, "project": o.project, "project_name": projects.get(o.project) or "",
			"price": flt(o.price), "currency": o.currency, "plan": o.plan_title or "", "offered_on": o.offered_on, "valid_until": o.valid_until,
			"days_left": (getdate(o.valid_until) - getdate(nowdate())).days,
			# what the home is listed at today, where that is no longer what it was when it was offered
			"list_price_now": flt(unit.list_price) if flt(unit.list_price) != flt(o.list_price) else None,
			"state": state, "until": until, "reply": reply, "waiting": bool(o.waiting), "talk": _talk(o),
			"opens": cint(o.opens), "last_opened": o.last_opened, "mobile": cstr(link.mobile).lstrip("+"), "email": link.email or "",
			"person": people.get(link.owner) or "", "contact": link.contact_name or "", "path": PAGE + token_of(o.name) if works and state != "Withdrawn" else None,
		})
	return out


@frappe.whitelist()
def board(company=None):
	"""The offers made, those with something to answer first."""
	rows = frappe.get_list(
		DOCTYPE, filters=company_filters(company_scope(company)), fields=["*"], order_by="waiting desc, creation desc", limit_page_length=SHOWN,
	)
	return {"rows": _rows(rows), "waiting": sum(1 for r in rows if r.waiting)}


def _mine(name):
	doc = stored(frappe._dict(doctype=DOCTYPE, name=cstr(name)), "read", lock=True)
	company_scope(doc.company)
	_may_offer()
	return doc


@frappe.whitelist(methods=["POST"])
def answer(name, words=None):
	"""Answer on the buyer's page; without words, it was answered by phone or in a message."""
	doc = _mine(name)
	words, values = cstr(words).strip()[:1000], {"waiting": 0}
	if words:
		who = frappe.db.get_value("User", frappe.session.user, "full_name")
		values["talk"] = doc.talk = frappe.as_json([*_talk(doc), {"us": True, "name": who, "words": words, "on": cstr(now_datetime())[:16]}], indent=None)
	elif not doc.waiting:
		frappe.throw(_("Write your answer."))
	frappe.db.set_value(DOCTYPE, doc.name, values)
	doc.waiting = 0
	return _rows([doc])[0]


@frappe.whitelist(methods=["POST"])
def withdraw(name):
	"""Take an offer back. Its page then says so, without the price."""
	doc = _mine(name)
	if doc.status == "Withdrawn":
		return _rows([doc])[0]
	# read under a lock: the buyer may be saying yes at this moment
	if doc.status == "Accepted" and frappe.db.sql("select name from `tabHold Request` where offer = %s and status = 'Waiting' for update", doc.name):
		frappe.throw(_("The buyer has said yes. Answer them under Hold requests first."))
	frappe.db.set_value(DOCTYPE, doc.name, {"status": "Withdrawn", "waiting": 0})
	doc.status, doc.waiting = "Withdrawn", 0
	return _rows([doc])[0]


def forget(filters):
	"""The offers go with the home, the page or the person they were about."""
	gone = frappe.get_all(DOCTYPE, filters=filters, pluck="name")
	if gone:
		frappe.db.set_value("Hold Request", {"offer": ["in", gone]}, "offer", None, update_modified=False)
		frappe.db.delete(DOCTYPE, {"name": ["in", gone]})


def forget_customer(doc, method=None):
	"""A customer who is deleted takes their offers along, but for one that is also about a lead we keep."""
	forget({"customer": doc.name, "lead": ["is", "not set"]})
	frappe.db.set_value(DOCTYPE, {"customer": doc.name}, "customer", None, update_modified=False)
