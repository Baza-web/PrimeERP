# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, fmt_money

from primeos.prime_os.access import set_derived_company, stored, unchanged_since_stored
from primeos.property.doctype.unit_type.unit_type import CUSTOMISABLE_CLASSES
from primeos.sales_pipeline.discount_approval import check_discount_authority

MIN_HOMES_FOR_CUSTOMISATION = 2


def _homes_bought(customer, company, project, exclude=None):
	"""The homes this customer has signed agreements for in one project of one company."""
	filters = {"customer": customer, "company": company, "docstatus": 1}
	if exclude:
		filters["name"] = ["!=", exclude]
	units = frappe.get_all("Sales Agreement", filters=filters, pluck="property_unit")
	if not units:
		return set()
	return set(frappe.get_all(
		"Property Unit",
		filters={"name": ["in", units], "project": project, "company": company},
		pluck="name",
	))


class SalesAgreement(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if before and before.docstatus == 1:
			# Already signed: Frappe itself refuses changes to a submitted record's fields.
			return

		# Locking read: holds the reservation until this request ends, so two agreements cannot be
		# drawn up on it at once, and returns its latest state.
		reservation = frappe.db.get_value(
			"Reservation", self.reservation,
			["status", "property_unit", "customer", "quotation", "sales_agent"], as_dict=True, for_update=True,
		)
		if not reservation:
			frappe.throw(_("Reservation {0} does not exist.").format(self.reservation))
		# Unit, customer, agent and company always come from the reservation. They are fetched in
		# the form, but the API takes any value, and on submit Frappe does not re-fetch them: a
		# copy posted with another unit would otherwise mark that unit sold.
		self.property_unit = reservation.property_unit
		self.customer = reservation.customer
		self.sales_agent = reservation.sales_agent
		set_derived_company(self, "property_unit", "Property Unit")
		# The payment plan link is written by create_payment_plan only; a posted one could point
		# this agreement at another agreement's plan.
		self.sale_payment_plan = before.sale_payment_plan if before else None

		if reservation.status != "Active":
			frappe.throw(_("Reservation {0} is not Active (status: {1}) — cannot sign an agreement on it.").format(
				self.reservation, reservation.status
			))
		other = frappe.db.get_value("Sales Agreement", {
			"reservation": self.reservation, "docstatus": ["<", 2], "name": ["!=", self.name or ""],
		}, for_update=True)
		if other:
			frappe.throw(_("Agreement {0} is already drawn up on reservation {1}.").format(other, self.reservation))
		if flt(self.discount_amount) < 0:
			frappe.throw(_("Discount Amount cannot be negative."))
		if flt(self.sale_price) - flt(self.discount_amount) < 0:
			frappe.throw(_("Discount Amount cannot exceed Sale Price."))

		# Any reduction has to be recorded as Discount Amount so it meets the approval gate below;
		# a Sale Price entered under the list price would be an unapproved discount by another name.
		# The list price itself cannot be changed while the unit is reserved (see Property Unit).
		list_price, demo = frappe.db.get_value("Property Unit", self.property_unit, ["list_price", "price_is_demo"])
		list_price = flt(list_price)
		if list_price <= 0:
			frappe.throw(_("Unit {0} has no list price. Set one before drawing up an agreement.").format(
				self.property_unit
			))
		if demo:
			frappe.throw(_(
				"{0} still has a demo price. Enter its real list price before drawing up an agreement."
			).format(self.property_unit))
		if flt(self.sale_price) < list_price:
			frappe.throw(_(
				"Sale Price {0} is below the unit's list price {1}. Keep the list price and enter the "
				"reduction as Discount Amount so it goes through discount approval."
			).format(fmt_money(self.sale_price, precision=0), fmt_money(list_price, precision=0)))

		# A discount already approved on the reservation's quotation carries through to the
		# agreement; anything beyond it needs the authority of whoever is saving.
		if flt(self.discount_amount) > 0 and not self._within_approved_quotation(reservation.quotation) and not self._as_offered():
			check_discount_authority(frappe.session.user, self.sale_price, self.discount_amount)

		self._check_customisation()

	def _check_customisation(self):
		"""Interior customisation is offered only on a duplex or penthouse, and only to a buyer who
		is purchasing two or more homes in the same project (this one included). The other homes
		must already be bought: on a signed agreement of the same company. An open reservation is
		not a purchase, since it can be cancelled once this agreement is signed."""
		if not self.customisation_requested:
			self.customisation_notes = None
			return
		unit = frappe.db.get_value(
			"Property Unit", self.property_unit, ["project", "unit_type"], as_dict=True
		)
		# From the class itself, not the stored flag, which a direct database write could leave stale.
		residence_class = unit.unit_type and frappe.db.get_value("Unit Type", unit.unit_type, "residence_class")
		if residence_class not in CUSTOMISABLE_CLASSES:
			frappe.throw(_(
				"Interior customisation is only offered on duplexes and penthouses. Unit {0} is not one."
			).format(self.property_unit))
		held = len(_homes_bought(self.customer, self.company, unit.project, exclude=self.name) | {self.property_unit})
		if held < MIN_HOMES_FOR_CUSTOMISATION:
			frappe.throw(_(
				"Interior customisation is offered to buyers purchasing {0} or more homes in this "
				"project. {1} has bought {2} here, counting this one. Sign the agreement for the other "
				"home first."
			).format(MIN_HOMES_FOR_CUSTOMISATION, self.customer, held))

	def _check_customisation_still_earned(self):
		"""Cancelling a purchase must not leave a signed customisation without the second home it
		was granted for."""
		project = frappe.db.get_value("Property Unit", self.property_unit, "project")
		for other in frappe.get_all(
			"Sales Agreement",
			filters={
				"customer": self.customer, "company": self.company, "docstatus": 1,
				"customisation_requested": 1, "name": ["!=", self.name],
			},
			fields=["name", "property_unit"],
		):
			if frappe.db.get_value("Property Unit", other.property_unit, "project") != project:
				continue
			held = _homes_bought(self.customer, self.company, project, exclude=self.name)
			if len(held) < MIN_HOMES_FOR_CUSTOMISATION:
				frappe.throw(_(
					"Agreement {0} includes interior customisation, which needs {1} or more homes in "
					"this project. Cancel or amend that agreement before cancelling this one."
				).format(other.name, MIN_HOMES_FOR_CUSTOMISATION))

	def _within_approved_quotation(self, quotation):
		"""True when this agreement's net price is no lower than the net price approved on the
		reservation's quotation, for the same unit and customer. Compared on the net price rather
		than the discount figure, so the approval cannot be stretched by re-basing the price."""
		if not quotation:
			return False
		quote = frappe.db.get_value(
			"Property Quotation", quotation,
			["property_unit", "customer", "discount_amount", "discount_status", "final_price", "status", "price_is_demo"],
			as_dict=True,
		)
		if not quote or quote.price_is_demo or quote.discount_status != "Approved" or quote.status in ("Rejected", "Expired"):
			return False
		if quote.property_unit != self.property_unit or quote.customer != self.customer:
			return False
		return (
			flt(self.discount_amount) <= flt(quote.discount_amount)
			and flt(self.sale_price) - flt(self.discount_amount) >= flt(quote.final_price)
		)

	def _as_offered(self):
		"""True when the net price is no lower than the one the buyer was offered on their page and said yes to."""
		from primeos.property.offer import promised

		offered = promised(self.reservation)
		return offered > 0 and flt(self.sale_price) - flt(self.discount_amount) >= offered

	def on_submit(self):
		unit = frappe.get_doc("Property Unit", self.property_unit)
		unit.mark_sold(self.reservation)

		reservation = frappe.get_doc("Reservation", self.reservation)
		reservation.mark_converted()

		self._create_commission_entry()
		self._refresh_sales_targets()

	# What on_submit and on_cancel act on. A submit or cancel posted with different values from the
	# stored agreement is refused (see access.unchanged_since_stored).
	FIXED_AT_SIGNING = ["reservation", "property_unit", "customer", "company", "sales_agent", "sale_price", "discount_amount"]

	def before_cancel(self):
		unchanged_since_stored(self, self.FIXED_AT_SIGNING)
		self._check_customisation_still_earned()
		# A unit already delivered to the customer cannot be un-sold by cancelling the paperwork.
		handed_over = frappe.db.get_value(
			"Property Handover", {"sales_agreement": self.name, "status": "Handed Over"}, "name"
		)
		if handed_over:
			frappe.throw(_(
				"This agreement cannot be cancelled: the unit has been handed over ({0})."
			).format(handed_over))
		# Money already with the agent is settled first, by a person.
		paid = frappe.db.get_value("Commission Entry", {"sales_agreement": self.name, "docstatus": 1, "paid_status": "Paid"})
		if paid and not frappe.flags.removing_sample_data:
			frappe.throw(_(
				"This agreement cannot be cancelled: its commission ({0}) has been paid. Finance marks "
				"it as not paid first, once the money is back."
			).format(paid))

	def on_cancel(self):
		# Never-delete/reverse: put the unit and reservation back to their pre-agreement state
		# rather than leaving them stranded as Sold/Converted with no live agreement behind them.
		# Only this agreement's own unit and reservation, and only if they are still as it left them.
		unit = frappe.db.get_value(
			"Property Unit", self.property_unit, ["status", "active_reservation"], as_dict=True, for_update=True
		)
		# "Handed Over" with no handover record left behind it (checked in before_cancel) is reverted too.
		if unit and unit.status in ("Sold", "Handed Over") and unit.active_reservation == self.reservation:
			frappe.db.set_value("Property Unit", self.property_unit, "status", "Reserved")
		if frappe.db.get_value("Reservation", self.reservation, "status", for_update=True) == "Converted":
			frappe.db.set_value("Reservation", self.reservation, "status", "Active")

		commission = frappe.db.get_value("Commission Entry", {"sales_agreement": self.name})
		if commission:
			doc = frappe.get_doc("Commission Entry", commission)
			if doc.docstatus == 1:
				doc.cancel()
		self._refresh_sales_targets()

	def _refresh_sales_targets(self):
		"""What the agent has achieved against a target is their signed agreements in its period."""
		if not self.sales_agent:
			return
		for name in frappe.get_all(
			"Sales Target",
			filters={
				"sales_agent": self.sales_agent,
				"period_start": ["<=", self.agreement_date], "period_end": [">=", self.agreement_date],
			},
			pluck="name",
		):
			target = frappe.get_doc("Sales Target", name)
			target.refresh_achieved()
			target.db_set({"achieved_units": target.achieved_units, "achieved_value": target.achieved_value})

	def _create_commission_entry(self):
		if not self.sales_agent:
			return
		if frappe.db.exists("Commission Entry", {"sales_agreement": self.name}):
			return
		agent = frappe.get_doc("Sales Agent", self.sales_agent)
		tier, rate = agent.applicable_commission_rate()
		net_price = flt(self.sale_price) - flt(self.discount_amount)
		commission = frappe.get_doc({
			"doctype": "Commission Entry",
			"sales_agreement": self.name,
			"sales_agent": self.sales_agent,
			"company": self.company,
			"sale_price": net_price,
			"commission_tier": tier,
			"commission_rate_percent": rate,
			"commission_amount": net_price * rate / 100 if rate else 0,
		})
		commission.insert(ignore_permissions=True)
		commission.submit()

	@frappe.whitelist(methods=["POST"])
	def create_payment_plan(self, template=None):
		# Works from the stored agreement (access.stored), locked so that two requests cannot both
		# find it without a plan.
		doc = stored(self, lock=True)
		if doc.sale_payment_plan:
			frappe.throw(_("Payment Plan {0} already exists for this agreement.").format(doc.sale_payment_plan))
		if doc.docstatus != 1:
			frappe.throw(_("Sign (submit) this agreement before creating its payment plan."))
		if not template:
			# a payment plan cannot be saved without installments, so it always starts from a template
			frappe.throw(_("Choose a payment plan template. A plan cannot be created without installments."))

		net_price = flt(doc.sale_price) - flt(doc.discount_amount)
		plan = frappe.get_doc({
			"doctype": "Sale Payment Plan",
			"customer": doc.customer,
			"property_unit": doc.property_unit,
			"company": doc.company,
			"template": template,
			"total_price": net_price,
			"anchor_date": doc.agreement_date,
		})
		template_doc = frappe.get_doc("Payment Plan Template", template)
		template_doc.check_permission("read")
		for row in template_doc.installments:
			plan.append("installments", {
				"installment_no": row.installment_no,
				"period_label": row.period_label,
				"percent_of_price": row.percent_of_price,
				"due_date_basis": row.due_date_basis,
				"milestone": row.milestone,
			})
		plan.insert(ignore_permissions=False)
		plan.resolve_due_dates()
		doc.db_set("sale_payment_plan", plan.name)
		self.sale_payment_plan = plan.name
		return plan.name

	@frappe.whitelist(methods=["POST"])
	def discard_draft(self):
		"""Remove an agreement that was drawn up but never signed. Deleting is otherwise a System
		Manager right, which would leave sales staff unable to undo a draft (and, since a
		reservation cannot be cancelled under a draft, unable to release the unit). Anyone who may
		edit the draft may discard it; a signed agreement is cancelled, never deleted."""
		doc = stored(self, lock=True)
		if doc.docstatus != 0:
			frappe.throw(_("Only a draft agreement can be discarded. Cancel a signed agreement instead."))
		frappe.delete_doc("Sales Agreement", doc.name, ignore_permissions=True)
