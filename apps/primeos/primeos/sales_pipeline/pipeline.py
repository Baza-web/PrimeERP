"""Small read helpers for the Sales Pipeline screen. Writes go through the doctypes themselves."""

import frappe
from frappe.utils import flt

from primeos.prime_os.access import company_filters, company_scope
from primeos.property.offer import promised
from primeos.sales_pipeline.discount_approval import max_discount_percent_for_user


@frappe.whitelist()
def agreement_defaults(reservation):
	"""What a Sales Agreement drawn up from this reservation starts from: the unit's list price,
	and the discount already approved on the reservation's quotation, or the price it was offered at (none if there
	is neither)."""
	doc = frappe.get_doc("Reservation", reservation)
	doc.check_permission("read")

	discount = 0
	if doc.quotation:
		quote = frappe.db.get_value(
			"Property Quotation", doc.quotation,
			["property_unit", "customer", "discount_amount", "discount_status", "status", "price_is_demo"], as_dict=True,
		)
		# a discount agreed on a demo price says nothing about the real one
		if (
			quote and not quote.price_is_demo and quote.discount_status == "Approved" and quote.status not in ("Rejected", "Expired")
			and quote.property_unit == doc.property_unit and quote.customer == doc.customer
		):
			discount = flt(quote.discount_amount)

	price = flt(frappe.db.get_value("Property Unit", doc.property_unit, "list_price"))
	if offered := promised(doc.name):
		# what the buyer said yes to on their page, whatever the price list says now
		discount = max(discount, price - offered)

	return {
		"reservation": doc.name,
		"customer": doc.customer,
		"property_unit": doc.property_unit,
		"sales_agent": doc.sales_agent,
		"sale_price": price,
		"discount_amount": discount,
	}


@frappe.whitelist()
def summary(company=None):
	"""Headline figures for the Sales Pipeline screen, counted over every record the user's
	companies hold rather than over whichever page of a list the browser has loaded. A doctype
	the user cannot read contributes nothing.

	`max_discount_percent` is the user's own discount authority and `draft_agreement_reservations`
	the reservations that already have a draft agreement; both only decide which buttons the
	screen offers, and the server checks each action again."""
	scope = company_filters(company_scope(company))

	def readable(doctype):
		return frappe.has_permission(doctype, "read")

	out = {
		"active_reservations": 0, "pending_discounts": 0, "signed_agreements": 0, "signed_value": 0,
		"draft_agreement_reservations": [],
		"max_discount_percent": flt(max_discount_percent_for_user(frappe.session.user)),
	}
	if readable("Reservation"):
		out["active_reservations"] = frappe.db.count("Reservation", {"status": "Active", **scope})
	if readable("Property Quotation"):
		out["pending_discounts"] = frappe.db.count(
			"Property Quotation", {"discount_status": "Pending Approval", **scope}
		)
	if readable("Sales Agreement"):
		signed = frappe.get_all(
			"Sales Agreement", filters={"docstatus": 1, **scope}, fields=["sale_price", "discount_amount"]
		)
		out["signed_agreements"] = len(signed)
		out["signed_value"] = sum(flt(a.sale_price) - flt(a.discount_amount) for a in signed)
		out["draft_agreement_reservations"] = frappe.get_all(
			"Sales Agreement", filters={"docstatus": 0, **scope}, pluck="reservation"
		)
	return out
