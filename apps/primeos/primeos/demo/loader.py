# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Puts the sample data on a site (see demo/__init__.py), through the app's own flows."""

import frappe
from frappe.utils import add_days, cint, flt, get_datetime, getdate, now_datetime, nowdate

from primeos.demo import data, registry
from primeos.prime_os import collections, legal
from primeos.prime_os.branding import TEST_COMPANIES
from primeos.prime_os.crm_report import convert_lead
from primeos.prime_os.quiet import quiet

CURRENCY = "LKR"
# held only while loading, so that the sample's discounts pass the real approval; gone at the end
APPROVER = "Sample Data Approver"


def check_site(confirm):
	from primeos.tenant_setup import is_platform_site

	if confirm != frappe.local.site:
		frappe.throw(f"Say which site you mean: confirm='{frappe.local.site}' is this one.")
	if is_platform_site():
		frappe.throw("This is the platform's own site. Sample data belongs on a business's site.")
	if frappe.session.user != "Administrator":
		frappe.throw("Only the server may load or remove sample data.", frappe.PermissionError)


def load(confirm=None):
	"""Fill this site with sample data. `confirm` is this site's name. Refused if it is already
	there. All of it is put in, or none."""
	check_site(confirm)
	if registry.loaded() or frappe.db.count(registry.DOCTYPE):
		frappe.throw("Sample data is already on this site. Remove it first to load it afresh.")
	made = []
	started = str(now_datetime())
	before = registry.series()
	try:
		with quiet(on_insert=lambda doc: made.append((doc.doctype, doc.name))):
			Loader().run()
			reminders = _no_reminders()
			records = registry.note(made)
			after = registry.series()
			changed = {k: v for k, v in after.items() if before.get(k) != v}
			registry.set_details({
				"loaded_on": nowdate(), "loaded_at": started, "reminders": reminders,
				"series": {"before": {k: before[k] for k in changed if k in before}, "after": changed},
			})
	except Exception:
		frappe.db.rollback()
		raise
	frappe.local.message_log = []
	return {"records": records, "by_kind": registry.status()["by_kind"]}


def _no_reminders():
	"""HRMS writes to everybody in a company on a birthday and a work anniversary, and nobody is to
	be congratulated who does not exist. Switched off until the sample is removed (removal.py)."""
	kept = {}
	for field in ("send_birthday_reminders", "send_work_anniversary_reminders"):
		if frappe.get_meta("HR Settings").has_field(field) and cint(frappe.db.get_single_value("HR Settings", field)):
			kept[field] = 1
			frappe.db.set_single_value("HR Settings", field, 0, update_modified=False)
	return kept


def _phone(number):
	return f"077 000 {number:04d}"


def _email(name):
	return "".join(c for c in name.lower().replace(" ", ".") if c.isalnum() or c == ".") + "@example.com"


