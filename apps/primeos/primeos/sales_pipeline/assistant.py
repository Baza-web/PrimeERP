# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""The sales assistant on My Workspace (DECISIONS D47): which buyers a salesperson should contact
today, the most pressing first, and why.

These are plain rules over records the business keeps already; no AI model is asked and nothing is
sent. Each rule below gives a reason with a rank. One buyer has one place in the list, by their
strongest reason, a little higher when there are several or when they were warm at the last meeting.

A buyer somebody was in touch with today leaves the list until tomorrow, unless they did something
since: asked for a visit, or opened their page again. A buyer nobody looks after (no owner, or one who
left, or one who came in from a QR code) is shown to the sales manager."""

import frappe
from frappe import _
from frappe.utils import add_days, cint, cstr, get_datetime, getdate, now_datetime, nowdate

from primeos import plans
from primeos.demo import names as demo_names
from primeos.prime_os.access import allowed_companies, company_filters, company_scope
from primeos.property.buyer_link import GONE, _as_it_is
from primeos.sales_pipeline import follow_up

CONTACT = "Buyer Contact"
SHOWN = 25
READ = 2000  # records of one kind looked at
OFFER_ENDS = 3  # an offer that ends within this many days, without a yes, is a reason to call
OPENED = 2  # days a page opened by the buyer stays a reason
PASSED = 14  # days a visit asked for and never confirmed stays a reason
QUIET, LONG_QUIET = 14, 90  # days with no contact written down
WARM = {"Hot": 12, "Warm": 5}
FOLLOW = {"Next step": 90, "Written answers": 88, "Thank-you": 72, "Call": 62, "Weekly update": 30}
NEW = ("Lead", "Open")
CALLS = ("Call", "Video call")


class _Day:
	"""Who is asking, for which companies, and whose buyers they see."""

	def __init__(self, company, everyone):
		self.scope, self.me = company_scope(company), frappe.session.user
		self.manager, self.everyone = follow_up.is_manager(), bool(everyone)
		self.now, self.today = now_datetime(), getdate(nowdate())
		self.known = {}

	def only(self, field):
		"""A salesperson's own records are chosen in the query, so that no limit is spent on the
		records of others. A manager's are chosen after, by who looks after each."""
		return {} if self.manager or self.everyone else {field: self.me}

	def person(self, user, company):
		"""Who looks after it: "" for nobody, and for somebody who is no longer here or may not see it."""
		if user == self.me:
			return user
		if not user or user in ("Administrator", "Guest"):
			return ""
		if user not in self.known:
			here = frappe.db.get_value("User", user, "enabled") and frappe.has_permission("Lead", "read", user=user)
			self.known[user] = (bool(here), allowed_companies(user) if here else None)
		here, companies = self.known[user]
		return user if here and (companies is None or company in companies) else ""

	def mine(self, person):
		return self.everyone or person == self.me or (self.manager and not person)


def _can(doctype):
	return plans.open_doctype(doctype) and frappe.db.table_exists(doctype) and frappe.has_permission(doctype, "read")


def _list(doctype, scope, filters, fields, order_by):
	return frappe.get_list(
		doctype, filters={**filters, **company_filters(scope)}, fields=["name", "company", *fields], order_by=order_by, limit_page_length=READ,
	) if _can(doctype) else []


def _named(doctype, field, names):
	names = {n for n in names if n}
	return dict(frappe.get_all(doctype, filters={"name": ["in", list(names)]}, fields=["name", field], as_list=True)) if names else {}


def _ago(days):
	return _("today") if days <= 0 else _("yesterday") if days == 1 else _("{0} days ago").format(days)


def _late(days):
	return "" if days <= 0 else _("one day late") if days == 1 else _("{0} days late").format(days)


def _on(date, today):
	left = (getdate(date) - today).days
	return _("today") if left == 0 else _("tomorrow") if left == 1 else _("on {0}").format(getdate(date).strftime("%-d %b"))


def _time(value, today):
	return _("{0} at {1}").format(_on(value, today), get_datetime(value).strftime("%H:%M"))


# ---- the reasons ---------------------------------------------------------------------------------
# each gives: buyer (doctype, name), company, user (whose buyer it is), rank, why, kind, since (when the
# buyer did it, if they did), and what a message about it needs

