"""Shared discount-approval gate (BRD.md item 4): 'default policy = zero discount authority
until thresholds are set.' Used by Property Quotation and Sales Agreement — both carry their own
discount_amount, and both gate it through the same Discount Approval Threshold table rather than
duplicating the rule.
"""

import frappe
from frappe import _
from frappe.utils import flt


def max_discount_percent_for_user(user):
	"""Highest Max Discount % across any Role the user holds with a Discount Approval Threshold
	row. No matching row for any of the user's roles => 0 (no authority), per BRD.md item 4."""
	roles = frappe.get_roles(user)
	if not roles:
		return 0
	rows = frappe.get_all(
		"Discount Approval Threshold",
		filters={"role": ["in", roles]},
		pluck="max_discount_percent",
	)
	return max(rows) if rows else 0


def check_discount_authority(user, base_price, discount_amount):
	"""Throws if `user` lacks authority to approve this discount. Returns the discount % for
	convenience (callers that already need it don't have to recompute)."""
	base_price = flt(base_price)
	discount_amount = flt(discount_amount)
	if discount_amount <= 0:
		return 0
	if base_price <= 0:
		frappe.throw(_("Cannot compute a discount percentage without a positive base price."))
	discount_percent = (discount_amount / base_price) * 100
	allowed = max_discount_percent_for_user(user)
	if discount_percent > allowed:
		frappe.throw(_(
			"This discount is {0:.2f}% of the price. {1} is authorized to approve up to {2:.2f}% "
			"(0% until a Discount Approval Threshold is configured for their role) — BRD.md item 4."
		).format(discount_percent, user, allowed))
	return discount_percent
