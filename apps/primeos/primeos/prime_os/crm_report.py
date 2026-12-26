# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""CRM: a single contact master view over Leads and Customers (DATABASE_ARCHITECTURE.md §2's
`crm (customer master)` row, BRD.md's general CRM scope).

No new doctype -- ERPNext's own `Lead` (already extended with `prime_project`/
`prime_unit_interest` Custom Fields in Phase 3) and `Customer` are the single customer master,
exactly as §2 specifies; a parallel `primeos` contact table would duplicate that master.

The approved mockup (`docs/design/crm-mockup.html`) also shows a "Lead Score" (0-100, a
weighted-scoring model), "NPS (90d)", "Avg. Response Time", customer segments (High Net
Worth/Repeat Buyer/Broker-sourced/...), an "At-Risk Accounts" KPI, and a call/email/schedule
activity timeline per contact. None of these have a real data model anywhere in this project --
no scoring weights, no satisfaction survey, no response-time tracking, no segment taxonomy, and
no communication log have ever been confirmed -- so none of them are built. This mirrors the
Executive Dashboard's own precedent exactly: show only what is actually computed from stored
data, caption each figure with what backs it, and leave out what would otherwise have to be
invented.

What IS real and shown instead: each Lead's actual ERPNext `status` (the native Lead/Open/
Replied/Opportunity/Quotation/Lost Quotation/Interested/Converted/Do Not Contact enum, not an
invented one) plus a `pipeline_stage` derived live -- not stored, so it can never go stale --
from whether a real Site Visit or Property Quotation exists for that lead (the same already-built
Phase 3 sales pipeline `group_performance_report.py` reports on, reused here rather than
re-derived with different logic). Each Customer's real linked units come from a live join against
Reservation and submitted (docstatus=1) Sales Agreement records, the same "only show it if it is
actually linked" discipline `documents_report.py` applies to attachments.