def _visits(day):
	rows = _list(
		"Site Visit", day.scope, {"status": ["in", ["Requested", "Scheduled"]], "scheduled_on": ["between", [add_days(day.today, -PASSED), add_days(day.today, 366)]]},
		["lead", "property_unit", "project", "status", "scheduled_on", "requested_on", "conducted_by", "creation", "is_sample_data"], "scheduled_on asc",
	)
	agents, owners = _named("Sales Agent", "user", {r.conducted_by for r in rows}), _named("Lead", "lead_owner", {r.lead for r in rows})
	for r in rows:
		if not r.lead:
			continue
		away, over = (getdate(r.scheduled_on) - day.today).days, get_datetime(r.scheduled_on) < day.now
		base = {
			"record": r.name, "buyer": ("Lead", r.lead), "company": r.company, "user": day.person(agents.get(r.conducted_by), r.company) or owners.get(r.lead), "route": "sales-pipeline",
			"unit": r.property_unit, "project": r.project, "when": cstr(r.scheduled_on), "sample": bool(r.is_sample_data),
		}
		if r.status == "Requested" and over:
			# the day they asked for has gone: it is not proposed again
			yield {
				**base, "rank": 95 + max(-6, away), "kind": "visit_passed", "since": r.requested_on or r.creation,
				"why": _("Asked for a visit on {0}. That time has passed: agree a new one.").format(getdate(r.scheduled_on).strftime("%-d %b")),
			}
		elif r.status == "Requested":
			yield {**base, "rank": 95, "kind": "visit_asked", "since": r.requested_on or r.creation, "why": _("Asked for a visit {0}. Confirm it.").format(_time(r.scheduled_on, day.today))}
		elif away <= 1 and not over:
			yield {**base, "rank": 100 - away * 8, "kind": "visit", "why": _("Visit {0}.").format(_time(r.scheduled_on, day.today))}


def _follow_ups(day):
	rows = _list(
		follow_up.DOCTYPE, day.scope, {"status": "Open", "due_on": ["<=", day.today], **day.only("salesperson")},
		["lead", "project", "kind", "about", "salesperson", "due_on"], "due_on desc",
	)
	for r in rows:
		late = (day.today - getdate(r.due_on)).days
		what = {
			"Next step": r.about, "Written answers": _("You promised answers in writing."), "Thank-you": _("Thank them for the meeting."),
			"Call": _("Call them, as planned after your meeting."), "Weekly update": _("Send one useful update."),
		}[r.kind]
		yield {
			"record": r.name, "buyer": ("Lead", r.lead), "company": r.company, "user": r.salesperson, "rank": FOLLOW[r.kind] + min(late, 6), "kind": "follow_up", "route": "meetings",
			"why": cstr(what).strip().rstrip(".") + (f", {_late(late)}." if late > 0 else "."), "project": r.project,
			"task": {"name": r.name, "kind": r.kind, "about": r.about},
		}


def _new_leads(day):
	rows = _list("Lead", day.scope, {"status": ["in", NEW], **day.only("lead_owner")}, ["lead_owner", "prime_project", "creation"], "creation desc")
	answered = _answered([r.name for r in rows])
	for r in rows:
		if r.name in answered:
			continue
		age = (day.today - getdate(r.creation)).days
		yield {
			"record": r.name, "buyer": ("Lead", r.name), "company": r.company, "user": r.lead_owner, "rank": 80 if age <= 1 else 70 if age <= 3 else 50 if age <= 14 else 34, "kind": "new",
			"route": "crm", "project": r.prime_project, "why": _("New enquiry from {0}, not answered yet.").format(_ago(age)),
		}


def _answered(leads):
	"""Those somebody has dealt with, whoever it was and whatever the status still says."""
	if not leads:
		return set()
	out = set(frappe.get_all("Client Meeting", filters={"lead": ["in", leads]}, pluck="lead"))
	out.update(frappe.get_all("Site Visit", filters={"lead": ["in", leads], "status": ["in", ["Scheduled", "Completed"]]}, pluck="lead"))
	out.update(frappe.get_all(CONTACT, filters={"about_type": "Lead", "about": ["in", leads], "reached": 1}, pluck="about"))
	out.update(lead for lead, _day in _quoted(leads))
	return out


