"""Phase 3's remaining scope: Customer Collections reporting (DATABASE_ARCHITECTURE.md §4) and
installment due-date anchoring (BRD.md item 13) — flagged as "not yet built" when the rest of
Phase 3 shipped, and completed here before Phase 4 starts.

Run via `bench --site <site> execute primeos.create_doctypes_phase3_collections.run`.

No new DocType or module — the two fields this needs attach to existing Phase 1 doctypes
(`Sale Payment Plan`, `Payment Plan Installment Row`, both in the `Prime OS` module), via direct
field additions (same pattern already used in create_doctypes_phase3.py's
`add_property_unit_fields()`), not Custom Fields, since these are primeos's own doctypes.

Also seeds the `Party Type` fixture (Customer/Supplier/Employee/Shareholder) ERPNext normally
creates via its setup wizard (`install_fixtures.py`) — missing on this site because it was set up
by script rather than through the wizard, which otherwise silently blocks every Payment Entry
against a Customer or Supplier system-wide, not just record_payment() below.
"""

import frappe


def add_sale_payment_plan_fields():
	doc = frappe.get_doc("DocType", "Sale Payment Plan")
	existing = {f.fieldname for f in doc.fields}
	if "anchor_date" in existing:
		print("Sale Payment Plan already has anchor_date")
		return
	doc.append("fields", {
		"fieldname": "anchor_date",
		"label": "Anchor Date",
		"fieldtype": "Date",
		"description": (
			"The booking/agreement date calendar-month installments are counted from "
			"(Month 1 = this date). Set automatically by Sales Agreement's "
			"create_payment_plan(); required before due dates can be resolved."
		),
	})
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	print("added Sale Payment Plan.anchor_date")


def add_installment_row_fields():
	doc = frappe.get_doc("DocType", "Payment Plan Installment Row")
	existing = {f.fieldname for f in doc.fields}
	new_fields = []
	if "amount" not in existing:
		new_fields.append({
			"fieldname": "amount",
			"label": "Amount",
			"fieldtype": "Currency",
			"read_only": 1,
			"in_list_view": 1,
			"description": "percent_of_price % of the plan's total_price — computed, not entered.",
		})
	if "due_date" not in existing:
		new_fields.append({
			"fieldname": "due_date",
			"label": "Due Date",
			"fieldtype": "Date",
			"read_only": 1,
			"in_list_view": 1,
			"description": (
				"Set by Sale Payment Plan.resolve_due_dates(). Left blank for a "
				"Construction Milestone row until a milestone data model exists (Phase 4) — "
				"never guessed."
			),
		})
	if "paid_amount" not in existing:
		new_fields.append({
			"fieldname": "paid_amount",
			"label": "Paid Amount",
			"fieldtype": "Currency",
			"default": "0",
			"in_list_view": 1,
		})
	if "linked_payment_entry" not in existing:
		new_fields.append({
			"fieldname": "linked_payment_entry",
			"label": "Reconciled Payment Entry",
			"fieldtype": "Link",
			"options": "Payment Entry",
			"description": "Set by record_payment() when a receipt is reconciled against this installment.",
		})
	if not new_fields:
		print("Payment Plan Installment Row already has collections fields")
		return
	for f in new_fields:
		doc.append("fields", f)
	doc.save(ignore_permissions=True)
	frappe.db.commit()
	print("added collections fields to Payment Plan Installment Row:", [f["fieldname"] for f in new_fields])


def seed_party_type_fixture():
	# Exact values ERPNext's own setup_wizard/operations/install_fixtures.py would have inserted.
	for party_type, account_type in [
		("Customer", "Receivable"),
		("Supplier", "Payable"),
		("Employee", "Payable"),
		("Shareholder", "Payable"),
	]:
		if frappe.db.exists("Party Type", party_type):
			continue
		frappe.get_doc({
			"doctype": "Party Type",
			"party_type": party_type,
			"account_type": account_type,
		}).insert(ignore_permissions=True)
		print("seeded Party Type:", party_type)
	frappe.db.commit()


def run():
	add_sale_payment_plan_fields()
	add_installment_row_fields()
	seed_party_type_fixture()
	print("DONE.")