Company scoping (DATABASE_ARCHITECTURE.md §7): Leads carry a `company`, so a company-restricted
user sees only their companies' Leads (a Lead with no company is not attributable to any
company, so -- like every PRIME OS report -- only unrestricted users see it). Customer is a
group-wide master with no company field, so every Customer stays listed, but `linked_units` only
shows units within the user's companies.
"""

import frappe

from primeos.prime_os.access import allowed_companies, company_filters, company_scope

OPEN_LEAD_STATUSES = {"Lead", "Open", "Replied", "Opportunity", "Quotation", "Interested"}


@frappe.whitelist()
def list_leads():
	frappe.has_permission("Lead", "read", throw=True)

	leads = frappe.get_all(
		"Lead",
		filters=company_filters(company_scope()),
		fields=[
			"name", "lead_name", "company_name", "status", "source", "lead_owner", "lead_owner.full_name as owner_name", "company",
			"prime_project", "prime_project.project_name as project_name", "prime_enquiry", "prime_marketing_link.title as came_from", "mobile_no", "email_id", "territory", "modified",
		],
		order_by="modified desc",
		limit_page_length=0,
	)
	if not leads:
		return []

	names = [row.name for row in leads]
	has_site_visit = set(frappe.get_all("Site Visit", filters={"lead": ["in", names], "status": ["!=", "Requested"]}, pluck="lead"))
	has_quotation = set(
		frappe.get_all("Property Quotation", filters={"lead": ["in", names]}, pluck="lead")
	)

	for row in leads:
		if row.status == "Converted":
			row["pipeline_stage"] = "Converted"
		elif row.name in has_quotation:
			row["pipeline_stage"] = "Quotation"
		elif row.name in has_site_visit:
			row["pipeline_stage"] = "Site Visit"
		else:
			row["pipeline_stage"] = "New"

	return leads


# where a customer meets a company: (doctype, the field holding the customer)
CUSTOMER_RECORDS = (
	("Sales Agreement", "customer"), ("Sale Payment Plan", "customer"), ("Reservation", "customer"),
	("Sales Invoice", "customer"), ("Payment Entry", "party"), ("Contract", "party_name"),
	("Property Quotation", "customer"), ("Issue", "customer"),
)


def _customers_of(customers, scope, theirs):
	"""For someone kept to some of the companies: the customers those companies deal with, and the
	ones nobody has dealt with yet (just entered, say). A customer known only to another company is
	left out: the list carries phone numbers and email addresses."""
	if not customers:
		return []
	known, names = set(), [c.name for c in customers]
	for doctype, field in CUSTOMER_RECORDS:
		meta = frappe.get_meta(doctype)
		if not meta.has_field("company"):
			continue
		only = {"party_type": "Customer"} if meta.has_field("party_type") else {}
		for row in frappe.get_all(doctype, filters={**only, field: ["in", names]}, fields=[f"{field} as customer", "company"], distinct=True):
			known.add(row.customer)
			if row.company in scope:
				theirs.add(row.customer)
	# the company a customer first asked, when they were a lead
	asked = [c.lead_name for c in customers if c.lead_name]
	leads = dict(frappe.get_all("Lead", filters={"name": ["in", asked], "company": ["is", "set"]}, fields=["name", "company"], as_list=True)) if asked else {}
	for c in customers:
		if c.lead_name in leads:
			known.add(c.name)
			if leads[c.lead_name] in scope:
				theirs.add(c.name)
	return [c for c in customers if c.name in theirs or c.name not in known or c.owner == frappe.session.user]


@frappe.whitelist()
def list_customers():
	frappe.has_permission("Customer", "read", throw=True)

	customers = frappe.get_all(
		"Customer",
		fields=[
			"name", "customer_name", "customer_group", "territory", "customer_type",
			"mobile_no", "email_id", "lead_name", "modified", "owner",
		],
		order_by="modified desc",
		limit_page_length=0,
	)
	if not customers:
		return []

	names = [row.name for row in customers]
	scope = company_scope()
	reservation_filters = {"customer": ["in", names]}
	if scope is not None:
		# Reservation has no company of its own; it inherits its unit's.
		reservation_filters["property_unit"] = [
			"in", frappe.get_all("Property Unit", filters=company_filters(scope), pluck="name") or [""]
		]
	reservations = frappe.get_all(
		"Reservation", filters=reservation_filters, fields=["customer", "property_unit"]
	)
	agreements = frappe.get_all(
		"Sales Agreement",
		filters={"customer": ["in", names], "docstatus": 1, **company_filters(scope)},
		fields=["customer", "property_unit"],
	)

	if scope is not None:
		customers = _customers_of(customers, scope, {row.customer for row in reservations + agreements})

	units_by_customer = {}
	for row in reservations + agreements:
		units_by_customer.setdefault(row.customer, set()).add(row.property_unit)

	for row in customers:
		row["linked_units"] = sorted(units_by_customer.get(row.name, []))

	return customers


@frappe.whitelist()
def summary():
	leads = list_leads()
	customers = list_customers()
	return {
		"total_leads": len(leads),
		"open_leads": sum(1 for row in leads if row["status"] in OPEN_LEAD_STATUSES),
		"converted": sum(1 for row in leads if row["status"] == "Converted"),
		"total_customers": len(customers),
	}


@frappe.whitelist(methods=["POST"])
def convert_lead(lead: str, customer_group: str, customer_type: str | None = None):
	"""Turn a Lead into a Customer through ERPNext's own Lead -> Customer mapping (the same one
	Desk's "Create > Customer" uses), so the customer keeps its link back to the lead and the
	lead's status becomes Converted by ERPNext itself. The caller picks the Customer Group: the
	site default is a group node, which ERPNext refuses on a customer, and guessing one would be
	inventing business data."""
	frappe.has_permission("Customer", "create", throw=True)
	lead_doc = _open_lead(lead)
	customer = _become_customer(lead_doc, customer_group, customer_type)
	return {"customer": customer, "lead_status": frappe.db.get_value("Lead", lead_doc.name, "status")}


def _open_lead(lead):
	# Hold the lead's row for this transaction, so two conversions of the same lead (a double
	# click) run one after the other and the second one meets the "already converted" check.
	lead_doc = frappe.get_doc("Lead", lead, for_update=True)
	lead_doc.check_permission("write")
	scope = allowed_companies()
	if scope is not None and lead_doc.company not in scope:
		# Frappe's own check lets a blank company through; list_leads hides such leads from a
		# company-restricted user, so converting them is refused on the same rule.
		frappe.throw(frappe._("You do not have access to this lead."), frappe.PermissionError)
	return lead_doc


def _become_customer(lead_doc, customer_group, customer_type=None):
	"""The conversion itself, for callers that have settled who may do it: the CRM above, and whoever
	agrees to hold a home for a buyer (sales_pipeline/hold.py)."""
	from erpnext.crm.doctype.lead.lead import _make_customer

	# The lead was read with its row lock, so its status is the latest: ERPNext sets it to
	# Converted when the customer is created, which is what a second request sees here. The
	# customer lookup covers leads converted before that status existed on them.
	existing = frappe.db.get_value("Customer", {"lead_name": lead_doc.name})
	if existing or lead_doc.status == "Converted":
		frappe.throw(
			frappe._("Lead {0} is already converted to customer {1}.").format(lead_doc.name, existing)
			if existing else frappe._("Lead {0} is already converted.").format(lead_doc.name)
		)
	if frappe.db.get_value("Customer Group", customer_group, "is_group"):
		frappe.throw(frappe._("{0} is a group; pick a specific Customer Group.").format(customer_group))

	customer = _make_customer(lead_doc.name, ignore_permissions=True)
	customer.customer_group = customer_group
	if customer_type:
		customer.customer_type = customer_type
	# ERPNext also ties the lead's contact card to the customer, which a salesperson may not edit by
	# itself: it is part of the conversion they were allowed to make
	customer.insert(ignore_permissions=True)
	return customer.name


def validate_lead(doc, method=None):
	"""Lead validate hook: the project a lead is interested in has to belong to the lead's own
	company. The form only offers that company's projects, but the API would take any."""
	if doc.get("prime_project") and doc.company:
		project_company = frappe.db.get_value("Project", doc.prime_project, "company")
		if project_company and project_company != doc.company:
			frappe.throw(frappe._("Project {0} belongs to {1}, not {2}.").format(
				doc.prime_project, project_company, doc.company
			))