def _quoted(leads):
	"""(lead, day) of each quotation, made out to the lead or to the customer they became."""
	became = dict(frappe.get_all("Customer", filters={"lead_name": ["in", leads]}, fields=["name", "lead_name"], as_list=True))
	rows = frappe.get_all("Property Quotation", filters={"lead": ["in", leads]}, fields=["lead", "creation"], as_list=True)
	if became:
		rows += tuple((became[c], d) for c, d in frappe.get_all("Property Quotation", filters={"customer": ["in", list(became)]}, fields=["customer", "creation"], as_list=True))
	return rows


def _running_out(day):
	"""Holds and quotations near their last day."""
	soon = ["between", [day.today, add_days(day.today, 3)]]
	holds = _list("Reservation", day.scope, {"status": "Active", "expiry_date": soon}, ["customer", "property_unit", "sales_agent", "expiry_date", "owner"], "expiry_date asc")
	offers = _list(
		"Property Quotation", day.scope, {"status": ["in", ["Draft", "Sent"]], "valid_till": soon}, ["customer", "lead", "property_unit", "owner", "valid_till", "status", "discount_status"], "valid_till asc",
	)
	taken = set(frappe.get_all("Reservation", filters={"quotation": ["in", [r.name for r in offers]], "status": ["in", ["Active", "Converted"]]}, pluck="quotation")) if offers else set()
	# a home that has gone to somebody is not offered again
	free = _named("Property Unit", "status", {r.property_unit for r in offers})
	offers = [r for r in offers if r.name not in taken and free.get(r.property_unit) == "Available"]
	agents = _named("Sales Agent", "user", {r.sales_agent for r in holds})
	was = _named("Customer", "lead_name", {r.customer for r in (*holds, *offers)})
	asked = {n for n in (*was.values(), *(r.lead for r in offers)) if n}
	leads = dict(frappe.get_list("Lead", filters={"name": ["in", list(asked)]}, fields=["name", "company"], as_list=True, limit_page_length=0)) if asked else {}
	codes = _named("Property Unit", "unit_code", {r.property_unit for r in (*holds, *offers)})

	def who(r):
		# the lead they were, only where it is this company's and may be opened: the customer else
		lead = next((n for n in (r.get("lead"), was.get(r.customer)) if n and leads.get(n) == r.company), None)
		return ("Lead", lead) if lead else ("Customer", r.customer)

	for r in holds:
		yield {
			"record": r.name, "buyer": who(r), "company": r.company, "user": agents.get(r.sales_agent) or r.owner, "rank": 86 - (getdate(r.expiry_date) - day.today).days * 2, "kind": "hold",
			"route": "sales-pipeline", "unit": r.property_unit, "when": cstr(r.expiry_date),
			"why": _("The hold on home {0} ends {1}.").format(codes.get(r.property_unit) or r.property_unit, _on(r.expiry_date, day.today)),
		}
	for r in offers:
		if r.discount_status in ("Pending Approval", "Rejected"):
			kind = "offer_waits"
			why = _("The discount asked for home {0} is not decided yet, and the quotation runs out {1}.") if r.discount_status == "Pending Approval" else _("The discount asked for home {0} was refused, and the quotation runs out {1}.")
		elif r.status == "Sent":
			kind, why = "offer", _("The quotation for home {0} runs out {1}.")
		else:
			kind, why = "offer_draft", _("The quotation for home {0} is not marked as sent, and runs out {1}.")
		yield {
			"record": r.name, "buyer": who(r), "company": r.company, "user": r.owner, "rank": 68 - (getdate(r.valid_till) - day.today).days * 2, "kind": kind,
			"route": "sales-pipeline", "unit": r.property_unit, "when": cstr(r.valid_till),
			"why": why.format(codes.get(r.property_unit) or r.property_unit, _on(r.valid_till, day.today)),
		}


