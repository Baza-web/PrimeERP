# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Fixes real, pre-existing environment gaps discovered while building Phase 5 Finance
reporting: ERPNext's own setup normally creates a default Cost Center (a group root plus one
"Main" leaf) for every Company as soon as it's inserted, and sets Company.cost_center (plus
round_off_account, default_income_account, default_expense_account, etc) to match. Three of
this site's five companies (Bhoomi Private Limited, Muse, Prime Melwa (Pvt) Ltd) have all of
this; "Prime Lands Public Limited" and "Prime Lands Private Limited" do not, even though the
standard accounts those defaults would point to (Round Off - PLP, Sales - PLP, Cost of Goods
Sold - PLP, and the PLPV equivalents) already exist in their Chart of Accounts -- only the
Company doctype's own links to them were never set. Same root cause as the Party Type /
Customer Group gaps found and fixed in Phase 3/3.5: this site's companies were created by
script rather than through ERPNext's setup wizard.

Without a Cost Center, ERPNext's own `GL Entry.pl_must_have_cost_center()` rejects every
Profit & Loss posting; without round_off_account, submitting any Sales/Purchase Invoice fails
at `get_round_off_account_and_cost_center()`. Together these silently blocked all real
accounting for those two companies since Phase 1, confirmed by zero submitted Sales
Invoice/Purchase Invoice/Payment Entry/Journal Entry records existing anywhere on the site
before this fix.

Run via `bench --site <site> execute primeos.seed_cost_centers.run`.
"""

import frappe


def run():
	for company in frappe.get_all("Company", filters={"cost_center": ["is", "not set"]}, fields=["name", "abbr"]):
		_seed_for(company.name, company.abbr)
	for company in frappe.get_all("Company", filters={"round_off_account": ["is", "not set"]}, fields=["name"]):
		_seed_default_accounts(company.name)
	frappe.db.commit()


def _seed_default_accounts(company_name):
	# Mirrors erpnext.setup.doctype.company.company.Company.set_default_accounts() exactly:
	# same account_type lookups (is_group=0, company=company_name), same db_set-only writes.
	doc = frappe.get_doc("Company", company_name)
	doc.update_default_account = 1
	doc._set_default_account("round_off_account", "Round Off")
	doc._set_default_account("default_expense_account", "Cost of Goods Sold")

	if not doc.default_income_account:
		income_account = frappe.db.get_all(
			"Account",
			filters={"company": company_name, "is_group": 0},
			or_filters={"account_name": ("in", ["Sales", "Sales Account"]), "account_type": "Income Account"},
			pluck="name",
		)
		if income_account:
			doc.db_set("default_income_account", income_account[0])

	print(
		"set",
		company_name,
		"default accounts -> round_off_account:",
		frappe.db.get_value("Company", company_name, "round_off_account"),
		"default_income_account:",
		frappe.db.get_value("Company", company_name, "default_income_account"),
		"default_expense_account:",
		frappe.db.get_value("Company", company_name, "default_expense_account"),
	)


def _seed_for(company_name, abbr):
	# Mirrors erpnext.setup.doctype.company.company.Company.create_default_cost_center()
	# exactly (down to ignore_mandatory=True for the parentless root), rather than
	# re-deriving the structure, since that is ERPNext's own canonical way to do this.
	root_name = f"{company_name} - {abbr}"
	leaf_name = f"Main - {abbr}"

	if not frappe.db.exists("Cost Center", root_name):
		root = frappe.get_doc({
			"doctype": "Cost Center", "cost_center_name": company_name, "company": company_name,
			"is_group": 1, "parent_cost_center": None,
		})
		root.flags.ignore_permissions = True
		root.flags.ignore_mandatory = True
		root.insert()
		print("created Cost Center (group root):", root_name)
	else:
		print("already exists: Cost Center", root_name)

	if not frappe.db.exists("Cost Center", leaf_name):
		frappe.get_doc({
			"doctype": "Cost Center", "cost_center_name": "Main", "company": company_name,
			"is_group": 0, "parent_cost_center": root_name,
		}).insert(ignore_permissions=True)
		print("created Cost Center (leaf):", leaf_name)
	else:
		print("already exists: Cost Center", leaf_name)

	for fieldname in ("cost_center", "round_off_cost_center", "depreciation_cost_center"):
		frappe.db.set_value("Company", company_name, fieldname, leaf_name)
	print("set", company_name, "default cost centers ->", leaf_name)
