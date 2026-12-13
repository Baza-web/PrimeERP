# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from primeos.sales_pipeline.discount_approval import check_discount_authority


class SalesAgreement(Document):
	def validate(self):
		reservation_status = frappe.db.get_value("Reservation", self.reservation, "status")
		if reservation_status != "Active" and self.is_new():
			frappe.throw(_("Reservation {0} is not Active (status: {1}) — cannot sign an agreement on it.").format(
				self.reservation, reservation_status
			))
		if flt(self.sale_price) - flt(self.discount_amount) < 0:
			frappe.throw(_("Discount Amount cannot exceed Sale Price."))
		if flt(self.discount_amount) > 0:
			check_discount_authority(frappe.session.user, self.sale_price, self.discount_amount)

	def on_submit(self):
		unit = frappe.get_doc("Property Unit", self.property_unit)
		unit.mark_sold(self.reservation)

		reservation = frappe.get_doc("Reservation", self.reservation)
		reservation.mark_converted()

		self._create_commission_entry()

	def on_cancel(self):
		# Never-delete/reverse: put the unit and reservation back to their pre-agreement state
		# rather than leaving them stranded as Sold/Converted with no live agreement behind them.
		unit = frappe.get_doc("Property Unit", self.property_unit)
		unit.db_set("status", "Reserved")

		frappe.db.set_value("Reservation", self.reservation, "status", "Active")

		commission = frappe.db.get_value("Commission Entry", {"sales_agreement": self.name})
		if commission:
			doc = frappe.get_doc("Commission Entry", commission)
			if doc.docstatus == 1:
				doc.cancel()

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

	@frappe.whitelist()
	def create_payment_plan(self, template=None):
		if self.sale_payment_plan:
			frappe.throw(_("Payment Plan {0} already exists for this agreement.").format(self.sale_payment_plan))
		if self.docstatus != 1:
			frappe.throw(_("Sign (submit) this agreement before creating its payment plan."))

		net_price = flt(self.sale_price) - flt(self.discount_amount)
		plan = frappe.get_doc({
			"doctype": "Sale Payment Plan",
			"customer": self.customer,
			"property_unit": self.property_unit,
			"company": self.company,
			"total_price": net_price,
			"anchor_date": self.agreement_date,
		})
		if template:
			template_doc = frappe.get_doc("Payment Plan Template", template)
			for row in template_doc.installments:
				plan.append("installments", {
					"installment_no": row.installment_no,
					"period_label": row.period_label,
					"percent_of_price": row.percent_of_price,
					"due_date_basis": row.due_date_basis,
				})
		plan.insert(ignore_permissions=False)
		if template:
			# only a template-sourced plan already has rows to resolve; a blank plan is filled in
			# and resolved later, once its installments are entered
			plan.resolve_due_dates()
		self.db_set("sale_payment_plan", plan.name)
		return plan.name
