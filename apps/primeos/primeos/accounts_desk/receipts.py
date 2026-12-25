# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""The paper behind an entry: a photo of the receipt, the supplier's bill, the bank's slip.

They are ordinary private attachments, so whoever may open the entry may open them, and nobody else.
A photo is added through Frappe's own upload, which asks for write access to the entry."""

import frappe
from frappe import _
from frappe.utils import add_days, nowdate

from primeos.accounts_desk.access import guard, one_company

# an expense is asked for its receipt while somebody may still have it
RECENT = 90
KEPT = ("Journal Entry", "Payment Entry")


def files(voucher_type, voucher_no, docstatus):
	rows = frappe.get_all(
		"File", filters={"attached_to_doctype": voucher_type, "attached_to_name": voucher_no, "is_folder": 0},
		fields=["name", "file_name", "file_url", "file_size", "owner", "creation"], order_by="creation",
	)
	for r in rows:
		r.can_remove = may_remove(r.owner, docstatus)
		r.by = frappe.utils.get_fullname(r.pop("owner"))
	return rows


def may_remove(owner, docstatus, user=None):
	"""A draft's papers are the business of whoever added them. Once it is posted they are evidence:
	only someone with full access to Accounts takes one off, and the entry's history says who did."""
	if {"Accounts Manager", "System Manager"} & set(frappe.get_roles(user)):
		return True
	return docstatus == 0 and owner == (user or frappe.session.user)


def _evidence(file, user=None):
	"""Is this a paper of a posted entry, that this person may not take away?"""
	return (
		file.attached_to_doctype in KEPT and file.attached_to_name
		and frappe.db.get_value(file.attached_to_doctype, file.attached_to_name, "docstatus") == 1
		and not may_remove(file.owner, 1, user)
	)


def has_permission(doc, ptype=None, user=None):
	"""File: the same rule wherever one is deleted from, ERPNext's own screens included. It has to be
	asked here: by the time a File's on_trash is over, the picture is gone from the disk."""
	if ptype == "delete" and _evidence(doc, user):
		return False


def keep_with_entry(doc, method=None):
	"""File, validate: nor may it be moved to another record, or another picture put in its place."""
	was = doc.get_doc_before_save()
	if was and any(str(doc.get(k) or "") != str(was.get(k) or "") for k in ("attached_to_doctype", "attached_to_name", "file_url")) \
		and _evidence(was):
		_stays(was.attached_to_name)


def _stays(name):
	frappe.throw(_("{0} is posted, so its papers stay with it. Someone with full access to Accounts can remove one.").format(name),
		frappe.PermissionError)


@frappe.whitelist(methods=["POST"])
def remove_file(file: str):
	guard()
	row = frappe.db.get_value("File", file, ["attached_to_doctype", "attached_to_name", "owner"], as_dict=True)
	company = row and row.attached_to_doctype and row.attached_to_name and frappe.get_meta(row.attached_to_doctype).has_field("company") \
		and frappe.db.get_value(row.attached_to_doctype, row.attached_to_name, "company")
	if not company:
		frappe.throw(_("That file is not there any more."), frappe.PermissionError)
	one_company(company)
	doc = frappe.get_doc(row.attached_to_doctype, row.attached_to_name)
	doc.check_permission("write")
	if not may_remove(row.owner, doc.docstatus):
		_stays(doc.name)
	frappe.delete_doc("File", file, ignore_permissions=True)
	return {"removed": file}


def count(rows, type_key="voucher_type", name_key="voucher_no", voucher_type=None):
	"""Put on each row how many files its document has."""
	kinds = {voucher_type or r.get(type_key) for r in rows}
	names = list({r.get(name_key) for r in rows if r.get(name_key)})
	have = {}
	if names:
		# files are far fewer than entries: past a certain length it is quicker to read them all
		few = len(names) <= 1000
		for dt, name, n in frappe.db.sql(
			f"""select attached_to_doctype, attached_to_name, count(*) from `tabFile`
			where attached_to_doctype in %(kinds)s {"and attached_to_name in %(names)s" if few else ""} group by 1, 2""",
			{"names": names, "kinds": list(kinds)},
		):
			have[(dt, name)] = n
	for r in rows:
		r["files"] = have.get((voucher_type or r.get(type_key), r.get(name_key)), 0)
	return rows


def without(company):
	"""Expenses paid from cash or the bank lately that nobody has added a paper to."""
	return frappe.db.sql(
		"""select 'Journal Entry' voucher_type, j.name voucher_no, j.total_debit amount, j.user_remark text
		from `tabJournal Entry` j where j.docstatus = 1 and j.company = %s and j.voucher_type in ('Cash Entry', 'Bank Entry')
			and ifnull(j.user_remark, '') not like 'Cash counted:%%'
			and j.posting_date >= %s
			and exists (select 1 from `tabJournal Entry Account` l join `tabAccount` a on a.name = l.account
				where l.parent = j.name and a.root_type = 'Expense' and l.debit > 0)
			and not exists (select 1 from `tabFile` f where f.attached_to_doctype = 'Journal Entry' and f.attached_to_name = j.name)
		order by j.posting_date desc, j.creation desc""",
		(company, add_days(nowdate(), -RECENT)), as_dict=True,
	)