def _opened(day):
	"""Buyers who looked at the private page sent to them."""
	rows = _list(
		"Buyer Link", day.scope, {"switched_off": 0, "expires_on": [">=", day.today], "last_opened": [">=", add_days(day.today, -OPENED + 1)], **day.only("owner")},
		["buyer_name", "mobile", "email", "property_unit", "project", "opens", "last_opened", "owner", "favourites", "favourites_on"], "last_opened desc",
	)
	loved = {r.name: [h for h in cstr(r.favourites).split("\n") if h] for r in rows}
	codes, leads = _named("Property Unit", "unit_code", {r.property_unit for r in rows}.union(*loved.values())), _leads_of(rows)
	# a home that has been sold since is not talked about any more
	sold = set(frappe.get_all("Property Unit", filters={"name": ["in", list(codes)], "status": ["in", list(GONE)], "status_is_demo": 0}, pluck="name")) if codes else set()
	for r in rows:
		still = [h for h in loved[r.name] if h in codes and h not in sold]
		homes = [codes[h] for h in still]
		if homes:
			yield {
				"buyer": ("Lead", leads[r.name]) if leads.get(r.name) else ("Buyer Link", r.name), "company": r.company, "user": r.owner,
				"rank": 84, "kind": "loved", "route": "studio", "unit": still[0], "project": r.project, "since": max(get_datetime(r.last_opened), get_datetime(r.favourites_on)),
				"why": _("Put a heart on {0} on the page you sent.").format(_("home {0}").format(homes[0]) if len(homes) == 1 else _("homes {0}").format(", ".join(homes))),
			}
			continue
		times = _("once") if cint(r.opens) <= 1 else _("{0} times").format(r.opens)
		yield {
			"buyer": ("Lead", leads[r.name]) if leads.get(r.name) else ("Buyer Link", r.name), "company": r.company, "user": r.owner,
			"rank": 76 if cint(r.opens) > 1 else 66, "kind": "opened", "route": "studio", "unit": r.property_unit, "project": r.project, "since": r.last_opened,
			"why": _("Opened the page you sent for home {0}: {1}, last {2}.").format(
				codes.get(r.property_unit) or r.property_unit, times, _ago((day.today - getdate(r.last_opened)).days),
			),
		}


def _holds_asked(day):
	"""Buyers who asked on their page for a home to be held."""
	rows = _list(
		"Hold Request", day.scope, {"status": "Waiting"}, ["lead", "buyer_link", "property_unit", "project", "asked_on", "is_sample_data"], "asked_on asc",
	)
	if not rows:
		return
	codes, senders = _named("Property Unit", "unit_code", {r.property_unit for r in rows}), _named("Buyer Link", "owner", {r.buyer_link for r in rows})
	owners = _named("Lead", "lead_owner", {r.lead for r in rows})
	for r in rows:
		if r.lead:
			yield {
				"record": r.name, "buyer": ("Lead", r.lead), "company": r.company, "user": day.person(senders.get(r.buyer_link), r.company) or owners.get(r.lead), "rank": 98,
				"kind": "hold_asked", "route": "sales-pipeline?tab=holds", "unit": r.property_unit, "project": r.project, "since": r.asked_on, "sample": bool(r.is_sample_data),
				"why": _("Asked us to hold home {0} {1}. Say yes or no.").format(codes.get(r.property_unit) or r.property_unit, _ago((day.today - getdate(r.asked_on)).days)),
			}