class Loader:
	def __init__(self):
		self.today = getdate(nowdate())
		self.first_day = frappe.db.get_value("Fiscal Year", {"disabled": 0}, "min(year_start_date)")
		if not self.first_day:
			frappe.throw("This site has no fiscal year yet, so nothing can be posted. Add one first.")
		self.companies = self._companies()
		self.projects, self.units, self.stages, self.templates, self.agents = {}, {}, {}, {}, {}
		self.leads, self.customers, self.agreements, self.suppliers, self.warehouses = [], {}, {}, [], {}

	def _companies(self):
		"""The site's own companies in LKR, those that can take a customer's payment first."""
		rows = frappe.get_all(
			"Company", filters={"name": ["not like", TEST_COMPANIES], "default_currency": CURRENCY, "is_group": 0},
			fields=["name", "abbr"], order_by="creation, name",
		)
		able = [r for r in rows if _way_to_pay(r.name)]
		if not able:
			frappe.throw("No company here in LKR has a cash or bank account to receive money in. Set one first.")
		return able + [r for r in rows if r not in able]

	def company(self, place):
		return self.companies[place % len(self.companies)].name

	def day(self, offset):
		"""A day so many days from today, kept inside the site's fiscal years."""
		return max(getdate(add_days(self.today, offset)), getdate(self.first_day))

	def make(self, doctype, **values):
		doc = frappe.get_doc({"doctype": doctype, **values})
		doc.insert()
		return doc

	def run(self):
		self.approver_role(True)
		self.land()
		self.projects_and_homes()
		self.payment_templates()
		self.sales_people()
		self.leads_and_customers()
		self.visits()
		for deal in data.DEALS:
			self.deal(*deal)
		self.finish_a_stage()
		self.handovers()
		self.issues()
		self.purchasing()
		self.bills()
		self.contracts()
		self.employees()
		self.targets()
		self.approver_role(False)

	def approver_role(self, wanted):
		if wanted:
			self.make("Role", role_name=APPROVER, desk_access=0)
			self.make("Discount Approval Threshold", role=APPROVER, max_discount_percent=100)
		else:
			for doctype in ("Discount Approval Threshold", "Role"):
				frappe.delete_doc(doctype, APPROVER, force=True, delete_permanently=True)
		frappe.clear_cache(user="Administrator")

	# ---- land, projects, homes ----
	def land(self):
		for number, (name, kind, company, reg, address) in enumerate(data.LANDOWNERS, start=1):
			self.make(
				"Landowner", owner_name=name, owner_type=kind, company=self.company(company), nic_or_reg_no=reg,
				phone=_phone(number), email=_email(name), address=address,
			)
		self.parcels = {}
		for name, company, status, location, perches, asking, owners, checks, bought in data.PARCELS:
			values = {}
			if bought:
				price, deed, day = bought
				values = {"acquisition_price": price, "deed_reference": deed, "acquisition_date": self.day(day)}
			self.parcels[name] = self.make(
				"Land Parcel", parcel_name=name, company=self.company(company), status=status, location=location,
				extent_perches=perches, asking_price=asking,
				owners=[{"landowner": owner, "share_percent": share} for owner, share in owners],
				due_diligence=[{"item": item, "status": state, "target_date": self.day(20)} for item, state in checks],
				remarks="Sample data", **values,
			)

	def projects_and_homes(self):
		from primeos.prime_os.project_budget import set_budget_status

		for key, p in data.PROJECTS.items():
			name = self.parcels[p["parcel"]].create_project()
			project = frappe.get_doc("Project", name)
			status, lines = p["budget"]
			project.update({
				"expected_start_date": self.day(p["starts"]), "expected_end_date": self.day(p["ends"]),
				"notes": "Sample data: this project does not exist.",
				"budget_lines": [{"category": c, "description": d, "budgeted_amount": a} for c, d, a in lines],
			})
			project.save()
			set_budget_status(name, "Submitted for Approval")
			if status == "Approved":
				set_budget_status(name, "Approved", sum(a for _c, _d, a in lines))
			self.projects[key] = frappe._dict(name=name, company=project.company, **{k: p[k] for k in ("prefix",)})
			self.homes(key, p)
			self.building_stages(key, p)
			for day, percent, text in p["reports"]:
				self.make(
					"Site Progress Report", project=name, report_date=self.day(day), overall_percent_complete=percent,
					narrative=text,
				)

	def homes(self, key, p):
		project = self.projects[key]
		types = []
		for type_name, kind, bedrooms, size, residence, rate, places in p["types"]:
			top = residence == "Penthouse"
			count = 2 if top else len(places) * (p["floors"] - (1 if key == "nelum" else 0))
			doc = self.make(
				"Unit Type", type_name=type_name, project=project.name, kind=kind, bedrooms=bedrooms, size_sqft=size,
				residence_class=residence, unit_count=count, is_sample_data=1,
			)
			types.append((doc.name, size, rate, places, top))
		penthouse = next((t for t in types if t[4]), None)
		for floor in range(1, p["floors"] + 1):
			whole_top = penthouse and floor == p["floors"]
			for place in range(1, (2 if whole_top else len(p["views"])) + 1):
				unit_type, size, rate, _places, _top = penthouse if whole_top else next(t for t in types if place in t[3])
				code = f"{p['prefix']}-{floor:02d}{place:02d}" if p["floors"] > 1 else f"{p['prefix']}-{place:02d}"
				# each floor up adds one per cent
				price = round(size * rate * (1 + (floor - 1) / 100), -4)
				self.units[code] = self.make(
					"Property Unit", unit_code=code, project=project.name, company=project.company, unit_type=unit_type,
					tower=p["tower"], floor_no=str(floor), view=p["views"][place - 1], size_sqft=size, status="Available",
					list_price=price, is_sample_data=1,
				).name

	def building_stages(self, key, p):
		self.stages[key] = []
		for number, (name, weight, status, percent, target, done) in enumerate(p["stages"], start=1):
			# the second stage of the tower is finished later on (finish_a_stage), as it would be
			later = key == "nelum" and number == 2
			self.stages[key].append(self.make_stage(
				self.projects[key].name, name, number, weight, "In Progress" if later else status, 90 if later else percent,
				self.day(target), None if later or done is None else self.day(done),
			))

	def make_stage(self, project, name, number, weight, status, percent, target, done):
		doc = frappe.get_doc({
			"doctype": "Construction Milestone", "project": project, "milestone_name": name, "sequence": number,
			"weight": weight, "status": status, "percent_complete": percent, "target_date": target,
			"actual_completion_date": done, "is_sample_data": 1,
		})
		doc.insert(ignore_permissions=True)
		return doc.name

	def finish_a_stage(self):
		"""The structure is finished, twelve days late: the instalments due with it move along."""
		doc = frappe.get_doc("Construction Milestone", self.stages["nelum"][1])
		doc.update({"status": "Completed", "actual_completion_date": self.day(data.PROJECTS["nelum"]["stages"][1][5])})
		doc.save()
		# an edited stage counts as real from then on; this edit was ours
		doc.db_set("is_sample_data", 1, update_modified=False)

	def payment_templates(self):
		for key, (project, name, rows) in data.TEMPLATES.items():
			self.templates[key] = self.make(
				"Payment Plan Template", template_name=name, project=self.projects[project].name,
				installments=[{
					"installment_no": number, "period_label": label, "percent_of_price": share,
					"due_date_basis": "Calendar Month from Agreement Date" if stage is None else "Construction Milestone",
					"milestone": None if stage is None else self.stages[project][stage],
				} for number, (label, share, stage) in enumerate(rows, start=1)],
			).name

	# ---- people and sales ----
	def sales_people(self):
		for number, (key, name, kind, company, project, boss, rates, joined) in enumerate(data.AGENTS, start=101):
			self.agents[key] = self.make(
				"Sales Agent", agent_name=name, agent_type=kind, company=self.company(company),
				project=self.projects[project].name, reports_to=self.agents.get(boss), join_date=self.day(joined), is_active=1,
				commission_structure=[{"tier": t, "condition": c, "rate_percent": r} for t, c, r in rates],
				contact_phone=_phone(number), contact_email=_email(name),
			).name

	def leads_and_customers(self):
		group = _leaf("Customer Group", "Individual")
		territory = _leaf("Territory", "Sri Lanka")
		for number, (first, last, project, status, interest, convert) in enumerate(data.LEADS, start=201):
			where = self.projects[project]
			lead = self.make(
				"Lead", first_name=first, last_name=last, company=where.company, status=status, territory=territory,
				email_id=_email(f"{first} {last}"), mobile_no=_phone(number), prime_project=where.name,
				prime_unit_interest=self._interest(interest, project), country="Sri Lanka", city="Colombo",
			)
			self.leads.append(lead.name)
			if convert:
				self.customers[f"{first} {last}"] = convert_lead(lead.name, group, "Individual")["customer"]
		for number, name in enumerate(data.CUSTOMERS, start=301):
			self.customers[name] = self.make(
				"Customer", customer_name=name, customer_type="Individual", customer_group=group, territory=territory,
				mobile_no=_phone(number), email_id=_email(name),
			).name

	def _interest(self, text, project):
		field = frappe.get_meta("Lead").get_field("prime_unit_interest")
		if not text or field.fieldtype != "Link":
			return text or None
		bedrooms = text.split(",")[0].strip()
		return frappe.db.get_value(field.options, {"project": self.projects[project].name, "type_name": bedrooms})

	def visits(self):
		for lead, home, day, agent, status, feedback in data.VISITS:
			project = frappe.db.get_value("Property Unit", self.units[home], "project")
			self.make(
				"Site Visit", lead=self.leads[lead], property_unit=self.units[home], project=project,
				scheduled_on=get_datetime(f"{self.day(day)} 10:30:00"), conducted_by=self.agents[agent], status=status,
				feedback=feedback,
			)

	def deal(self, home, customer, agent, how, discount, day, plan, paid):
		unit = frappe.db.get_value("Property Unit", self.units[home], ["name", "company", "list_price"], as_dict=True)
		customer = self.customers[customer]
		off = round(unit.list_price * discount / 100, -3)
		lapsed = how == "quote lapsed"
		quote = self.make(
			"Property Quotation", customer=customer, property_unit=unit.name, company=unit.company,
			lead=frappe.db.get_value("Customer", customer, "lead_name"), quoted_price=unit.list_price, discount_amount=off,
			valid_till=self.day(day + 30) if lapsed else self.day(30),
			status="Expired" if lapsed else "Sent" if how in ("quoted", "discount asked", "discount refused") else "Accepted",
		)
		if off and how == "discount refused":
			quote.reject_discount(unit.list_price, off)
		elif off and how != "discount asked":
			quote.approve_discount(unit.list_price, off)
		if how in ("quoted", "discount asked", "discount refused", "quote lapsed"):
			return

		waiting = how in ("reserved", "draft")
		reservation = self.make(
			"Reservation", property_unit=unit.name, customer=customer, quotation=quote.name,
			sales_agent=self.agents.get(agent), reservation_fee=250_000, reserved_on=self.day(day - (0 if waiting else 7)),
			expiry_date=self.day(max(day, -7) + 21) if waiting else self.day(day + 14),
		)
		if how == "expired":
			reservation.mark_expired()
		elif how == "cancelled":
			reservation.cancel_reservation()
		if waiting and how == "reserved" or how in ("expired", "cancelled"):
			return

		agreement = self.make(
			"Sales Agreement", reservation=reservation.name, customer=customer, property_unit=unit.name,
			company=unit.company, sale_price=unit.list_price, discount_amount=off, agreement_date=self.day(day),
			sales_agent=self.agents.get(agent),
		)
		if how == "draft":
			return
		agreement.submit()
		self.agreements[home] = agreement.name
		if plan:
			self.collect(agreement.create_payment_plan(self.templates[plan]), paid)
		if how == "signed then cancelled":
			agreement.reload()
			agreement.cancel()
			frappe.get_doc("Reservation", reservation.name).cancel_reservation()

	def collect(self, plan, paid):
		doc = frappe.get_doc("Sale Payment Plan", plan)
		rows = {row.installment_no: row for row in doc.installments}
		mode = _way_to_pay(doc.company)
		for number, share, day in paid:
			when = min(max(self.day(day), getdate(doc.anchor_date)), self.today)
			collections.receive_payment(
				doc.name, rows[number].name, flt(rows[number].amount * share, 2), mode, posting_date=str(when),
				reference_no=f"SAMPLE-{doc.name[-5:]}-{number}", reference_date=str(when),
			)

	def targets(self):
		for agent, starts, ends, units, value in data.TARGETS:
			self.make(
				"Sales Target", sales_agent=self.agents[agent], period_start=self.day(starts), period_end=self.day(ends),
				target_units=units, target_value=value,
			)

	# ---- after the sale ----
	def handovers(self):
		for home, status, planned, inspected, given, keys, defects in data.HANDOVERS:
			self.make(
				"Property Handover", sales_agreement=self.agreements[home], status=status, scheduled_date=self.day(planned),
				inspection_date=self.day(inspected) if inspected else None, handover_date=self.day(given) if given else None,
				keys_issued=keys, handover_certificate_number="SAMPLE-HC-01" if given else None,
				defects=[{
					"description": what, "severity": bad, "status": state,
					"rectified_date": self.day(-16) if state == "Rectified" else None,
				} for what, bad, state in defects],
			)

	def issues(self):
		for home, subject, status, text, day in data.ISSUES:
			customer, unit, company = frappe.db.get_value(
				"Sales Agreement", self.agreements[home], ["customer", "property_unit", "company"]
			)
			self.make(
				"Issue", subject=subject, customer=customer, status=status, description=text, company=company,
				project=frappe.db.get_value("Property Unit", unit, "project"), prime_property_unit=unit,
				opening_date=self.day(day),
			)

	# ---- buying, stores, engineering ----
	def purchasing(self):
		for number, (name, contractor, trade, license_no) in enumerate(data.SUPPLIERS, start=401):
			self.suppliers.append(self.make(
				"Supplier", supplier_name=name, supplier_type="Company", country="Sri Lanka", is_contractor=contractor,
				trade=trade, license_no=license_no, mobile_no=_phone(number), email_id=_email(name),
			).name)
		for code, name, group, unit, _rate in data.ITEMS:
			self.make("Item", item_code=code, item_name=name, item_group=_leaf("Item Group", group), stock_uom=unit, is_stock_item=1)
		rates = {code: rate for code, _n, _g, _u, rate in data.ITEMS}
		for project in self.projects.values():
			label = {"NC": "Nelum Court site store", "SR": "Sandalwood Rise site store", "TB": "Thambili Bay site store"}
			project.warehouse = self.make(
				"Warehouse", warehouse_name=label[project.prefix], company=project.company, project=project.name,
				parent_warehouse=frappe.db.get_value("Warehouse", {"company": project.company, "is_group": 1, "parent_warehouse": ["in", ("", None)]}),
			).name
		for key, supplier, ordered, wanted, state, lines in data.ORDERS:
			project = self.projects[key]
			order = self.make(
				"Purchase Order", supplier=self.suppliers[supplier], company=project.company, project=project.name,
				transaction_date=self.day(ordered), schedule_date=self.day(wanted), currency=CURRENCY, conversion_rate=1,
				set_warehouse=project.warehouse,
				items=[{
					"item_code": code, "qty": quantity, "rate": rates[code], "warehouse": project.warehouse,
					"schedule_date": self.day(wanted), "project": project.name,
				} for code, quantity in lines],
			)
			if state == "draft":
				continue
			order.submit()
			if state in ("part", "full"):
				self.receive(order.name, self.day(min(wanted, -1) if wanted < 0 else ordered + 7), 0.5 if state == "part" else 1)
		for key, day, lines in data.USED_ON_SITE:
			project = self.projects[key]
			self.make(
				"Stock Entry", stock_entry_type="Material Issue", company=project.company, project=project.name,
				set_posting_time=1, posting_date=self.day(day), from_warehouse=project.warehouse,
				items=[{"item_code": code, "qty": quantity, "s_warehouse": project.warehouse} for code, quantity in lines],
			).submit()

	def receive(self, order, when, share):
		from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

		receipt = make_purchase_receipt(order)
		receipt.update({"set_posting_time": 1, "posting_date": when, "posting_time": "09:00:00"})
		for row in receipt.items:
			row.qty = row.received_qty = flt(row.qty * share, 0)
		receipt.insert()
		receipt.submit()

	def bills(self):
		for key, approved, lines in data.BOQS:
			boq = self.make("BOQ", project=self.projects[key].name, status="Draft", items=[
				{"category": c, "description": d, "uom": u, "quantity": q, "rate": r} for c, d, u, q, r in lines
			])
			if approved:
				boq.approve(boq.total_amount)

	def contracts(self):
		for kind, party, project, starts, ends, signee, signed, terms in data.CONTRACTS:
			where = self.projects[project]
			contract = self.make(
				"Contract", party_type=kind, party_name=self.suppliers[party] if kind == "Supplier" else self.customers[party],
				company=where.company, start_date=self.day(starts), end_date=self.day(ends), contract_terms=f"<p>{terms}</p>",
				document_type="Project", document_name=where.name,
			)
			if signee:
				legal.sign_contract(contract.name, signee, str(self.day(signed)))

	def employees(self):
		for number, (first, last, gender, company, department, job, born, joined) in enumerate(data.EMPLOYEES, start=501):
			if not frappe.db.exists("Designation", job):
				self.make("Designation", designation_name=job)
			company = self.company(company)
			doc = self.make(
				"Employee", first_name=first, last_name=last, gender=gender, date_of_birth=born, status="Active",
				date_of_joining=add_days(self.today, joined), company=company, designation=job, employment_type="Full-time" if frappe.db.exists("Employment Type", "Full-time") else None,
				department=frappe.db.get_value("Department", {"department_name": department, "company": company}),
				cell_number=_phone(number),  # no email: HRMS writes to every address it finds
			)
			if first == data.LEFT[0]:
				doc.update({"status": "Left", "relieving_date": self.day(data.LEFT[1])})
				doc.save()


def _way_to_pay(company):
	"""A way of paying whose money has somewhere to go in this company: the bank before cash."""
	own = frappe.db.get_value("Company", company, "default_currency")
	for kind in ("Bank", "Cash"):
		for mode in frappe.get_all("Mode of Payment", filters={"enabled": 1, "type": kind}, pluck="name", order_by="name"):
			try:
				account = collections.paid_into(mode, company)
			except frappe.ValidationError:
				frappe.clear_last_message()
				continue
			# receipts here are in the company's own money
			if frappe.db.get_value("Account", account, "account_currency") in (own, None, ""):
				return mode
	return None


def _leaf(doctype, wanted):
	"""This group if the site has it, else any that is not a heading."""
	if frappe.db.exists(doctype, {"name": wanted, "is_group": 0}):
		return wanted
	return frappe.db.get_value(doctype, {"is_group": 0, "name": ["not like", TEST_COMPANIES]}, order_by="lft")
