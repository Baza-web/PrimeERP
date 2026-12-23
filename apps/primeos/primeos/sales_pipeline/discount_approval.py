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


# the roles a sales discount goes to; any other role that already has a limit is shown too
ROLES = ("Sales Executive", "Sales Manager", "Group Chief Financial Officer", "Group Chief Executive Officer")
LIMIT = "Discount Approval Threshold"


@frappe.whitelist()
def limits():
	"""The largest discount each role may approve. For those who may set them."""
	frappe.has_permission(LIMIT, "write", throw=True)
	held = {}
	for row in frappe.get_all(LIMIT, fields=["role", "max_discount_percent"]):
		held[row.role] = max(flt(row.max_discount_percent), held.get(row.role, 0))
	roles = [r for r in ROLES if frappe.db.exists("Role", r)] + sorted(set(held) - set(ROLES))
	return [{"role": role, "max_discount_percent": held.get(role, 0)} for role in roles]


@frappe.whitelist(methods=["POST"])
def save_limits(limits):
	frappe.has_permission(LIMIT, "write", throw=True)
	asked = frappe.parse_json(limits) or {}
	allowed = set(ROLES) | set(frappe.get_all(LIMIT, pluck="role"))
	for role, percent in asked.items():
		if role not in allowed or not frappe.db.exists("Role", role):
			frappe.throw(_("{0} is not a role discounts can be given to here.").format(role))
		if not 0 <= flt(percent) <= 100:
			frappe.throw(_("A discount limit is a share of the price, from 0 to 100%."))
	for role, percent in asked.items():
		names = frappe.get_all(LIMIT, filters={"role": role}, pluck="name", order_by="creation")
		if not names and not flt(percent):
			continue
		doc = frappe.get_doc(LIMIT, names[0]) if names else frappe.get_doc({"doctype": LIMIT, "role": role})
		if names and flt(doc.max_discount_percent) == flt(percent) and len(names) == 1:
			continue
		doc.max_discount_percent = flt(percent)
		doc.save()
		# one row a role: the highest one counts, so an older second row would keep its own limit
		for extra in names[1:]:
			frappe.db.set_value(LIMIT, extra, "max_discount_percent", flt(percent))
