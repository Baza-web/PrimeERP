# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Phase 6 continuation: Documents.

No new doctype is needed here -- Frappe's own `File` doctype already stores every
attachment uploaded anywhere in the system (`attached_to_doctype`/`attached_to_name`
point back to the record it belongs to), which is exactly the master spec's
`documents` schema (per DATABASE_ARCHITECTURE.md §2: "Frappe's `File` doctype +
attachments ... -- built-in"). This module is a real, permission-aware browse view
over that existing data, not a new document-management doctype.

Scope is deliberately limited to attachments on PRIME OS's own business doctypes
(Sales Agreement, Property Handover, Contract, Issue, Project, Customer, Lead,
Construction Milestone, BOQ) -- not every file in the system (which would include
unrelated System Settings/Print Format/etc. attachments no one asked to browse here).
Within that list, a file is only ever returned if the current user actually has read
permission on the specific record it is attached to, checked per row via
`frappe.has_permission(doctype, "read", doc=name)` -- doctype-level read access to,
say, `Issue` is not enough on its own to see every attached file; the per-record check
is the real permission boundary, the same discipline the project's other report APIs
apply (see e.g. `group_performance_report.py`'s own note on permission gating).
"""

import frappe

from primeos.property import hidden

ALLOWED_DOCTYPES = [
    "Sales Agreement",
    "Property Handover",
    "Contract",
    "Issue",
    "Project",
    "Customer",
    "Lead",
    "Construction Milestone",
    "BOQ",
    "Land Parcel",
]


def _readable_doctypes(doctype=None):
    candidates = [doctype] if doctype else ALLOWED_DOCTYPES
    return [dt for dt in candidates if dt in ALLOWED_DOCTYPES and frappe.has_permission(dt, "read")]


@frappe.whitelist()
def list_documents(doctype=None):
    readable = _readable_doctypes(doctype)
    if not readable:
        return []

    rows = frappe.get_all(
        "File",
        filters={
            "attached_to_doctype": ["in", readable],
            "attached_to_name": ["is", "set"],
        },
        fields=[
            "name", "file_name", "file_url", "file_size",
            "attached_to_doctype", "attached_to_name", "owner", "creation",
        ],
        order_by="creation desc",
        limit_page_length=0,
    )

    # files of a project that is out of sight, and of what stands in it
    gone = {"Project": set(hidden.names())}
    if gone["Project"]:
        for dt in ("Construction Milestone", "BOQ"):
            gone[dt] = set(frappe.get_all(dt, filters={"project": ["in", list(gone["Project"])]}, pluck="name"))

    return [
        row for row in rows
        if row.attached_to_name not in gone.get(row.attached_to_doctype, ())
        and frappe.has_permission(row.attached_to_doctype, "read", doc=row.attached_to_name)
    ]


@frappe.whitelist()
def summary():
    readable = _readable_doctypes()
    if not readable:
        return {"total": 0, "by_doctype": []}

    documents = list_documents()
    counts = {}
    for row in documents:
        counts[row.attached_to_doctype] = counts.get(row.attached_to_doctype, 0) + 1

    by_doctype = [{"doctype": dt, "count": counts.get(dt, 0)} for dt in readable if counts.get(dt)]
    return {"total": len(documents), "by_doctype": by_doctype}


# Records a file can be put with on the PRIME OS screens. "Land Parcel" holds deeds and surveys.
FILES_ON = [*ALLOWED_DOCTYPES, "Land Parcel", "Employee", "Supplier"]


@frappe.whitelist()
def files_of(doctype, name):
    """The files kept with one record, for someone who may open that record."""
    if doctype not in FILES_ON:
        frappe.throw("Files are not kept on this kind of record here.")
    frappe.has_permission(doctype, "read", doc=name, throw=True)
    rows = frappe.get_all(
        "File",
        filters={"attached_to_doctype": doctype, "attached_to_name": str(name), "is_folder": 0},
        fields=["name", "file_name", "file_url", "file_size", "owner", "creation"],
        order_by="creation desc", limit_page_length=0,
    )
    for row in rows:
        row["mine"] = _may_remove(row.owner)
    return rows


def _may_remove(owner):
    return owner == frappe.session.user or "System Manager" in frappe.get_roles()


@frappe.whitelist(methods=["POST"])
def remove_file(file):
    """Take a file off a record: whoever put it there may, or a System Manager. Anyone else who may
    edit the record may not, as a scanned agreement is evidence."""
    row = frappe.db.get_value("File", str(file), ["attached_to_doctype", "attached_to_name", "owner"], as_dict=True)
    if not row or row.attached_to_doctype not in FILES_ON:
        frappe.throw("That file is not there any more.")
    frappe.has_permission(row.attached_to_doctype, "read", doc=row.attached_to_name, throw=True)
    if not _may_remove(row.owner):
        frappe.throw("Only the person who added this file can remove it.", frappe.PermissionError)
    frappe.delete_doc("File", str(file), ignore_permissions=True)
