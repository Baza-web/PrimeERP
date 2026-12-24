# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""What must be true of a business's records at any moment. Each check reads, and hands back the
numbers of the records that break it (none: it passes). They work the figures out again for
themselves, from the records, instead of asking the code that made them.

A check never hands back a customer, lead, landowner or employee by name: those are people."""

import time

import frappe
from frappe.utils import add_days, add_months, cint, flt, getdate, nowdate

from primeos.prime_os.access import PRIMEOS_MODULES
from primeos.system_check import result

CENT = 0.01
SHOWN = 12  # how many records a failed check names
# their own names are people's names
PEOPLE = ("Customer", "Lead", "Landowner", "Contact", "User", "Supplier")

CHECKS = []


def check(area, title):
	def note(fn):
		CHECKS.append((area, title, fn))
		return fn
	return note


def run(deadline=None):
	out = []
	for area, title, fn in CHECKS:
		if deadline and time.monotonic() > deadline:
			out.append(result(area, title, False, "Not looked at: the time for this run was up."))
			continue
		started = time.monotonic()
		try:
			wrong = [str(w) for w in fn()]
			detail = ", ".join(wrong[:SHOWN]) + (f" and {len(wrong) - SHOWN} more" if len(wrong) > SHOWN else "")
			out.append(result(area, title, not wrong, detail, time.monotonic() - started))
		except Exception as e:
			# only what kind of fault: its text may quote a record
			out.append(result(area, title, False, f"The check itself could not be made ({type(e).__name__}).", time.monotonic() - started))
	return out


def sql(query, *args):
	return frappe.db.sql(query, args, as_dict=True) if args else frappe.db.sql(query, as_dict=True)


def names(query, *args):
	return [r[0] for r in (frappe.db.sql(query, args) if args else frappe.db.sql(query))]


# ---- homes ----
# A home put in as a sample "sold" or "reserved", with no sale behind it, is a picture and not a
# record of anything (property/sample_marina.py, property/demo_sales.py): it is left out.
MOCK = "((u.is_sample_data = 1 or u.status_is_demo = 1) and coalesce(u.active_reservation, '') = '')"


@check("Homes", "A home has at most one live reservation")
def one_live_reservation():
	return names("select property_unit from `tabReservation` where status = 'Active' group by property_unit having count(*) > 1")


@check("Homes", "A reserved home is held by a live reservation")
def reserved_home_is_held():
	return names(f"""
		select u.name from `tabProperty Unit` u
		left join `tabReservation` r on r.name = u.active_reservation and r.property_unit = u.name and r.status = 'Active'
		where u.status = 'Reserved' and r.name is null and not {MOCK}""")


@check("Homes", "A live reservation holds its home")
def live_reservation_holds():
	return names("""
		select r.name from `tabReservation` r left join `tabProperty Unit` u on u.name = r.property_unit
		where r.status = 'Active' and (u.name is null or u.status != 'Reserved' or coalesce(u.active_reservation, '') != r.name)""")


@check("Homes", "A sold home has exactly one signed agreement")
def sold_home_is_signed_for():
	return names(f"""
		select u.name from `tabProperty Unit` u
		left join `tabSales Agreement` a on a.property_unit = u.name and a.docstatus = 1
		where u.status in ('Sold', 'Handed Over') and not {MOCK} group by u.name having count(a.name) != 1""")


@check("Homes", "A signed agreement's home is sold")
def signed_home_is_sold():
	return names("""
		select a.name from `tabSales Agreement` a left join `tabProperty Unit` u on u.name = a.property_unit
		where a.docstatus = 1 and coalesce(u.status, '') not in ('Sold', 'Handed Over')""")


@check("Homes", "A home shown as sold or reserved for a demo has no reservation or agreement")
def demo_home_is_free():
	return names("""
		select u.name from `tabProperty Unit` u where u.status_is_demo = 1 and (
			u.status = 'Available' or coalesce(u.active_reservation, '') != ''
			or exists (select 1 from `tabReservation` r where r.property_unit = u.name and r.status = 'Active')
			or exists (select 1 from `tabSales Agreement` a where a.property_unit = u.name and a.docstatus = 1))""")


@check("Homes", "A home on sale is held by nobody")
def available_home_is_free():
	return names("""
		select name from `tabProperty Unit` where status = 'Available' and coalesce(active_reservation, '') != ''""")


@check("Homes", "No reservation past its date still holds a home")
def no_lapsed_reservation():
	# the nightly job lets go the day after; one with a draft agreement waits for a person
	return names("""
		select r.name from `tabReservation` r where r.status = 'Active' and r.expiry_date < %s and not exists (
			select 1 from `tabSales Agreement` a where a.reservation = r.name and a.docstatus = 0)""", add_days(nowdate(), -1))


# ---- sales ----
@check("Sales", "A signed agreement is on the reservation it came from")
def agreement_matches_reservation():
	return names("""
		select a.name from `tabSales Agreement` a left join `tabReservation` r on r.name = a.reservation
		where a.docstatus = 1 and (r.name is null or r.status != 'Converted' or r.property_unit != a.property_unit
			or r.customer != a.customer or coalesce(r.sales_agent, '') != coalesce(a.sales_agent, ''))""")


@check("Sales", "No home was signed for below its list price")
def not_below_list_price():
	return names("""
		select a.name from `tabSales Agreement` a join `tabProperty Unit` u on u.name = a.property_unit
		where a.docstatus = 1 and (a.sale_price < u.list_price - %s or a.discount_amount < 0 or a.discount_amount > a.sale_price)""", CENT)


@check("Sales", "A quotation's price is its list price less the discount")
def quotation_adds_up():
	return names("""
		select name from `tabProperty Quotation`
		where abs(coalesce(quoted_price, 0) - coalesce(discount_amount, 0) - coalesce(final_price, 0)) > %s
			or (discount_amount > 0 and discount_status = 'No Discount')
			or (discount_status = 'Approved' and coalesce(discount_approved_by, '') = '')""", CENT)


@check("Sales", "No live reservation rests on a discount nobody approved")
def reservation_on_approved_discount():
	return names("""
		select r.name from `tabReservation` r join `tabProperty Quotation` q on q.name = r.quotation
		where r.status in ('Active', 'Converted') and q.discount_status in ('Pending Approval', 'Rejected')""")


@check("Sales", "Commission is the agreed rate on the signed value")
def commission_is_right():
	wrong = names("""
		select c.name from `tabCommission Entry` c left join `tabSales Agreement` a on a.name = c.sales_agreement
		where c.docstatus = 1 and (a.name is null or a.docstatus != 1 or a.sales_agent != c.sales_agent
			or abs(c.sale_price - (a.sale_price - a.discount_amount)) > %s
			or abs(c.commission_amount - c.sale_price * c.commission_rate_percent / 100) > %s)""", CENT, CENT)
	return wrong + names("""
		select a.name from `tabSales Agreement` a
		left join `tabCommission Entry` c on c.sales_agreement = a.name and c.docstatus = 1
		where a.docstatus = 1 and coalesce(a.sales_agent, '') != '' group by a.name having count(c.name) != 1""")


@check("Sales", "Targets count what the agent has signed")
def targets_are_current():
	return names("""
		select t.name from `tabSales Target` t
		left join `tabSales Agreement` a on a.sales_agent = t.sales_agent and a.docstatus = 1
			and a.agreement_date between t.period_start and t.period_end
		group by t.name, t.achieved_units, t.achieved_value
		having coalesce(t.achieved_units, 0) != count(a.name)
			or abs(coalesce(t.achieved_value, 0) - coalesce(sum(a.sale_price - a.discount_amount), 0)) > %s""", CENT)


# ---- collections ----
ROWS = "`tabPayment Plan Installment Row` i join `tabSale Payment Plan` p on p.name = i.parent and i.parenttype = 'Sale Payment Plan'"


@check("Collections", "Instalments add up to the price")
def instalments_add_up():
	return names(f"""
		select p.name from {ROWS} group by p.name, p.total_price
		having abs(sum(i.amount) - p.total_price) > %s or abs(sum(i.percent_of_price) - 100) > %s""", CENT, 0.011)


@check("Collections", "A plan collects its agreement's price, once, from its buyer")
def plan_matches_agreement():
	return names("""
		select a.name from `tabSales Agreement` a left join `tabSale Payment Plan` p on p.name = a.sale_payment_plan
		where a.docstatus = 1 and coalesce(a.sale_payment_plan, '') != '' and (p.name is null
			or abs(p.total_price - (a.sale_price - a.discount_amount)) > %s
			or p.customer != a.customer or p.property_unit != a.property_unit)""", CENT) + names("""
		select sale_payment_plan from `tabSales Agreement` where docstatus = 1 and coalesce(sale_payment_plan, '') != ''
		group by sale_payment_plan having count(*) > 1""")


@check("Collections", "What is marked paid is what was received")
def paid_is_received():
	wrong = {}
	received = {
		r.row_name: flt(r.total) for r in sql("""
			select prime_installment_row as row_name, sum(base_paid_amount) as total from `tabPayment Entry`
			where docstatus = 1 and coalesce(prime_installment_row, '') != '' group by prime_installment_row""")
	}
	for r in sql(f"select i.name, i.parent, i.installment_no, i.paid_amount from {ROWS}"):
		if abs(flt(r.paid_amount) - received.pop(r.name, 0)) > CENT:
			wrong[f"{r.parent} instalment {r.installment_no}"] = 1
	# a receipt for an instalment that is no longer there
	for row in received:
		wrong.update({n: 1 for n in frappe.get_all("Payment Entry", filters={"prime_installment_row": row, "docstatus": 1}, pluck="name")})
	return wrong


@check("Collections", "No instalment is paid more than it is for")
def not_overpaid():
	return [f"{r.parent} instalment {r.installment_no}" for r in sql(f"""
		select i.parent, i.installment_no from {ROWS} where i.paid_amount > i.amount + %s or i.paid_amount < 0""", CENT)]


@check("Collections", "Instalments due with a building stage follow the stage")
def due_with_the_stage():
	out = []
	for r in sql(f"""
		select i.parent, i.installment_no, i.due_date, m.name as stage, m.actual_completion_date, m.target_date
		from {ROWS} left join `tabConstruction Milestone` m on m.name = i.milestone
		where i.due_date_basis = 'Construction Milestone' and i.paid_amount < i.amount - %s and p.anchor_date is not null""", CENT):
		due = r.actual_completion_date or r.target_date
		if not r.stage or (getdate(due) if due else None) != (getdate(r.due_date) if r.due_date else None):
			out.append(f"{r.parent} instalment {r.installment_no}")
	return out


@check("Collections", "Monthly instalments are due month by month")
def due_by_the_month():
	return [
		f"{r.parent} instalment {r.installment_no}" for r in sql(f"""
			select i.parent, i.installment_no, i.due_date, p.anchor_date from {ROWS}
			where i.due_date_basis = 'Calendar Month from Agreement Date' and i.paid_amount < i.amount - %s
				and p.anchor_date is not null""", CENT)
		if not r.due_date or getdate(add_months(r.anchor_date, cint(r.installment_no) - 1)) != getdate(r.due_date)
	]


# ---- building ----
@check("Construction", "A project's progress is its stages, weighted")
def progress_is_weighted():
	from primeos.construction.timeline import timelines

	stages = {}
	for r in sql("select project, status, percent_complete, weight from `tabConstruction Milestone`"):
		stages.setdefault(r.project, []).append(r)
	shown = timelines(list(stages))
	out = []
	for project, rows in stages.items():
		weights = [flt(r.weight) for r in rows]
		if not all(w > 0 for w in weights):
			weights = [1.0] * len(rows)
		done = [100.0 if r.status == "Completed" else flt(r.percent_complete) for r in rows]
		expected = sum(w * d for w, d in zip(weights, done, strict=True)) / sum(weights)
		if abs(expected - flt(shown[project]["percent_complete"])) > 0.1:
			out.append(project)
	return out


@check("Construction", "A finished stage is at 100% and has the day it was finished")
def finished_stage_is_dated():
	return names("""
		select name from `tabConstruction Milestone` where percent_complete not between 0 and 100
			or (status = 'Completed' and (percent_complete != 100 or actual_completion_date is null))""")


@check("Engineering", "Bills of quantities and budgets add up")
def bills_add_up():
	return names("""
		select b.name from `tabBOQ` b left join `tabBOQ Item Row` i on i.parent = b.name and i.parenttype = 'BOQ'
		group by b.name, b.total_amount, b.status, b.approved_by
		having abs(coalesce(b.total_amount, 0) - coalesce(sum(i.quantity * i.rate), 0)) > 0.05
			or (b.status = 'Approved' and coalesce(b.approved_by, '') = '')""") + names("""
		select p.name from `tabProject` p left join `tabProject Budget Line` l on l.parent = p.name and l.parenttype = 'Project'
		group by p.name, p.total_budget, p.budget_status, p.budget_approved_by
		having abs(coalesce(p.total_budget, 0) - coalesce(sum(l.budgeted_amount), 0)) > %s
			or (p.budget_status = 'Approved' and coalesce(p.budget_approved_by, '') = '')""", CENT)


# ---- handover ----
@check("Handover", "Keys were given only for a signed sale with every defect put right")
def handed_over_properly():
	return names("""
		select h.name from `tabProperty Handover` h
		left join `tabSales Agreement` a on a.name = h.sales_agreement
		left join `tabProperty Unit` u on u.name = h.property_unit
		where h.status = 'Handed Over' and (a.docstatus is null or a.docstatus != 1 or a.property_unit != h.property_unit
			or h.keys_issued != 1 or u.status != 'Handed Over'
			or exists (select 1 from `tabProperty Handover Defect` d where d.parent = h.name and d.status != 'Rectified'))""")


@check("Handover", "A home shown as handed over has its handover on record")
def handover_is_on_record():
	return names("""
		select u.name from `tabProperty Unit` u where u.status = 'Handed Over' and not exists (
			select 1 from `tabProperty Handover` h where h.property_unit = u.name and h.status = 'Handed Over')""")


# ---- land ----
@check("Land", "The owners' shares of a parcel make 100%")
def shares_make_the_whole():
	return names("""
		select p.name from `tabLand Parcel` p left join `tabLand Parcel Owner Row` o on o.parent = p.name
		group by p.name having abs(coalesce(sum(o.share_percent), 0) - 100) > %s""", CENT)


@check("Land", "Land that was bought has its price, deed and day; a project is on land of its own")
def bought_land_is_complete():
	return names("""
		select name from `tabLand Parcel` where status = 'Acquired'
			and (coalesce(acquisition_price, 0) <= 0 or coalesce(deed_reference, '') = '' or acquisition_date is null)""") + names("""
		select p.name from `tabProject` p join `tabLand Parcel` l on l.name = p.land_parcel
		where l.status != 'Acquired' or l.company != p.company or coalesce(l.linked_project, '') != p.name""")


# ---- stores and buying ----
@check("Stores", "What is in store is what the last movement left there")
def stock_adds_up():
	# a stock count writes down what was found, not a movement, so movements cannot simply be added up
	return [f"{r.item_code} in {r.warehouse}" for r in sql("""
		select b.item_code, b.warehouse from `tabBin` b
		left join (select item_code, warehouse, qty_after_transaction as left_there, row_number() over (
				partition by item_code, warehouse order by posting_date desc, posting_time desc, creation desc) as nth
			from `tabStock Ledger Entry` where is_cancelled = 0) s
			on s.item_code = b.item_code and s.warehouse = b.warehouse and s.nth = 1
		where abs(coalesce(b.actual_qty, 0) - coalesce(s.left_there, 0)) > 0.001 or b.actual_qty < -0.001""")]


@check("Buying", "Goods received are on the order they came for")
def received_against_order():
	# as ERPNext counts it: everything that came, the rejected too, on a receipt or on a bill that took it into store
	return names("""
		select o.parent from `tabPurchase Order Item` o join `tabPurchase Order` p on p.name = o.parent
		left join (
			select line, sum(qty) as came from (
				select purchase_order_item as line, received_qty * conversion_factor as qty
				from `tabPurchase Receipt Item` where docstatus = 1
				union all
				select i.po_detail, i.received_qty * i.conversion_factor
				from `tabPurchase Invoice Item` i join `tabPurchase Invoice` b on b.name = i.parent
				where i.docstatus = 1 and b.update_stock = 1
			) both_ways group by line
		) r on r.line = o.name
		where p.docstatus = 1 and abs(coalesce(o.received_qty, 0) * coalesce(o.conversion_factor, 1) - coalesce(r.came, 0)) > 0.001
		group by o.parent""")


# ---- money ----
@check("Accounts", "Each company's books balance")
def books_balance():
	# the company itself is the record here
	return names("""
		select company from `tabGL Entry` where is_cancelled = 0 group by company having abs(sum(debit) - sum(credit)) > %s""", CENT)


@check("Accounts", "Every posting balances")
def postings_balance():
	return names("""
		select voucher_no from `tabGL Entry` where is_cancelled = 0 and voucher_type != 'Period Closing Voucher'
		group by voucher_type, voucher_no having abs(sum(debit) - sum(credit)) > %s""", CENT)


@check("Accounts", "Every receipt is in the books, for its amount")
def receipts_are_posted():
	return names("""
		select p.name from `tabPayment Entry` p
		left join `tabGL Entry` g on g.voucher_type = 'Payment Entry' and g.voucher_no = p.name and g.is_cancelled = 0 and g.account = p.paid_to
		where p.docstatus = 1 and p.payment_type = 'Receive'
		group by p.name, p.base_received_amount having abs(coalesce(sum(g.debit - g.credit), 0) - p.base_received_amount) > %s""", CENT)


@check("Accounts", "The Finance screen shows what the books say")
def finance_screen_is_right():
	from primeos.prime_os.finance_report import group_summary

	shown = group_summary()
	booked = {
		r.root_type: flt(r.total) for r in sql("""
			select a.root_type, sum(g.debit - g.credit) as total from `tabGL Entry` g join `tabAccount` a on a.name = g.account
			where g.is_cancelled = 0 and g.posting_date between %s and %s group by a.root_type""",
			shown["period_start"], shown["period_end"])
	}
	income, expense = -booked.get("Income", 0), booked.get("Expense", 0)
	figures = (("income", "revenue_ytd", income), ("expenses", "expenses_ytd", expense), ("profit", "net_profit_ytd", income - expense))
	return [what for what, key, expected in figures if abs(flt(shown[key]) - expected) > CENT]


@check("Homes", "The dashboard counts every home once")
def dashboard_counts_homes():
	from primeos.prime_os.dashboard import executive_summary

	shown = executive_summary()
	counted = shown["units_available"] + shown["units_reserved"] + shown["units_sold"]
	return [] if counted == frappe.db.count("Property Unit") else [f"{counted} of {frappe.db.count('Property Unit')}"]


@check("Accounts", "Every company that sells homes can take a payment")
def can_take_payments():
	from primeos.prime_os.collections import paid_into

	modes = frappe.get_all("Mode of Payment", filters={"enabled": 1}, pluck="name")
	out = []
	for company in names("select distinct company from `tabProperty Unit` where coalesce(company, '') != ''"):
		for mode in modes:
			try:
				paid_into(mode, company)
				break
			except frappe.ValidationError:
				frappe.clear_last_message()
		else:
			out.append(company)
	return out


# ---- records that belong together ----
# (kind, the field naming the other record, its kind)
SAME_COMPANY = (
	("Property Unit", "project", "Project"), ("Unit Type", "project", "Project"),
	("Property Quotation", "property_unit", "Property Unit"), ("Reservation", "property_unit", "Property Unit"),
	("Sales Agreement", "property_unit", "Property Unit"), ("Sales Agreement", "reservation", "Reservation"),
	("Sale Payment Plan", "property_unit", "Property Unit"), ("Commission Entry", "sales_agreement", "Sales Agreement"),
	("Payment Entry", "prime_sale_payment_plan", "Sale Payment Plan"),
	("Property Handover", "sales_agreement", "Sales Agreement"), ("Site Visit", "project", "Project"),
	("Construction Milestone", "project", "Project"), ("Site Progress Report", "project", "Project"),
	("BOQ", "project", "Project"), ("Payment Plan Template", "project", "Project"),
	("Sales Target", "sales_agent", "Sales Agent"), ("Project", "land_parcel", "Land Parcel"),
	("Purchase Order", "project", "Project"), ("Lead", "prime_project", "Project"),
)


@check("Records", "Records that belong together are in the same company")
def companies_agree():
	out = []
	for doctype, field, other in SAME_COMPANY:
		if not frappe.db.has_column(doctype, field):
			continue
		found = names(f"""
			select d.name from `tab{doctype}` d join `tab{other}` o on o.name = d.`{field}`
			where coalesce(d.company, '') != coalesce(o.company, '')""")
		out += [f"{doctype} {n}" for n in found]
	return out


@check("Records", "A home, its type and its project belong together")
def homes_are_of_their_project():
	return names("""
		select u.name from `tabProperty Unit` u join `tabUnit Type` t on t.name = u.unit_type
		where t.project != u.project""")


@check("Records", "No record points at one that is gone")
def nothing_dangles():
	out = []
	for doctype in frappe.get_all("DocType", filters={"module": ["in", PRIMEOS_MODULES], "issingle": 0, "is_virtual": 0}, pluck="name"):
		meta = frappe.get_meta(doctype)
		who = "concat(d.parenttype, ' ', d.parent)" if meta.istable else "d.name"
		for df in meta.get_link_fields():
			other = frappe.get_meta(df.options)
			if other.issingle or other.get("is_virtual") or df.get("is_virtual"):
				continue
			for name in names(f"""
				select distinct {who} from `tab{doctype}` d left join `tab{df.options}` o on o.name = d.`{df.fieldname}`
				where coalesce(d.`{df.fieldname}`, '') != '' and o.name is null limit 50"""):
				# whatever is named by a person's name is said by its kind only
				out.append(f"{doctype} ({df.fieldname})" if doctype in PEOPLE else f"{name} ({df.fieldname})")
	return out


# ---- people and papers ----
@check("Legal", "A signed contract says who signed and when")
def signatures_are_complete():
	return names("""
		select name from `tabContract` where docstatus = 1 and is_signed = 1
			and (coalesce(signee, '') = '' or signed_on is null or date(signed_on) > %s)""", add_days(nowdate(), 1))


@check("Staff", "Nobody who has left can still sign in")
def leavers_are_out():
	return names("""
		select e.name from `tabEmployee` e join `tabUser` u on u.name = e.user_id
		where e.status = 'Left' and u.enabled = 1""")


@check("Staff", "Nothing of the platform's is kept on this site")
def platform_is_elsewhere():
	return [d for d in ("Tenant", "Tenant Event", "Tenant Check Run", "Platform Enquiry") if frappe.db.count(d)]
