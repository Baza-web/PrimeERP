"""Receipts recorded against an instalment before receipts carried the instalment's name.

What an instalment has been paid is now the sum of the submitted receipts that name it. A receipt
linked the old way (the row's `linked_payment_entry`) is given the plan and the row, so it keeps
counting."""

import frappe


def execute():
	if not frappe.db.has_column("Payment Entry", "prime_installment_row"):
		return
	rows = frappe.get_all(
		"Payment Plan Installment Row",
		filters={"parenttype": "Sale Payment Plan", "linked_payment_entry": ["is", "set"]},
		fields=["name", "parent", "linked_payment_entry"],
	)
	for row in rows:
		entry = frappe.db.get_value(
			"Payment Entry", row.linked_payment_entry, ["docstatus", "prime_installment_row"], as_dict=True
		)
		if entry and entry.docstatus == 1 and not entry.prime_installment_row:
			frappe.db.set_value(
				"Payment Entry", row.linked_payment_entry,
				{"prime_sale_payment_plan": row.parent, "prime_installment_row": row.name},
				update_modified=False,
			)
