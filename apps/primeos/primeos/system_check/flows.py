# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Every flow of the app, gone through on made-up records on the business's own site, with the
refusals that must happen. All of it is rolled back: nothing is committed, no email is made,
nothing is queued, and no document number is used up (prime_os/quiet.py)."""

import re
import time

import frappe
from frappe.utils import add_days, add_months, flt, getdate, nowdate

from primeos import plans
from primeos.prime_os.branding import TEST_COMPANIES
from primeos.prime_os.quiet import quiet
from primeos.system_check import result

STEPS = []
SAVEPOINT = "system_check"
# somebody else may be working: rather than keep them waiting on a lock, the check gives up
LOCK_WAIT = 8
SLOWEST_QUERY = 60
EMAIL = re.compile(r"[^\s@<>\"']+@[^\s@<>\"']+")


class Interrupted(Exception):
	"""Somebody was working on the same records, and the check gives way to them."""


class Wrong(Exception):
	"""The app did something it must not, or did not do what it must."""


def step(area, title):
	def note(fn):
		STEPS.append((area, title, fn))
		return fn
	return note


def run(deadline=None):
	"""Go through every flow, then take it all back. Where somebody was working at the same moment
	and the database let them go first, it is gone through once more from the start."""
	for _attempt in range(3):
		try:
			return _once(deadline)
		except Interrupted:
			if frappe.flags.in_test:
				raise
			time.sleep(2)
	return [
		result(area, title, False, "Not looked at: people were working on the same records. Try again when it is quieter.")
		for area, title, _fn in STEPS
	]


def _once(deadline):
	frappe.db.savepoint(SAVEPOINT)
	user = frappe.session.user
	wait, slowest = frappe.db.sql("select @@innodb_lock_wait_timeout, @@max_statement_time")[0]
	frappe.db.sql("set innodb_lock_wait_timeout = %s, max_statement_time = %s", (LOCK_WAIT, SLOWEST_QUERY))
	made = []
	messages, frappe.local.message_log = frappe.local.message_log, []
	out = []
	try:
		with quiet(on_insert=lambda doc: made.append((doc.doctype, doc.name)), keep_nothing=True), plans.everything_open():
			out = _go_through(deadline)
	finally:
		frappe.set_user(user)
		if frappe.flags.in_test:
			frappe.db.rollback(save_point=SAVEPOINT)
		else:
			frappe.db.rollback()
		frappe.db.sql("set innodb_lock_wait_timeout = %s, max_statement_time = %s", (wait, slowest))
		frappe.local.message_log = messages
		_forget(made)
	return out


def _go_through(deadline):
	out = []
	trial = Trial()
	for number, (area, title, fn) in enumerate(STEPS):
		if deadline and time.monotonic() > deadline:
			out.append(result(area, title, False, "Not looked at: the time for this run was up."))
			continue
		started = time.monotonic()
		frappe.db.savepoint(f"check_step_{number}")
		ok, detail = False, ""
		try:
			detail = fn(trial) or ""
			ok = True
		except Wrong as e:
			detail = str(e)
		except (frappe.QueryTimeoutError, frappe.QueryDeadlockError):
			raise Interrupted from None  # somebody holds what this step needs: no fault of the flow
		except Exception as e:
			# everything named in it was made up here, but an email is never passed on
			detail = EMAIL.sub("(email)", f"{type(e).__name__}: {frappe.utils.strip_html(str(e))}")[:300]
		if not ok:
			_back_to(f"check_step_{number}")
		frappe.set_user("Administrator")
		out.append(result(area, title, ok, detail, time.monotonic() - started))
	return out


def _back_to(savepoint):
	try:
		frappe.db.rollback(save_point=savepoint)
	except frappe.db.OperationalError:
		# the savepoint went with the whole transaction
		raise Interrupted from None


def _forget(made):
	"""What was cached about the made-up records goes with them."""
	for doctype, name in set(made):
		frappe.clear_document_cache(doctype, name)
		if doctype == "User":
			frappe.clear_cache(user=name)
	frappe.clear_cache(user="Administrator")


class Trial:
	"""The made-up records, as the steps hand them on to each other."""

	def __init__(self):
		self.tag = frappe.generate_hash(length=6).upper()
		self.number = 0

	def __getattr__(self, name):
		# a step whose groundwork an earlier one failed to lay says so, not "no attribute"
		raise Wrong(f"Not reached: an earlier step did not get as far ({name}).")

	def name(self, what):
		self.number += 1
		return f"CHECK {self.tag} {what} {self.number}"

	def make(self, doctype, **values):
		doc = frappe.get_doc({"doctype": doctype, **values})
		doc.insert()
		return doc

	def person(self, what, roles, company=None):
		email = f"check-{self.tag.lower()}-{what}@example.test"
		user = frappe.get_doc({
			"doctype": "User", "email": email, "first_name": f"Check {what}", "enabled": 1, "send_welcome_email": 0,
			"user_type": "System User", "roles": [{"role": r} for r in roles],
		})
		user.flags.no_welcome_mail = True
		user.insert(ignore_permissions=True)
		if company:
			self.make("User Permission", user=email, allow="Company", for_value=company, apply_to_all_doctypes=1)
		return email

	def home(self, price=10_000_000, project=None, company=None, unit_type=None):
		self.number += 1
		return self.make(
			"Property Unit", unit_code=f"CHECK-{self.tag}-{self.number}", project=project or self.project, status="Available",
			company=company or self.company, unit_type=unit_type or (None if project else self.unit_type), list_price=price,
			floor_no="1",
		)

	def buyer(self):
		return self.make(
			"Customer", customer_name=self.name("Buyer"), customer_type="Individual",
			customer_group=frappe.db.get_value("Customer Group", {"is_group": 0}),
			territory=frappe.db.get_value("Territory", {"is_group": 0}) or frappe.db.get_value("Territory", {}),
		).name

	def reserve(self, home, buyer, **values):
		return self.make(
			"Reservation", property_unit=home, customer=buyer, reserved_on=nowdate(), expiry_date=add_days(nowdate(), 14), **values
		)

	def agree(self, reservation, price, discount=0, **values):
		return self.make(
			"Sales Agreement", reservation=reservation.name, customer=reservation.customer,
			property_unit=reservation.property_unit, company=reservation.company, sale_price=price, discount_amount=discount,
			agreement_date=nowdate(), **values,
		)


def refused(what, fn, *args, kind=frappe.ValidationError, **kwargs):
	"""`fn` must be refused, and leave nothing of itself behind."""
	frappe.db.savepoint("check_refusal")
	user = frappe.session.user
	try:
		fn(*args, **kwargs)
	except (kind, frappe.PermissionError):
		_back_to("check_refusal")
		frappe.clear_messages()
		return
	finally:
		frappe.set_user(user)
	_back_to("check_refusal")
	raise Wrong(f"This went through and must not: {what}.")


def same(what, got, expected):
	numbers = isinstance(expected, int | float) and not isinstance(expected, bool)
	if (abs(flt(got) - expected) > 0.01) if numbers else got != expected:
		raise Wrong(f"{what}: expected {expected}, found {got}.")


def value(doctype, name, field):
	return frappe.db.get_value(doctype, name, field)


def as_user(user, fn, *args, **kwargs):
	frappe.set_user(user)
	try:
		return fn(*args, **kwargs)
	finally:
		frappe.set_user("Administrator")


# ---- the ground: a company, people, land, a project with homes and stages ----
@step("Set-up", "A company, an accounting year and somewhere to receive money")
def ground(t):
	from primeos.prime_os.collections import paid_into

	companies = frappe.get_all(
		"Company", filters={"name": ["not like", TEST_COMPANIES], "is_group": 0}, pluck="name", order_by="creation, name"
	)
	if not companies:
		raise Wrong("This site has no company yet.")
	if not frappe.db.exists("Fiscal Year", {"disabled": 0, "year_start_date": ["<=", nowdate()], "year_end_date": [">=", nowdate()]}):
		raise Wrong("Today is in none of this site's accounting years, so nothing can be posted.")
	for company in companies:
		for mode in frappe.get_all("Mode of Payment", filters={"enabled": 1}, pluck="name", order_by="type desc, name"):
			try:
				paid_into(mode, company)
			except frappe.ValidationError:
				frappe.clear_last_message()
				continue
			t.company, t.mode, t.other = company, mode, next((c for c in companies if c != company), None)
			return
	raise Wrong("No company here has a cash or bank account to receive a customer's payment in.")


@step("Set-up", "People with their own rights can be added")
def people(t):
	t.company  # noqa: B018 - says "not reached" when there is none
	role = t.name("Approver")
	t.make("Role", role_name=role, desk_access=1)
	t.make("Discount Approval Threshold", role=role, max_discount_percent=5)
	t.seller = t.person("seller", ["Sales Executive"])
	t.approver = t.person("approver", ["Sales Manager", role])
	t.finance = t.person("finance", ["Finance Officer", "Finance Manager"])


@step("Land", "Owners' shares must make 100%, and land is bought with price, deed and day")
def land(t):
	owners = [t.make("Landowner", owner_name=t.name("Owner"), company=t.company).name for _i in range(2)]

	def parcel(*shares, **values):
		return t.make(
			"Land Parcel", parcel_name=t.name("Land"), company=t.company, status=values.pop("status", "Negotiation"),
			owners=[{"landowner": o, "share_percent": s} for o, s in zip(owners, shares, strict=True)], **values,
		)

	refused("a parcel whose owners hold 90% together", parcel, 60, 30)
	refused("land marked as bought with no price or deed", parcel, 60, 40, status="Acquired")
	waiting = parcel(60, 40)
	refused("a project on land that is not bought", waiting.create_project)
	waiting.update({
		"status": "Acquired", "acquisition_price": 50_000_000, "deed_reference": "CHECK", "acquisition_date": nowdate(),
	})
	waiting.save()
	t.project = waiting.create_project()
	same("The project's company", value("Project", t.project, "company"), t.company)
	same("The parcel's project", value("Land Parcel", waiting.name, "linked_project"), t.project)
	refused("a second project on the same land", waiting.create_project)


@step("Projects", "A budget is approved by finance only, on the total they saw, and then stays as it is")
def budget(t):
	from primeos.prime_os.project_budget import set_budget_status

	project = frappe.get_doc("Project", t.project)
	project.append("budget_lines", {"category": "Construction", "budgeted_amount": 900_000})
	project.append("budget_lines", {"category": "Marketing", "budgeted_amount": 100_000})
	project.save()
	same("The budget's total", value("Project", t.project, "total_budget"), 1_000_000)
	set_budget_status(t.project, "Submitted for Approval")
	refused("a salesperson approving a budget", as_user, t.seller, set_budget_status, t.project, "Approved")
	refused("an approval of another total than the one shown", set_budget_status, t.project, "Approved", 999)
	set_budget_status(t.project, "Approved", 1_000_000)
	project.reload()
	project.budget_lines[0].budgeted_amount = 1
	refused("a change to an approved budget", project.save)


@step("Homes", "Homes are added, and their status cannot be typed in")
def homes(t):
	t.unit_type = t.make(
		"Unit Type", type_name=t.name("Type"), project=t.project, kind="Apartment", size_sqft=1_000, unit_count=10,
		residence_class="Standard",
	).name
	home = t.home()
	home.status = "Sold"
	refused("a home marked sold by hand", home.save)


@step("Construction", "Progress is the stages by weight; a finished stage has its day and stays finished")
def stages(t):
	from primeos.construction.timeline import timeline

	def stage(number, weight, **values):
		return t.make(
			"Construction Milestone", project=t.project, milestone_name=t.name("Stage"), sequence=number, weight=weight, **values
		)

	t.first_stage = stage(1, 40, status="Completed", target_date=nowdate(), actual_completion_date=nowdate())
	t.second_stage = stage(2, 60, status="In Progress", percent_complete=50, target_date=add_days(nowdate(), 90))
	same("The project's progress", timeline(t.project)["percent_complete"], 70)
	refused("a stage finished on no day", stage, 3, 10, status="Completed")
	t.first_stage.status = "Pending"
	refused("a finished stage opened again", t.first_stage.save)
	t.make("Site Progress Report", project=t.project, report_date=nowdate(), overall_percent_complete=70, narrative="Check")


# ---- from a lead to a signed sale ----
@step("CRM", "A lead visits, and becomes a customer once")
def lead(t):
	from primeos.prime_os.crm_report import convert_lead

	doc = t.make("Lead", first_name=t.name("Lead"), company=t.company, prime_project=t.project)
	t.make("Site Visit", lead=doc.name, project=t.project, scheduled_on=f"{nowdate()} 10:00:00", status="Completed", feedback="Check")
	group = frappe.db.get_value("Customer Group", {"is_group": 0})
	t.customer = convert_lead(doc.name, group, "Individual")["customer"]
	same("The lead", value("Lead", doc.name, "status"), "Converted")
	refused("a lead turned into a second customer", convert_lead, doc.name, group, "Individual")


@step("Sales", "A discount needs somebody allowed to give it, every time it changes")
def discount(t):
	t.home_a = t.home().name

	def quote(off, home=None):
		return t.make(
			"Property Quotation", customer=t.customer, property_unit=home or t.home_a, company=t.company, quoted_price=10_000_000,
			discount_amount=off, valid_till=add_days(nowdate(), 10), status="Sent",
		)

	t.quote = quote(400_000)
	same("A new discount", t.quote.discount_status, "Pending Approval")
	same("The price after it", t.quote.final_price, 9_600_000)
	refused("a home reserved on a discount still waiting", t.reserve, t.home_a, t.customer, quotation=t.quote.name)
	refused("a discount approved by the salesperson", as_user, t.seller, frappe.get_doc("Property Quotation", t.quote.name).approve_discount)
	big = quote(600_000)
	refused("6% approved by somebody allowed 5%", as_user, t.approver, frappe.get_doc("Property Quotation", big.name).approve_discount)
	refused("an approval of other figures than the ones shown", as_user, t.approver, frappe.get_doc("Property Quotation", t.quote.name).approve_discount, 10_000_000, 1)
	as_user(t.approver, frappe.get_doc("Property Quotation", t.quote.name).approve_discount, 10_000_000, 400_000)
	same("The discount", value("Property Quotation", t.quote.name, "discount_status"), "Approved")
	changed = quote(100_000)
	as_user(t.approver, frappe.get_doc("Property Quotation", changed.name).approve_discount)
	changed.reload()
	changed.discount_amount = 300_000
	changed.save()
	same("An approved discount made bigger", changed.discount_status, "Pending Approval")


@step("Sales", "A home is reserved once, and is free again when the reservation ends")
def reservation(t):
	agent = t.make(
		"Sales Agent", agent_name=t.name("Agent"), agent_type="Broker", company=t.company, project=t.project, is_active=1,
		commission_structure=[{"tier": "Standard", "rate_percent": 2}],
	).name
	t.target = t.make("Sales Target", sales_agent=agent, period_start=nowdate(), period_end=nowdate(), target_units=1).name
	t.reservation = t.reserve(t.home_a, t.customer, quotation=t.quote.name, sales_agent=agent)
	same("The home", value("Property Unit", t.home_a, "status"), "Reserved")
	refused("the same home reserved twice", t.reserve, t.home_a, t.buyer())
	same("The reservation holding the home", value("Property Unit", t.home_a, "active_reservation"), t.reservation.name)
	for how in ("cancel_reservation", "mark_expired"):
		home = t.home().name
		held = t.reserve(home, t.customer)
		getattr(held, how)()
		same("A home let go", value("Property Unit", home, "status"), "Available")
		refused("a reservation ended twice", frappe.get_doc("Reservation", held.name).cancel_reservation)
		t.reserve(home, t.buyer())


@step("Sales", "Nothing is signed below the list price or beyond the approved discount")
def below_price(t):
	def draft(price, off):
		return as_user(t.seller, t.agree, t.reservation, price, off)

	refused("an agreement below the list price", draft, 9_000_000, 0)
	refused("a bigger discount than was approved", draft, 10_000_000, 500_000)
	refused("interior changes promised on a standard flat", t.agree, t.reservation, 10_000_000, 400_000, customisation_requested=1)


@step("Sales", "Signing sells the home, ends the reservation and works out the commission")
def signing(t):
	t.agreement = t.agree(t.reservation, 10_000_000, 400_000)
	refused("a second agreement on one reservation", t.agree, t.reservation, 10_000_000, 400_000)
	refused("a reservation cancelled under an agreement being drawn up", frappe.get_doc("Reservation", t.reservation.name).cancel_reservation)
	refused("a payment plan before signing", frappe.get_doc("Sales Agreement", t.agreement.name).create_payment_plan, "x")
	t.agreement.submit()
	same("The home", value("Property Unit", t.home_a, "status"), "Sold")
	same("The reservation", value("Reservation", t.reservation.name, "status"), "Converted")
	commission = frappe.db.get_value(
		"Commission Entry", {"sales_agreement": t.agreement.name, "docstatus": 1}, ["sale_price", "commission_amount"], as_dict=True
	)
	if not commission:
		raise Wrong("No commission was worked out for the agent.")
	same("The price commission is paid on", commission.sale_price, 9_600_000)
	same("The commission, at 2%", commission.commission_amount, 192_000)
	same("The agent's target, homes signed", value("Sales Target", t.target, "achieved_units"), 1)
	refused("a sold home reserved again", t.reserve, t.home_a, t.buyer())


# ---- collecting ----
@step("Collections", "The plan is the whole price, once, and falls due by month and by stage")
def plan(t):
	month, stage = "Calendar Month from Agreement Date", "Construction Milestone"
	rows = [(33.33, month, None), (33.33, month, None), (33.34, stage, t.second_stage.name)]

	def template(parts):
		return t.make("Payment Plan Template", template_name=t.name("Plan"), project=t.project, installments=[
			{"installment_no": n, "period_label": f"Part {n}", "percent_of_price": p, "due_date_basis": b, "milestone": m}
			for n, (p, b, m) in enumerate(parts, start=1)
		]).name

	refused("a plan of instalments that make 90%", template, [(90, month, None)])
	agreement = frappe.get_doc("Sales Agreement", t.agreement.name)
	refused("a plan with no instalments chosen", agreement.create_payment_plan)
	t.template = template(rows)
	t.plan = agreement.create_payment_plan(t.template)
	refused("a second plan for one sale", frappe.get_doc("Sales Agreement", t.agreement.name).create_payment_plan, t.template)
	doc = frappe.get_doc("Sale Payment Plan", t.plan)
	same("The instalments together", sum(flt(r.amount) for r in doc.installments), 9_600_000)
	same("The first instalment", getdate(doc.installments[0].due_date), getdate(nowdate()))
	same("The second instalment", getdate(doc.installments[1].due_date), getdate(add_months(nowdate(), 1)))
	same("The instalment due with the stage", getdate(doc.installments[2].due_date), getdate(add_days(nowdate(), 90)))


@step("Collections", "When a stage moves or is finished, what is due with it moves too")
def stage_moves(t):
	stage = frappe.get_doc("Construction Milestone", t.second_stage.name)
	third = frappe.get_doc("Sale Payment Plan", t.plan).installments[2].name
	stage.target_date = add_days(nowdate(), 120)
	stage.save()
	same("The due date after the stage was put back", getdate(value("Payment Plan Installment Row", third, "due_date")), getdate(add_days(nowdate(), 120)))
	stage.update({"status": "Completed", "actual_completion_date": nowdate()})
	stage.save()
	same("The due date after the stage was finished", getdate(value("Payment Plan Installment Row", third, "due_date")), getdate(nowdate()))


@step("Collections", "Money is taken by finance only, never more than is due, and is in the books")
def payments(t):
	from primeos.prime_os.collections import receive_payment
	from primeos.prime_os.payment_plan_utils import installment_status

	doc = frappe.get_doc("Sale Payment Plan", t.plan)
	first = doc.installments[0]

	def pay(amount, day=None, user=None):
		return as_user(
			user or t.finance, receive_payment, t.plan, first.name, amount, t.mode, posting_date=day or nowdate(), reference_no="CHECK"
		)

	refused("a payment taken by a salesperson", pay, 1_000, user=t.seller)
	refused("a payment dated tomorrow", pay, 1_000, day=str(add_days(nowdate(), 1)))
	refused("more than the instalment is for", pay, flt(first.amount) + 1)
	refused("a payment of nothing", pay, 0)
	one = pay(1_000_000)["payment_entry"]
	refused("the rest and a bit more", pay, flt(first.amount) - 1_000_000 + 1)
	row = lambda: frappe.db.get_value("Payment Plan Installment Row", first.name, ["amount", "paid_amount", "due_date"], as_dict=True)  # noqa: E731
	same("The instalment, part paid", installment_status(row()), "Partially Paid")
	pay(flt(first.amount) - 1_000_000)
	same("The instalment, all paid", installment_status(row()), "Paid")
	debit, credit = frappe.db.sql(
		"select sum(debit), sum(credit) from `tabGL Entry` where voucher_no = %s and is_cancelled = 0", one
	)[0]
	same("The receipt in the books, in", debit, 1_000_000)
	same("The receipt in the books, out", credit, 1_000_000)
	frappe.get_doc("Payment Entry", one).cancel()
	same("What is paid after a receipt was cancelled", row().paid_amount, flt(first.amount) - 1_000_000)
	doc.reload()
	doc.installments[1].paid_amount = 5
	refused("an instalment marked paid by hand", doc.save)


# ---- after the sale ----
@step("Handover", "Keys are given once every defect is put right; then the sale stands")
def handover(t):
	unsigned = t.agree(t.reserve(t.home().name, t.customer), 10_000_000)
	refused("a handover of a home not signed for", t.make, "Property Handover", sales_agreement=unsigned.name, status="Scheduled")
	doc = t.make(
		"Property Handover", sales_agreement=t.agreement.name, status="Defects Pending", scheduled_date=nowdate(),
		defects=[{"description": "Check", "severity": "Minor", "status": "Open"}],
	)
	refused("a second handover of one home", t.make, "Property Handover", sales_agreement=t.agreement.name, status="Scheduled")

	def finish(keys, state):
		again = frappe.get_doc("Property Handover", doc.name)
		again.defects[0].status = state
		again.update({"status": "Handed Over", "keys_issued": keys})
		again.save()

	refused("keys given with a defect still open", finish, 1, "Open")
	refused("a home handed over without its keys", finish, 0, "Rectified")
	finish(1, "Rectified")
	same("The home", value("Property Unit", t.home_a, "status"), "Handed Over")
	refused("a sale cancelled after the keys were given", frappe.get_doc("Sales Agreement", t.agreement.name).cancel)


@step("Sales", "Cancelling a sale gives the home back, takes back the commission and stops the collecting")
def cancelled_sale(t):
	from primeos.prime_os.collections import receive_payment
	from primeos.prime_os.collections_report import _all_installment_rows

	home = t.home().name
	held = t.reserve(home, t.customer, sales_agent=t.reservation.sales_agent)
	sale = t.agree(held, 10_000_000)
	sale.submit()
	plan = sale.create_payment_plan(t.template)
	frappe.get_doc("Sales Agreement", sale.name).cancel()
	same("The home", value("Property Unit", home, "status"), "Reserved")
	same("The reservation", value("Reservation", held.name, "status"), "Active")
	same("The commission still standing", frappe.db.count("Commission Entry", {"sales_agreement": sale.name, "docstatus": 1}), 0)
	if any(r.plan == plan for r in _all_installment_rows([t.company])):
		raise Wrong("A cancelled sale is still being collected.")
	row = frappe.get_doc("Sale Payment Plan", plan).installments[0].name
	refused("a payment taken on a cancelled sale", receive_payment, plan, row, 1_000, t.mode, reference_no="CHECK")
	frappe.get_doc("Reservation", held.name).cancel_reservation()
	same("The home, let go", value("Property Unit", home, "status"), "Available")


@step("Customer care", "A customer's issue is taken down against their home and closed")
def issue(t):
	doc = t.make("Issue", subject=t.name("Issue"), customer=t.customer, prime_property_unit=t.home_a, company=t.company, project=t.project)
	same("A new issue", doc.status, "Open")
	doc.status = "Closed"
	doc.save()


# ---- building, buying, papers, staff ----
@step("Engineering", "A bill of quantities adds up, is approved by finance only and then stays as it is")
def bill(t):
	doc = t.make("BOQ", project=t.project, items=[
		{"description": "Check A", "quantity": 12.5, "rate": 1_000}, {"description": "Check B", "quantity": 3, "rate": 250.5},
	])
	same("The bill's total", doc.total_amount, 13_251.5)
	refused("a bill approved by a salesperson", as_user, t.seller, frappe.get_doc("BOQ", doc.name).approve)
	refused("an approval of another total than the one shown", doc.approve, 1)
	as_user(t.finance, frappe.get_doc("BOQ", doc.name).approve, 13_251.5)
	doc.reload()
	doc.items[0].rate = 1
	refused("a change to an approved bill", doc.save)


@step("Buying and stores", "Goods are ordered, received into the project's store and used, never more than there is")
def buying(t):
	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

	currency = frappe.db.get_value("Company", t.company, "default_currency")
	supplier = t.make("Supplier", supplier_name=t.name("Supplier"), supplier_type="Company").name
	item = t.make(
		"Item", item_code=t.name("Item"), item_group=frappe.db.get_value("Item Group", {"is_group": 0}), stock_uom="Nos", is_stock_item=1
	).name
	store = t.make("Warehouse", warehouse_name=t.name("Store"), company=t.company, project=t.project).name
	order = t.make(
		"Purchase Order", supplier=supplier, company=t.company, project=t.project, transaction_date=nowdate(),
		schedule_date=nowdate(), currency=currency, conversion_rate=1,
		items=[{"item_code": item, "qty": 10, "rate": 500, "warehouse": store, "schedule_date": nowdate()}],
	)
	order.submit()
	receipt = make_purchase_receipt(order.name)
	receipt.insert()
	receipt.submit()
	on_hand = lambda: flt(frappe.db.get_value("Bin", {"item_code": item, "warehouse": store}, "actual_qty"))  # noqa: E731
	same("What is in store", on_hand(), 10)

	def use(quantity):
		return t.make(
			"Stock Entry", stock_entry_type="Material Issue", company=t.company, project=t.project,
			items=[{"item_code": item, "qty": quantity, "s_warehouse": store}],
		).submit()

	if not frappe.db.get_single_value("Stock Settings", "allow_negative_stock"):
		refused("more used than there is in store", use, 11)
	use(4)
	same("What is left in store", on_hand(), 6)


@step("Legal", "A contract is signed once, and not on a day that has not come")
def contract(t):
	from primeos.prime_os.legal import sign_contract

	doc = t.make(
		"Contract", party_type="Customer", party_name=t.customer, company=t.company, contract_terms="Check",
		start_date=nowdate(), end_date=add_days(nowdate(), 30),
	)
	refused("a signature dated tomorrow", sign_contract, doc.name, "Check", str(add_days(nowdate(), 1)))
	refused("a contract signed by nobody", sign_contract, doc.name, " ")
	same("The contract", sign_contract(doc.name, "Check")["status"], "Active")
	refused("a contract signed twice", sign_contract, doc.name, "Check")


@step("Staff", "An employee joins and leaves, with the day they left")
def employee(t):
	doc = t.make(
		"Employee", first_name=t.name("Employee"), gender=frappe.db.get_value("Gender", {}), date_of_birth="1990-01-01",
		date_of_joining=add_days(nowdate(), -30), status="Active", company=t.company,
	)
	doc.status = "Left"
	refused("somebody who left on no day", doc.save)
	doc.reload()
	doc.update({"status": "Left", "relieving_date": nowdate()})
	doc.save()


@step("Staff", "Days off are given, asked for, approved by somebody else, and handed back")
def days_off(t):
	from primeos.prime_os import leave, leave_desk

	kind = next(iter(frappe.get_all("Leave Type", filters={"is_lwp": 0, "is_compensatory": 0}, pluck="name", order_by="name", limit=1)), None)
	if not kind:
		return "No kind of leave is set up yet."
	asker, boss = t.person("staff", ["Sales Executive"], company=t.company), t.person("manager", ["Sales Manager"], company=t.company)
	person = t.make(
		"Employee", first_name=t.name("Staff"), gender=frappe.db.get_value("Gender", {}), date_of_birth="1990-01-01",
		date_of_joining=add_days(nowdate(), -400), status="Active", company=t.company,
	).name
	day = getdate(add_days(nowdate(), 7 + (7 - getdate(nowdate()).weekday()) % 7))  # a Monday ahead
	leave_desk.set_person(person, asker, boss)
	leave_desk.set_calendar(t.company, day.year, "[5, 6]", "[]")
	leave_desk.give_days(day.year, kind, 3, frappe.as_json([person]))
	left = lambda: next(b.left for b in leave.balances([person], day, day)[person] if b.type == kind)  # noqa: E731
	same("Days given", left(), 3)
	refused("more days than are left", as_user, asker, leave.ask, kind, str(day), str(add_days(day, 3)))
	made = as_user(asker, leave.ask, kind, str(day), str(add_days(day, 1)))
	refused("leave approved by the one who asked", as_user, asker, leave.answer, made["name"], 1)
	as_user(boss, leave.answer, made["name"], 1)
	same("Days left after the yes", left(), 1)
	as_user(asker, leave.withdraw, made["name"])
	same("Days left when it is handed back", left(), 3)
	refused("another person's record read by somebody on the staff", as_user, asker, lambda: frappe.get_doc("Employee", frappe.db.get_value("Employee", {"name": ["!=", person]})).check_permission("read"))


# ---- who sees what ----
@step("Access", "Somebody of one company sees and changes nothing of another's")
def company_walls(t):
	if not t.other:
		return "One company only: nothing to keep apart."
	outsider = t.person("outsider", ["Sales Manager", "Finance Manager", "Project Manager"], company=t.other)

	def look():
		from primeos.prime_os.collections_report import pending

		for doctype in ("Property Unit", "Reservation", "Sales Agreement", "Sale Payment Plan", "Project", "BOQ"):
			seen = {c for c in frappe.get_list(doctype, pluck="company", limit_page_length=0) if c != t.other}
			if seen:
				raise Wrong(f"{doctype}: another company's records are in the list.")
		if any(r["company"] != t.other for r in pending()):
			raise Wrong("Collections: another company's instalments are in the list.")

	as_user(outsider, look)
	refused("a home of another company opened", as_user, outsider, lambda: frappe.get_doc("Property Unit", t.home_a).check_permission("read"))
	free = t.home().name
	refused("a home of another company reserved", as_user, outsider, t.reserve, free, t.customer)


@step("Access", "Nobody without the rights, and no visitor, gets at the figures")
def closed_doors(t):
	from primeos.prime_os.collections_report import pending
	from primeos.prime_os.finance_report import group_summary

	nobody = t.person("nobody", [])
	refused("the instalments read by somebody with no role", as_user, nobody, pending)
	refused("the accounts read by somebody with no role", as_user, nobody, group_summary)
	refused("a visitor reading a sale", as_user, "Guest", lambda: frappe.get_doc("Sales Agreement", t.agreement.name).check_permission("read"))
	refused("a salesperson reading the platform's records", as_user, t.seller, lambda: frappe.get_list("Tenant Check Run") and None)
