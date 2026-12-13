# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Fixes further instances of the same environment gap already documented in
seed_cost_centers.py: ERPNext's own setup wizard normally seeds UOM, Item Group and Price List
records for every fresh site via erpnext.setup.setup_wizard.operations.install_fixtures
(install() / add_uom_data() / install_defaults()). Because this site's companies and master
data were created by script rather than through that wizard, `tabUOM`, `tabItem Group` and
`tabPrice List` were all completely empty (0 rows) -- confirmed by direct count -- which
blocked creating any real Item or Sales/Purchase Invoice, needed for Finance reporting (and
for real production use).

This replicates ERPNext's own canonical fixture data/logic exactly (same source files, same
"Products"/"Raw Material"/"Services"/"Sub Assemblies"/"Consumable" standard Item Groups under
the root "All Item Groups", and the same "Standard Buying"/"Standard Selling" Price Lists --
Price List carries no company field, so this one site-wide pair is correct for every company),
rather than inventing a different structure, so the result is indistinguishable from what
install_fixtures.py itself would have created on a fresh site.

NOTE: per-company defaults that install_defaults() also sets (Company.default_income_account /
default_expense_account / default_bank_account, Global Defaults.default_company) are NOT
seeded here -- those require a judgment call per company (which account, which bank) that
isn't this script's to make; see docs/IMPLEMENTATION_ROADMAP.md for this known, separately
tracked gap.

Also calls frappe core's OWN setup-wizard fixture installer (frappe.desk.page.setup_wizard.
install_fixtures.install()) directly: the same root cause goes one level deeper than ERPNext --
this site never had even Gender/Salutation records (0 rows), which blocks creating any real
Employee for HR. That installer is idempotent (ignore_if_duplicate=True throughout), so calling
it directly is safe to repeat.

Run via `bench --site <site> execute primeos.seed_item_fixtures.run`.
"""

import json

import frappe
from frappe import _
from frappe.utils.nestedset import get_root_of


def run():
    _add_uom_data()
    _add_item_groups()
    _add_price_lists()
    _add_core_fixtures()
    frappe.db.commit()


def _add_core_fixtures():
    from frappe.desk.page.setup_wizard.install_fixtures import install as install_core_fixtures

    install_core_fixtures()
    print("Gender rows:", frappe.db.count("Gender"))
    print("Salutation rows:", frappe.db.count("Salutation"))


def _add_price_lists():
    for name, buying, selling in (
        (_("Standard Buying"), 1, 0),
        (_("Standard Selling"), 0, 1),
    ):
        if not frappe.db.exists("Price List", name):
            frappe.get_doc(
                {
                    "doctype": "Price List",
                    "price_list_name": name,
                    "enabled": 1,
                    "buying": buying,
                    "selling": selling,
                    "currency": "LKR",
                }
            ).insert(ignore_permissions=True)
            print("created Price List:", name)
        else:
            print("already exists: Price List", name)


def _add_uom_data():
    uoms = json.loads(
        open(frappe.get_app_path("erpnext", "setup", "setup_wizard", "data", "uom_data.json")).read()
    )
    for d in uoms:
        uom_name = _(d.get("uom_name"))
        if not frappe.db.exists("UOM", uom_name):
            frappe.get_doc(
                {
                    "doctype": "UOM",
                    "uom_name": uom_name,
                    "name": uom_name,
                    "must_be_whole_number": d.get("must_be_whole_number"),
                    "enabled": 1,
                }
            ).db_insert()
    print("UOM rows:", frappe.db.count("UOM"))

    uom_conversions = json.loads(
        open(
            frappe.get_app_path("erpnext", "setup", "setup_wizard", "data", "uom_conversion_data.json")
        ).read()
    )
    for d in uom_conversions:
        category = _(d.get("category"))
        if not frappe.db.exists("UOM Category", category):
            frappe.get_doc({"doctype": "UOM Category", "category_name": category}).db_insert()

        if not frappe.db.exists(
            "UOM Conversion Factor", {"from_uom": _(d.get("from_uom")), "to_uom": _(d.get("to_uom"))}
        ):
            # db_insert (not insert), matching install_fixtures.py exactly: this skips the
            # "From UOM and To UOM must be different" validation, which the upstream seed data
            # itself trips for a couple of same-unit identity rows -- ERPNext ships that data
            # knowing db_insert bypasses it, so this replicates that rather than filtering rows
            # ERPNext's own installer does not filter.
            frappe.get_doc(
                {
                    "doctype": "UOM Conversion Factor",
                    "category": category,
                    "from_uom": _(d.get("from_uom")),
                    "to_uom": _(d.get("to_uom")),
                    "value": d.get("value"),
                }
            ).db_insert()
    print("UOM Category rows:", frappe.db.count("UOM Category"))
    print("UOM Conversion Factor rows:", frappe.db.count("UOM Conversion Factor"))


def _add_item_groups():
    root_item_group = get_root_of("Item Group") or _("All Item Groups")

    if not frappe.db.exists("Item Group", root_item_group):
        frappe.get_doc(
            {
                "doctype": "Item Group",
                "item_group_name": root_item_group,
                "is_group": 1,
                "parent_item_group": "",
            }
        ).insert(ignore_permissions=True, ignore_mandatory=True)
        print("created Item Group (root):", root_item_group)
    else:
        print("already exists: Item Group", root_item_group)

    for name, show_in_website in (
        (_("Products"), 1),
        (_("Raw Material"), 0),
        (_("Services"), 0),
        (_("Sub Assemblies"), 0),
        (_("Consumable"), 0),
    ):
        if not frappe.db.exists("Item Group", name):
            frappe.get_doc(
                {
                    "doctype": "Item Group",
                    "item_group_name": name,
                    "is_group": 0,
                    "parent_item_group": root_item_group,
                    "show_in_website": show_in_website,
                }
            ).insert(ignore_permissions=True)
            print("created Item Group (leaf):", name)
        else:
            print("already exists: Item Group", name)
