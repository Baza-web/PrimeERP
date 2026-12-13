# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Seeds the root Territory and Customer Group tree nodes ERPNext's own setup wizard
(install_fixtures.py) normally creates — missing on this site because it was set up by script
rather than through the wizard. Without "All Customer Groups" as a parent, ERPNext's own test
fixture generator (frappe.test_runner.make_test_records_for_doctype("Customer")) fails with
LinkValidationError before any app's test suite can run at all, same class of gap as
create_doctypes_phase3_collections.py's seed_party_type_fixture().

Run via `bench --site <site> execute primeos.seed_erpnext_tree_fixtures.run`.
"""

import frappe


def seed_territory_fixture():
	if not frappe.db.exists("Territory", "All Territories"):
		frappe.get_doc({
			"doctype": "Territory",
			"territory_name": "All Territories",
			"name": "All Territories",
			"is_group": 1,
			"parent_territory": "",
		}).insert(ignore_permissions=True)
		print("seeded Territory: All Territories")

	for territory_name in ["Sri Lanka", "Rest Of The World"]:
		if frappe.db.exists("Territory", territory_name):
			continue
		frappe.get_doc({
			"doctype": "Territory",
			"territory_name": territory_name,
			"is_group": 0,
			"parent_territory": "All Territories",
		}).insert(ignore_permissions=True)
		print("seeded Territory:", territory_name)

	frappe.db.commit()


def seed_customer_group_fixture():
	if not frappe.db.exists("Customer Group", "All Customer Groups"):
		frappe.get_doc({
			"doctype": "Customer Group",
			"customer_group_name": "All Customer Groups",
			"name": "All Customer Groups",
			"is_group": 1,
			"parent_customer_group": "",
		}).insert(ignore_permissions=True)
		print("seeded Customer Group: All Customer Groups")

	for customer_group_name in ["Individual", "Commercial", "Non Profit", "Government"]:
		if frappe.db.exists("Customer Group", customer_group_name):
			continue
		frappe.get_doc({
			"doctype": "Customer Group",
			"customer_group_name": customer_group_name,
			"is_group": 0,
			"parent_customer_group": "All Customer Groups",
		}).insert(ignore_permissions=True)
		print("seeded Customer Group:", customer_group_name)

	frappe.db.commit()


def fix_group_type_defaults():
	"""Frappe's NestedSet root-node insert left the global "customer_group"/"territory" defaults
	pointing at the group-type root ("All Customer Groups"/"All Territories") rather than a leaf —
	harmless until ERPNext's own Customer.validate_customer_group() rejects any new Customer that
	inherits that default, since a Customer may never be filed directly under a group node. A real
	setup wizard run always finishes with these pointed at a leaf instead.
	"""
	if frappe.db.get_default("customer_group") == "All Customer Groups":
		frappe.db.set_default("customer_group", "Individual")
		print("fixed default customer_group -> Individual")
	if frappe.db.get_default("territory") == "All Territories":
		frappe.db.set_default("territory", "Sri Lanka")
		print("fixed default territory -> Sri Lanka")
	frappe.db.commit()
	# set_default() only invalidates the Redis defaults cache when clearing a value outright
	# (frappe/defaults.py's `else: _clear_cache(parent)` branch, never hit on an overwrite), so a
	# stale cached read otherwise survives this fix across fresh `bench execute` processes too.
	from frappe.cache_manager import clear_defaults_cache
	clear_defaults_cache()


def run():
	seed_territory_fixture()
	seed_customer_group_fixture()
	fix_group_type_defaults()