def _offers(day):
	"""Buyers with a question about their offer, and offers that soon end without a yes."""
	from primeos.property.offer import _states

	rows = _list(
		"Home Offer", day.scope, {"status": ["in", ["Open", "Accepted"]]},
		["status", "lead", "customer", "buyer_link", "property_unit", "project", "waiting", "asked_on", "valid_until", "opens", "last_opened"], "waiting desc, valid_until desc",
	)
	if not rows:
		return
	codes, senders, states = _named("Property Unit", "unit_code", {r.property_unit for r in rows}), _named("Buyer Link", "owner", {r.buyer_link for r in rows}), _states(rows)
	for r in rows:
		buyer = ("Lead", r.lead) if r.lead else ("Customer", r.customer) if r.customer else None
		if not buyer:
			continue
		home, state = codes.get(r.property_unit) or r.property_unit, states[r.name][0]
		of = {
			"record": r.name, "buyer": buyer, "company": r.company, "user": day.person(senders.get(r.buyer_link), r.company),
			"route": "sales-pipeline?tab=offers", "unit": r.property_unit, "project": r.project,
		}
		if r.waiting:
			yield {**of, "rank": 97, "kind": "offer_asked", "since": r.asked_on, "why": _("Asked about the offer of home {0} {1}. Answer them.").format(home, _ago((day.today - getdate(r.asked_on)).days))}
		left = (getdate(r.valid_until) - day.today).days
		if state == "Open" and left <= OFFER_ENDS:
			seen = _("They have opened it.") if r.opens else _("They have not opened it yet.")
			yield {**of, "rank": 88, "kind": "offer_ending", "when": cstr(r.valid_until), "since": r.last_opened, "why": " ".join([
				(_("Their offer of home {0} ends today.") if not left else _("Their offer of home {0} ends tomorrow.") if left == 1 else _("Their offer of home {0} ends in {1} days.")).format(home, left), seen,
			])}


def _family(day):
	"""Buyers whose family said on their page what they think."""
	given = frappe.get_all(
		"Family Opinion", filters={"given_on": [">=", add_days(day.today, -OPENED + 1)], **company_filters(day.scope)}, pluck="buyer_link", distinct=True, order_by="buyer_link", limit_page_length=READ,
	) if _can("Buyer Link") else []
	rows = _list(
		"Buyer Link", day.scope, {"name": ["in", given], "switched_off": 0, "expires_on": [">=", day.today], **day.only("owner")},
		["mobile", "email", "project", "owner"], "creation desc",
	) if given else []
	leads = _leads_of(rows)
	# who spoke lately chooses the buyers; what is said of them is everything their family said
	given = frappe.get_all(
		"Family Opinion", filters={"buyer_link": ["in", [r.name for r in rows]]}, fields=["buyer_link", "property_unit", "person", "opinion", "given_on"],
		order_by="given_on asc", limit_page_length=0,
	) if rows else []
	homes = {u.name: _as_it_is(u) or u for u in frappe.get_all(
		"Property Unit", filters={"name": ["in", list({g.property_unit for g in given})]}, fields=["name", "unit_code", "status", "status_is_demo"],
	)} if given else {}
	for r in rows:
		told = [g for g in given if g.buyer_link == r.name]
		if not told:
			continue
		hearts = [g.property_unit for g in told if g.opinion == "Love it"]
		loved = list(dict.fromkeys(h for h in hearts if h in homes and homes[h].status not in GONE))
		people = len({g.person for g in told})
		yield {
			"buyer": ("Lead", leads[r.name]) if leads.get(r.name) else ("Buyer Link", r.name), "company": r.company, "user": r.owner, "rank": 82, "kind": "family", "route": "studio",
			"unit": loved[0] if loved else told[-1].property_unit, "project": r.project, "since": told[-1].given_on,
			"why": " ".join([
				_("One person in their family gave an opinion.") if people == 1 else _("{0} people in their family gave their opinion.").format(people),
				_("They love {0}.").format(", ".join(homes[h].unit_code for h in loved)) if loved
				else _("The one they loved is sold: offer another.") if hearts else _("Nobody loves one yet: ask what is missing."),
			]),
		}


def _leads_of(links):
	"""The lead behind each link, by phone number or email, as buyer_link.known_lead finds them, with the
	leads read once for all the links, and only those with one of the numbers or addresses."""
	if not links:
		return {}
	tail = lambda v: "".join(c for c in cstr(v) if c.isdigit())[-9:]  # noqa: E731
	phones, emails = {}, {}
	last = lambda field: f"right(regexp_replace(ifnull({field}, ''), '[^0-9]', ''), 9) in %(tails)s"  # noqa: E731
	for lead in frappe.db.sql(
		f"""select name, company, mobile_no, phone, whatsapp_no, email_id from `tabLead`
		where company in %(companies)s and (email_id in %(emails)s or {last("mobile_no")} or {last("phone")} or {last("whatsapp_no")}) order by modified asc""",
		{
			"companies": tuple({cstr(r.company) for r in links}), "emails": tuple({cstr(r.email) for r in links if r.email} or {"-"}),
			"tails": tuple({t for t in (tail(r.mobile) for r in links) if len(t) >= 7} or {"-"}),
		}, as_dict=True,
	):
		for number in (tail(lead.mobile_no), tail(lead.phone), tail(lead.whatsapp_no)):
			if len(number) >= 7:
				phones[lead.company, number] = lead.name
		if lead.email_id:
			emails[lead.company, lead.email_id.lower()] = lead.name
	return {r.name: phones.get((r.company, tail(r.mobile))) or emails.get((r.company, cstr(r.email).lower())) for r in links}


