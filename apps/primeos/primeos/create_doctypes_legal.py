"""Phase 6 continuation: Legal & Compliance.

Scoping note: of Phase 6's five original sub-domains (customer service, property
handover, facility management, legal & compliance, risk & internal audit),
customer service + handover were built first. The user was then asked how to
scope the next round and chose "Legal + Documents" — specifically because the
approved nav mockup already has real slots for both ("Legal" and "Documents",
both tagged Phase 6 in the router), unlike Facility/Risk which were never
given a nav slot at all and have no BRD item, schema or mockup either.

Legal reuses ERPNext's own `Contract` doctype (module CRM) rather than a new
`primeos` doctype — same "single master, no duplication" rule already applied
to Lead (Phase 3), Employee (Phase 5) and Issue (Phase 6). `Contract` already
ships a submittable document with party (Customer/Supplier/Employee),
status (Unsigned/Active/Inactive), fulfilment_status
(N/A/Unfulfilled/Partially Fulfilled/Fulfilled/Lapsed), start/end dates, a
fulfilment deadline, a fulfilment checklist child table, and an optional link
to a Project/Quotation/Sales Order/Purchase Order/Sales Invoice/Purchase
Invoice via document_type/document_name — a complete, tested contract tracker
out of the box, covering the "agreements" part of this phase's scope.

Litigation and a standalone "compliance calendar" have no BRD item, schema or
mockup of their own, and ERPNext ships no comparable doctype for either — so,
same discipline as every other "no spec yet" gap in this project, they are
not built here. Instead, Contract's own real `end_date`/`fulfilment_deadline`
fields are surfaced as-is on the Legal screen, giving a genuine (if partial)
compliance-deadline view without inventing a litigation data model or a
notice-period policy nobody has confirmed.

Contract ships with no `primeos`-specific Custom DocPerm — only ERPNext's own
Sales Manager/Purchase Manager/HR Manager/System Manager. This script grants
the provisional org chart's own `Legal Officer` role (`ORG_SETUP.md` line 39,
confirmed already seeded on this site) read/write/create access, via the
standard Frappe Custom DocPerm mechanism established in
`create_doctypes_phase6.py`.
"""

import frappe


def grant_contract_custom_permissions():
    from frappe.core.doctype.doctype.doctype import validate_permissions_for_doctype
    from frappe.permissions import setup_custom_perms

    setup_custom_perms("Contract")

    to_create = {
        "Legal Officer": {
            "read": 1, "write": 1, "create": 1, "delete": 0,
            "report": 1, "export": 1, "print": 1, "email": 1, "share": 1,
        },
    }
    created_any = False
    for role, flags in to_create.items():
        if frappe.db.exists("Custom DocPerm", {"parent": "Contract", "role": role, "permlevel": 0}):
            print("already exists: Custom DocPerm Contract", role)
            continue
        frappe.get_doc({
            "doctype": "Custom DocPerm", "parent": "Contract", "parenttype": "DocType",
            "parentfield": "permissions", "role": role, "permlevel": 0, **flags,
        }).insert(ignore_permissions=True)
        print("created Custom DocPerm: Contract", role)
        created_any = True

    if created_any:
        validate_permissions_for_doctype("Contract")
        frappe.db.commit()


def add_contract_company_field():
    """Contract is the one doctype PRIME OS lists that has no Company link at all, so Frappe's
    Company User Permissions (DATABASE_ARCHITECTURE.md §7) had nothing to restrict it by: every
    Legal user saw every company's contracts. A contract always has one of the group's companies
    as a party, so the field is mandatory -- a blank one would be visible to every company's users.
    (Mandatory is a conservative default, flagged for business confirmation.)"""
    if frappe.db.exists("Custom Field", {"dt": "Contract", "fieldname": "company"}):
        print("already exists: Custom Field Contract company")
        return
    frappe.get_doc({
        "doctype": "Custom Field", "dt": "Contract", "fieldname": "company", "label": "Company",
        "fieldtype": "Link", "options": "Company", "insert_after": "party_name", "reqd": 1,
        "in_list_view": 1, "in_standard_filter": 1,
        "description": "The Prime Group company that is party to this contract. It restricts the "
        "contract to users assigned to that company.",
    }).insert(ignore_permissions=True)
    frappe.db.commit()
    print("created Custom Field: Contract company")


def run():
    grant_contract_custom_permissions()
    add_contract_company_field()
