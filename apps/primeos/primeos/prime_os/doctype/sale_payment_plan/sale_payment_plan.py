# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from primeos.prime_os.access import stored
from primeos.prime_os.payment_plan_utils import (
	money, resolve_installment_due_date, split_total, validate_installments_sum_to_100,
)


# A row with money recorded against it is a financial record: these fields decide how much was due
# and when, so changing them after the fact would silently rewrite history.
PAID_ROW_LOCKED_FIELDS = ("installment_no", "percent_of_price", "due_date_basis", "milestone")


def _normalized(field, value):
	if field in ("installment_no", "percent_of_price"):
		return flt(value, 6)
	return value or None


class SalePaymentPlan(Document):
	def validate(self):
		validate_installments_sum_to_100(self)
		self.set_installment_amounts()
		self.protect_paid_rows()
		self.protect_recorded_payments()
		self.match_signed_agreement()

	def set_installment_amounts(self):
		"""Each installment is its percentage of the plan's total. The amount is read-only in the
		form, but the API takes any value, and it is what Collections adds up. Together they are
		the whole price, to the cent."""
		amounts = split_total(self.total_price, [row.percent_of_price for row in self.installments])
		for row, amount in zip(self.installments, amounts, strict=True):
			row.amount = amount

	def protect_recorded_payments(self):
		"""What has been paid changes only through record_payment, from a submitted Payment Entry."""
		if self.flags.recording_payment:
			return
		before = self.get_doc_before_save()
		old = {row.name: row for row in before.installments} if before else {}
		for row in self.installments:
			prev = old.get(row.name)
			was = (flt(prev.paid_amount), prev.linked_payment_entry or None) if prev else (0, None)
			if (flt(row.paid_amount), row.linked_payment_entry or None) != was:
				frappe.throw(_(
					"Row {0}: a payment is recorded with Record Payment against a submitted Payment Entry, "
					"not by editing the plan."
				).format(row.idx))

	def match_signed_agreement(self):
		"""A plan created from a signed agreement collects that agreement's net price, for its
		customer and unit. Without this the amount to collect could be edited after signing."""
		if self.is_new():
			return
		agreement = frappe.db.get_value(
			"Sales Agreement", {"sale_payment_plan": self.name, "docstatus": 1},
			["name", "sale_price", "discount_amount", "customer", "property_unit"], as_dict=True,
		)
		if not agreement:
			return
		net_price = flt(agreement.sale_price) - flt(agreement.discount_amount)
		if (
			flt(self.total_price) != net_price
			or self.customer != agreement.customer
			or self.property_unit != agreement.property_unit
		):
			frappe.throw(_(
				"This plan belongs to agreement {0}: its total, customer and unit are the agreement's and cannot be changed."
			).format(agreement.name))

	def protect_paid_rows(self):
		before = self.get_doc_before_save()
		if not before:
			return

		row_meta = frappe.get_meta("Payment Plan Installment Row")
		current = {row.name: row for row in self.installments}
		for old in before.installments:
			if not (flt(old.paid_amount) > 0 or old.linked_payment_entry):
				continue
			new = current.get(old.name)
			if not new:
				frappe.throw(
					_("Installment {0} ({1}) has a recorded payment and cannot be removed.").format(
						old.installment_no, old.period_label
					)
				)
			for field in PAID_ROW_LOCKED_FIELDS:
				if _normalized(field, new.get(field)) != _normalized(field, old.get(field)):
					frappe.throw(
						_("Installment {0} ({1}) has a recorded payment, so its {2} cannot be changed.").format(
							old.installment_no, old.period_label, row_meta.get_label(field)
						)
					)

	@frappe.whitelist()
	def resolve_due_dates(self):
		"""DATABASE_ARCHITECTURE.md §4: compute each row's amount from percent_of_price, and its
		due_date from anchor_date for calendar-month rows, or from the row's own milestone for
		Construction Milestone rows (see resolve_installment_due_date)."""
		if not self.anchor_date:
			frappe.throw(_("Set Anchor Date before resolving due dates."))

		self.set_installment_amounts()
		for row in self.installments:
			if row.due_date_basis == "Construction Milestone" and not row.milestone:
				frappe.throw(
					_("Row {0}: set Construction Milestone before resolving due dates.").format(row.idx)
				)
			row.due_date = resolve_installment_due_date(
				self.anchor_date, row.installment_no, row.due_date_basis, row.milestone
			)

		self.save()
		return self.installments

	@frappe.whitelist()
	def record_payment(self, installment_row_name, payment_entry):
		"""Tie a receipt the accounts team already posted to one instalment of this plan.

		For money that came in outside Collections (a receipt keyed on the desk). The receipt
		must be a submitted one from this plan's customer to this plan's company, not already
		recorded against an instalment, and the user must be allowed both to record receipts and
		to read that receipt."""
		from primeos.prime_os.collections import can_receive

		if not can_receive():
			frappe.throw(_("You are not allowed to record receipts."), frappe.PermissionError)
		if not isinstance(payment_entry, str) or not isinstance(installment_row_name, str):
			frappe.throw(_("Name the receipt and the instalment."))
		# The stored plan, not the caller's copy of it (see access.stored).
		doc = stored(self, ptype="read", lock=True)
		row = doc.installment(installment_row_name)
		pe = frappe.get_doc("Payment Entry", payment_entry)
		pe.check_permission("read")
		doc.check_receipt(pe)
		if pe.get("prime_installment_row") and pe.prime_installment_row != row.name:
			frappe.throw(_("{0} is already recorded against another instalment.").format(pe.name))
		if not pe.get("prime_installment_row"):
			frappe.db.set_value(
				"Payment Entry", pe.name,
				{"prime_sale_payment_plan": doc.name, "prime_installment_row": row.name},
				update_modified=False,
			)
		return doc.settle(row)

	def installment(self, row_name):
		row = next((r for r in self.installments if r.name == row_name), None)
		if not row:
			frappe.throw(_("Installment row {0} not found on this plan.").format(row_name))
		return row

	def check_receipt(self, pe):
		"""A receipt counts towards this plan only if it is this customer's money, received by
		this company, submitted, and in the company's own currency."""
		if pe.docstatus != 1:
			frappe.throw(_("{0} is not submitted.").format(pe.name))
		if pe.payment_type != "Receive" or pe.party_type != "Customer" or pe.party != self.customer:
			frappe.throw(_("{0} is not a receipt from this plan's customer.").format(pe.name))
		if pe.company != self.company:
			frappe.throw(_("{0} was received by another company.").format(pe.name))
		currency = frappe.get_cached_value("Company", self.company, "default_currency")
		if {pe.paid_from_account_currency, pe.paid_to_account_currency} - {currency, None, ""}:
			frappe.throw(_(
				"{0} is in another currency. Receipts in a foreign currency are matched to the plan by the accounts team."
			).format(pe.name))

	def settle(self, row, cap=True):
		"""Work out what an instalment has been paid from its receipts and save it. The caller
		holds this plan's lock. With `cap`, more than the instalment's amount is refused."""
		self.refresh_paid(row)
		if cap and flt(row.paid_amount) > flt(row.amount) + 0.005:
			frappe.throw(_(
				"That is more than this instalment is for ({0}). Record the rest against the next instalment."
			).format(money(row.amount, self.company)))
		self.flags.recording_payment = True
		self.flags.ignore_permissions = True
		self.save()
		return row

	def refresh_paid(self, row):
		"""What an instalment has been paid: this customer's submitted receipts recorded against
		it, added up. Read with a lock, so a receipt another request has just posted is seen
		(an ordinary read inside a transaction can show the table as it was when it began)."""
		pe = frappe.qb.DocType("Payment Entry")
		receipts = (
			frappe.qb.from_(pe)
			.select(pe.name, pe.base_paid_amount)
			.where(
				(pe.prime_installment_row == row.name)
				& (pe.prime_sale_payment_plan == self.name)
				& (pe.docstatus == 1)
				& (pe.payment_type == "Receive")
				& (pe.party_type == "Customer")
				& (pe.party == self.customer)
				& (pe.company == self.company)
			)
			.orderby(pe.posting_date, order=frappe.qb.desc)
			.orderby(pe.creation, order=frappe.qb.desc)
			.for_update()
			.run(as_dict=True)
		)
		row.paid_amount = sum(flt(r.base_paid_amount) for r in receipts)
		row.linked_payment_entry = receipts[0].name if receipts else None

	@frappe.whitelist()
	def copy_from_template(self):
		"""DATABASE_ARCHITECTURE.md §4: a Sale Payment Plan is created per sale by copying a
		template's rows onto the record, then freely edited for that one customer — the
		template itself is never changed by this."""
		if not self.template:
			frappe.throw(_("Select a template first."))

		template = frappe.get_doc("Payment Plan Template", self.template)
		self.installments = []
		for row in template.installments:
			self.append(
				"installments",
				{
					"installment_no": row.installment_no,
					"period_label": row.period_label,
					"percent_of_price": row.percent_of_price,
					"due_date_basis": row.due_date_basis,
					"milestone": row.milestone,
				},
			)
		return self.installments