def _gone_quiet(day):
	"""Interested, and no contact is written down with them for a while."""
	rows = _list(
		"Lead", day.scope, {"status": ["in", [*NEW, "Replied", "Interested", "Opportunity", "Quotation"]], "creation": ["<", add_days(day.today, -QUIET)], **day.only("lead_owner")},
		["lead_owner", "prime_project", "creation", "status"], "creation desc",
	)
	# those nobody has answered yet are told as new enquiries
	answered = _answered([r.name for r in rows if r.status in NEW])
	rows = [r for r in rows if r.status not in NEW or r.name in answered]
	if not rows:
		return
	names = [r.name for r in rows]
	last = {r.name: getdate(r.creation) for r in rows}

	def seen(pairs):
		for lead, date in pairs:
			if date:
				last[lead] = max(last[lead], getdate(date))

	for doctype, field, date, filters in (
		(CONTACT, "about", "contacted_on", {"about_type": "Lead", "reached": 1}), ("Client Meeting", "lead", "held_on", {}),
		("Site Visit", "lead", "scheduled_on", {"status": ["!=", "Cancelled"]}), (follow_up.DOCTYPE, "lead", "done_on", {"status": "Done"}),
	):
		seen(frappe.get_all(doctype, filters={field: ["in", names], **filters}, fields=[field, f"max({date})"], group_by=field, as_list=True))
	seen(_quoted(names))
	planned = set(frappe.get_all(follow_up.DOCTYPE, filters={"lead": ["in", names], "status": "Open"}, pluck="lead"))
	for r in rows:
		days = (day.today - last[r.name]).days
		if r.name not in planned and QUIET <= days <= LONG_QUIET:
			yield {
				"buyer": ("Lead", r.name), "company": r.company, "user": r.lead_owner, "rank": 24, "kind": "quiet", "route": "crm", "project": r.prime_project,
				"why": _("No contact is written down with them for {0} days.").format(days),
			}


REASONS = (_holds_asked, _offers, _visits, _follow_ups, _new_leads, _running_out, _opened, _family, _gone_quiet)


# ---- the list ------------------------------------------------------------------------------------

def _people(keys):
	"""What may be shown of each buyer: only of those the person may open."""
	out = {}
	for doctype, fields in (
		("Lead", ["lead_name as title", "mobile_no", "phone", "whatsapp_no", "email_id as email", "status"]),
		("Customer", ["customer_name as title", "mobile_no", "email_id as email"]),
		("Buyer Link", ["buyer_name as title", "mobile as mobile_no", "email"]),
	):
		names = list({name for d, name, _company in keys if d == doctype and name})
		if names and frappe.has_permission(doctype, "read"):
			out.update({(doctype, r.name): r for r in frappe.get_list(doctype, filters={"name": ["in", names]}, fields=["name", *fields], limit_page_length=0)})
	return out


def _contacts(keys):
	"""For each buyer, in each company, the last time somebody was in touch and the last time they were
	reached. A customer of two companies has two stories, and neither is told to the other."""
	out = {}
	for r in frappe.get_all(
		CONTACT, filters={"about": ["in", list({k[1] for k in keys})], "company": ["in", list({k[2] for k in keys})]},
		fields=["about_type", "about", "company", "contacted_on", "how", "reached", "note"], order_by="contacted_on desc", limit_page_length=0,
	) if keys else []:
		kept = out.setdefault((r.about_type, r.about, r.company), frappe._dict(last=r, reached=None))
		if r.reached and not kept.reached:
			kept.reached = r
	return out


def _still(reasons, person, contact, now):
	"""The reasons that are left once the buyer's wishes and the last contact are heard."""
	if person.get("status") in follow_up.CLOSED:
		reasons = [r for r in reasons if r["kind"] in ("follow_up", "visit", "visit_asked", "visit_passed", "hold_asked", "offer_asked")]
	if contact:
		if contact.reached:
			# a page they opened before somebody spoke with them has had its answer
			reasons = [r for r in reasons if r["kind"] not in ("opened", "loved", "family") or get_datetime(r["since"]) > get_datetime(contact.reached.contacted_on)]
		if cstr(contact.last.contacted_on) >= now:
			reasons = [r for r in reasons if r.get("since") and get_datetime(r["since"]) > get_datetime(contact.last.contacted_on)]
	if any(r["kind"] != "new" for r in reasons):
		reasons = [r for r in reasons if r["kind"] != "new"]
	return sorted(reasons, key=lambda r: -r["rank"])


def buyers(company=None, everyone=0, real_only=False):
	"""Every buyer to contact today, the most pressing first, with all the reasons for each."""
	day, found, failed = _Day(company, cint(everyone)), {}, False
	for rule in REASONS:
		try:
			for reason in rule(day):
				# a record of no company cannot be written down against one
				if not reason["buyer"][1] or not reason["company"] or (real_only and reason.get("sample")):
					continue
				reason["person"] = day.person(reason["user"], reason["company"])
				if day.mine(reason["person"]):
					found.setdefault((*reason["buyer"], reason["company"]), []).append(reason)
		except frappe.PermissionError:
			continue
		except Exception:
			# one rule that cannot be read does not take the others with it
			frappe.log_error(title=f"Sales assistant: {rule.__name__} could not be read")
			failed = True
	samples = {d: demo_names(d) for d in ("Lead", "Customer", "Buyer Link")}
	if real_only:
		found = {k: v for k, v in found.items() if k[1] not in samples[k[0]]}
	known, contacts = _people(found), _contacts(found)
	leads = [n for d, n, _company in found if d == "Lead"]
	warmth = dict(frappe.get_all(
		"Client Meeting", filters={"lead": ["in", leads], "finished": 1}, fields=["lead", "temperature"], order_by="held_on asc", as_list=True,
	)) if leads else {}
	out = []
	for key, reasons in found.items():
		person, contact = known.get(key[:2]), contacts.get(key)
		reasons = _still(reasons, person, contact, nowdate()) if person else []
		if not reasons:
			continue
		first, last, warm = reasons[0], contact and contact.last, warmth.get(key[1]) if key[0] == "Lead" else None
		out.append({
			"about_type": key[0], "about": key[1], "company": key[2], "name": person.title or key[1],
			"rank": first["rank"] + min(6, 3 * (len(reasons) - 1)) + WARM.get(warm, 0), "temperature": warm or "",
			"reasons": [{k: r.get(k) for k in ("kind", "why", "route", "when", "unit", "project", "task")} for r in reasons],
			"person": first["person"], "mine": first["person"] == day.me, "sample": key[1] in samples[key[0]] or any(r.get("sample") for r in reasons),
			"last": {"on": cstr(last.contacted_on), "how": last.how, "reached": bool(last.reached), "note": last.note or ""} if last else None,
			"_person": person,
		})
	out.sort(key=lambda b: (-b["rank"], b["name"]))
	# the records these rules speak for, those of a buyer contacted today too
	covered = {r["record"] for key, reasons in found.items() if known.get(key[:2]) for r in reasons if r.get("record")}
	return frappe._dict(rows=out, failed=failed, day=day, covered=covered)


@frappe.whitelist()
def today(company=None, everyone=0):
	"""The buyers to contact today: the person's own, or for a sales manager everyone's."""
	from primeos.property.buyer_link import read_number

	manager = follow_up.is_manager()
	company_scope(company)
	if not (_can("Lead") and _can(CONTACT)):
		return {"sells": False, "manager": False, "rows": [], "total": 0, "done": 0, "tried": 0, "failed": False, "can_plan": False}
	everyone = manager and cint(everyone)
	got = buyers(company, everyone)
	rows = got.rows[:SHOWN]
	homes = _named("Property Unit", "unit_code", {r["unit"] for b in rows for r in b["reasons"]})
	projects = _named("Project", "project_name", {r["project"] for b in rows for r in b["reasons"]})
	users = _named("User", "full_name", {b["person"] for b in rows})
	for b in rows:
		person = b.pop("_person")
		b["mobile"] = next((n for n in (read_number(person.get(f), b["company"]) for f in ("whatsapp_no", "mobile_no", "phone") if person.get(f)) if n), "")
		b["email"] = person.get("email") or ""
		b["person_name"] = users.get(b["person"]) or b["person"]
		for r in b["reasons"]:
			r["home"], r["project_name"] = homes.get(r.pop("unit")) or "", projects.get(r.pop("project")) or ""
	spoken = {}
	for r in _list(CONTACT, got.day.scope, {"contacted_on": [">=", nowdate()], **({} if everyone else {"salesperson": frappe.session.user})}, ["about", "reached"], "contacted_on asc"):
		spoken[r.about, r.company] = spoken.get((r.about, r.company)) or r.reached
	reached = sum(1 for v in spoken.values() if v)
	return {
		"sells": True, "manager": manager, "rows": rows, "total": len(got.rows), "done": reached, "tried": len(spoken) - reached, "failed": got.failed,
		"can_plan": _can(follow_up.DOCTYPE),
	}


@frappe.whitelist(methods=["POST"])
def contacted(about_type, about, how, reached=1, note=None, tasks=None, next_step=None, next_on=None, company=None):
	"""Write down that the salesperson was in touch, close the follow-ups it dealt with, and plan the next step."""
	if about_type not in ("Lead", "Customer", "Buyer Link"):
		frappe.throw(_("There is no such buyer."))
	if how not in follow_up.HOWS:
		frappe.throw(_("Say how you did it."))
	doc = frappe.get_doc(about_type, cstr(about))
	doc.check_permission("read")
	company = _deal_company(doc.name, company) if about_type == "Customer" else doc.company
	if not company:
		frappe.throw(_("This buyer belongs to no company yet. Choose one in the CRM first."))
	company_scope(company)
	if not _can(CONTACT):
		frappe.throw(_("Only the sales team writes this down."), frappe.PermissionError)
	# only a call can go unanswered, and with nobody there nothing was agreed
	reached = cint(reached) or how not in CALLS
	day = follow_up._day(next_on) if next_on and reached else None
	if day and not (about_type == "Lead" and _can(follow_up.DOCTYPE)):
		frappe.throw(_("A next step cannot be planned here."))
	frappe.get_doc({
		"doctype": CONTACT, "about_type": about_type, "about": doc.name, "company": company, "contacted_on": now_datetime(), "salesperson": frappe.session.user,
		"buyer_name": doc.get("lead_name") or doc.get("customer_name") or doc.get("buyer_name"), "how": how, "reached": 1 if reached else 0, "note": cstr(note).strip()[:1000],
	}).insert(ignore_permissions=True)
	if reached and about_type == "Lead":
		wanted = [cstr(n) for n in (frappe.parse_json(tasks) if tasks else None) or []][:20]
		# one that was dealt with on another screen meanwhile is left as it is
		for name in frappe.get_all(follow_up.DOCTYPE, filters={"name": ["in", wanted], "lead": doc.name, "status": "Open"}, pluck="name") if wanted else []:
			follow_up.done(name, how, note)
		if frappe.db.get_value("Lead", doc.name, "status") in NEW and doc.has_permission("write"):
			# the status alone: an old lead that would no longer pass every check must not hold this back
			doc.reload()
			doc.db_set("status", "Replied")
	if day:
		follow_up.plan(doc, day, next_step)
	return {"ok": True}


def _deal_company(customer, company):
	"""A customer belongs to no company; their hold or quotation does, and that is the one it is about."""
	scope = company_scope(company)
	for doctype in ("Reservation", "Property Quotation"):
		found = _list(doctype, scope, {"customer": customer}, [], "creation desc")
		if found:
			return found[0].company
	frappe.throw(_("There is no such buyer."), frappe.PermissionError)


def forget(doc, method=None):
	"""What was written down about a buyer goes with them."""
	frappe.db.delete(CONTACT, {"about_type": doc.doctype, "about": doc.name})
