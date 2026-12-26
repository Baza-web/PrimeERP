# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""What the books are set up with: accounts, tax rates and fixed assets. All ERPNext's own records;
a rate is a Sales or Purchase Taxes and Charges Template, and an asset is an Asset, whose
depreciation ERPNext posts by itself each month."""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate

from primeos.accounts_desk.access import currency_of, guard, one_account, one_company

TAX = {"Sales": "Sales Taxes and Charges Template", "Purchase": "Purchase Taxes and Charges Template"}
ACCOUNT_TYPES = ("", "Bank", "Cash", "Receivable", "Payable", "Tax", "Fixed Asset", "Accumulated Depreciation",
	"Depreciation", "Stock", "Cost of Goods Sold", "Equity", "Round Off", "Chargeable", "Income Account", "Expense Account")


def _account(name, ptype):
	guard()
	doc = frappe.get_doc("Account", name)
	one_company(doc.company)
	doc.check_permission(ptype)
	return doc


@frappe.whitelist(methods=["POST"])
def add_account(
	company: str, parent: str, account_name: str, account_number: str | None = None, account_type: str | None = None,
	is_group: int | str | bool = 0, currency: str | None = None,
):
	company = one_company(company)
	above = one_account(parent, company)
	if not above.is_group:
		frappe.throw(_("{0} is not a heading. Choose the heading the new account goes under.").format(above.name))
	if not (account_name or "").strip():
		frappe.throw(_("Give the account a name."))
	if (account_type or "") not in ACCOUNT_TYPES:
		frappe.throw(_("{0} is not a kind of account.").format(account_type))
	currency = currency or currency_of(company)
	if currency != currency_of(company):
		if account_type not in ("Bank", "Cash") or cint(is_group):
			frappe.throw(_("Only a bank or cash account can be kept in another currency."))
		if not frappe.db.get_value("Currency", currency, "enabled"):
			frappe.throw(_("{0} is not a currency in use here.").format(currency))
	doc = frappe.get_doc({
		"doctype": "Account", "company": company, "parent_account": above.name, "account_name": account_name.strip(),
		"account_number": (account_number or "").strip() or None, "account_type": account_type or None,
		"is_group": cint(is_group), "account_currency": currency,
	}).insert()
	return {"name": doc.name}


@frappe.whitelist(methods=["POST"])
def change_account(name: str, account_name: str, account_number: str | None = None, disabled: int | str | bool = 0):
	"""Rename an account, or put it out of use. An account with a history is never deleted."""
	doc = _account(name, "write")
	account_name, account_number = (account_name or "").strip(), (account_number or "").strip() or None
	if not account_name:
		frappe.throw(_("Give the account a name."))
	if cint(disabled) != cint(doc.disabled):
		doc.disabled = cint(disabled)
		doc.save()
	if (account_name, account_number) != (doc.account_name, doc.account_number or None):
		from erpnext.accounts.doctype.account.account import update_account_number

		name = update_account_number(doc.name, account_name, account_number) or doc.name
	return {"name": name}


# ---- tax rates ------------------------------------------------------------------------------


@frappe.whitelist()
def tax_rates(company: str):
	"""The taxes that can be put on a sale or a purchase, and the account each is kept in."""
	company = one_company(company)
	rows = []
	for side, doctype in TAX.items():
		if not (frappe.has_permission(doctype, "read") or frappe.has_permission(doctype, "select")):
			continue
		child = frappe.get_meta(doctype).get_field("taxes").options
		found = frappe.get_all(
			doctype, filters={"company": company}, fields=["name", "title", "disabled", "is_default"], order_by="title"
		)
		taxes = {}
		if found:
			for t in frappe.get_all(
				child, filters={"parent": ["in", [r.name for r in found]], "parenttype": doctype},
				fields=["parent", "account_head", "rate", "charge_type", "tax_amount", "description"], order_by="parent, idx",
			):
				taxes.setdefault(t.parent, []).append(t)
		for r in found:
			rows.append({
				"side": side, "name": r.name, "title": r.title, "disabled": bool(r.disabled), "default": bool(r.is_default),
				"taxes": [{"account": t.account_head, "rate": flt(t.rate), "amount": flt(t.tax_amount),
					"fixed": t.charge_type == "Actual"} for t in taxes.get(r.name, [])],
				"can_change": bool(frappe.has_permission(doctype, "write")),
			})
	return {"rows": rows, "company": company, "currency": currency_of(company)}


@frappe.whitelist(methods=["POST"])
def add_tax_rate(company: str, side: str, title: str, rate: float | str | int, account: str):
	company = one_company(company)
	if side not in TAX:
		frappe.throw(_("Say whether it is for sales or purchases."))
	head = one_account(account, company)
	if head.is_group:
		frappe.throw(_("{0} is a heading. Choose an account under it.").format(head.name))
	rate = flt(rate)
	if not (title or "").strip() or not 0 <= rate <= 100:
		frappe.throw(_("Give a name, and a rate from 0 to 100."))
	tax = {"charge_type": "On Net Total", "account_head": head.name, "rate": rate, "description": title.strip()}
	if side == "Purchase":
		tax.update({"category": "Total", "add_deduct_tax": "Add"})
	doc = frappe.get_doc({"doctype": TAX[side], "title": title.strip(), "company": company, "taxes": [tax]}).insert()
	return {"name": doc.name}


@frappe.whitelist(methods=["POST"])
def use_tax_rate(side: str, name: str, on: int | str | bool):
	"""Offer a rate on new documents, or stop offering it. Those already made keep it."""
	guard()
	if side not in TAX:
		frappe.throw(_("Say whether it is for sales or purchases."))
	doc = frappe.get_doc(TAX[side], name)
	one_company(doc.company)
	doc.check_permission("write")
	doc.disabled = 0 if cint(on) else 1
	doc.save()
	return {"name": doc.name, "disabled": bool(doc.disabled)}


# ---- fixed assets ---------------------------------------------------------------------------


@frappe.whitelist()
def assets(company: str):
	"""ERPNext's fixed asset register: what each cost, what has been written off, what it is worth."""
	from erpnext.assets.report.fixed_asset_register.fixed_asset_register import execute

	company = one_company(company)
	frappe.has_permission("Asset", "read", throw=True)
	rows = []
	for r in execute({"company": company, "include_default_book_assets": 1})[1]:
		rows.append({
			"name": r["asset_id"], "label": r["asset_name"], "status": r["status"], "category": r["asset_category"],
			"location": r["location"], "bought": r["purchase_date"], "cost": flt(r["gross_purchase_amount"], 2),
			"written_off": flt(flt(r["opening_accumulated_depreciation"]) + flt(r["depreciated_amount"]), 2),
			"value": flt(r["asset_value"], 2), "gone": r["status"] in ("Sold", "Scrapped", "Capitalized"),
		})
	drafts = frappe.get_list("Asset", filters={"company": company, "docstatus": 0}, limit=100, fields=[
		"name", "asset_name as label", "asset_category as category", "location", "purchase_date as bought",
		"gross_purchase_amount as cost"])
	kept = [r for r in rows if not r["gone"]]
	return {
		"rows": rows, "drafts": drafts, "company": company, "currency": currency_of(company),
		"total": {k: flt(sum(r[k] for r in kept), 2) for k in ("cost", "written_off", "value")},
		"items": frappe.db.count("Item", {"is_fixed_asset": 1, "disabled": 0}),
	}


@frappe.whitelist()
def asset(name: str):
	"""One asset: its depreciation, month by month, and the entry each posted month made."""
	guard()
	doc = frappe.get_doc("Asset", name)
	one_company(doc.company)
	doc.check_permission("read")
	schedule = []
	for s in frappe.get_all("Asset Depreciation Schedule", filters={"asset": name, "docstatus": ["<", 2]}, pluck="name"):
		schedule += frappe.get_all(
			"Depreciation Schedule", filters={"parent": s}, order_by="idx",
			fields=["schedule_date as date", "depreciation_amount as amount", "accumulated_depreciation_amount as total",
				"journal_entry"],
		)
	return {
		"name": doc.name, "label": doc.asset_name, "status": doc.status, "item": doc.item_code, "location": doc.location,
		"category": doc.asset_category, "bought": doc.purchase_date, "cost": flt(doc.gross_purchase_amount, 2),
		"in_use": doc.available_for_use_date, "schedule": schedule, "currency": currency_of(doc.company),
		"depreciates": bool(doc.calculate_depreciation), "draft": doc.docstatus == 0,
		"purchase": {"voucher_type": "Purchase Invoice", "voucher_no": doc.purchase_invoice} if doc.purchase_invoice else None,
		"scrapped_by": doc.journal_entry_for_scrap,
		"can": {
			# posting one also writes where it is (an Asset Movement), which ERPNext leaves to a manager
			"submit": doc.docstatus == 0 and bool(frappe.has_permission("Asset", "submit", doc))
				and bool(frappe.has_permission("Asset Movement", "submit")),
			"scrap": doc.docstatus == 1 and doc.status not in ("Sold", "Scrapped", "Capitalized", "Cancelled")
				and bool(frappe.has_permission("Asset", "write", doc)),
		},
	}


@frappe.whitelist(methods=["POST"])
def add_asset(
	company: str, item_code: str, asset_name: str, location: str, purchase_date: str, amount: float | str | int,
	written_off: float | str | int = 0, months_written_off: int | str = 0, in_use_from: str | None = None,
):
	"""Put something the business already owns on the register, as a draft. Its category, and how it
	depreciates, come from the item. What it cost is not posted again: it is in the books already,
	from its bill or the opening balances."""
	company = one_company(company)
	item = frappe.db.get_value("Item", item_code, ["is_fixed_asset", "asset_category"], as_dict=True)
	if not item or not item.is_fixed_asset:
		frappe.throw(_("Choose an item that is a fixed asset."))
	bought = getdate(purchase_date)
	if bought > getdate(nowdate()):
		frappe.throw(_("The date cannot be in the future."))
	depreciates = bool(frappe.get_all("Asset Finance Book", filters={"parent": item.asset_category}, limit=1))
	doc = frappe.get_doc({
		"doctype": "Asset", "company": company, "item_code": item_code, "asset_name": (asset_name or "").strip(),
		"asset_category": item.asset_category, "location": location, "purchase_date": bought, "is_existing_asset": 1,
		"available_for_use_date": getdate(in_use_from or bought), "gross_purchase_amount": flt(amount, 2),
		"asset_owner": "Company", "asset_owner_company": company, "calculate_depreciation": 1 if depreciates else 0,
		"opening_accumulated_depreciation": flt(written_off, 2),
		"opening_number_of_booked_depreciations": cint(months_written_off),
	}).insert()
	return {"name": doc.name}


@frappe.whitelist(methods=["POST"])
def post_asset(name: str):
	guard()
	doc = frappe.get_doc("Asset", name, for_update=True)
	one_company(doc.company)
	doc.check_permission("submit")
	doc.submit()
	return {"name": doc.name}


@frappe.whitelist(methods=["POST"])
def scrap(name: str, on: str | None = None):
	"""Write an asset off: ERPNext posts what is left of its value as a loss."""
	from erpnext.assets.doctype.asset.depreciation import scrap_asset

	guard()
	doc = frappe.get_doc("Asset", name, for_update=True)
	one_company(doc.company)
	doc.check_permission("write")
	scrap_asset(doc.name, str(getdate(on or nowdate())))
	return {"name": doc.name, "voucher_no": frappe.db.get_value("Asset", doc.name, "journal_entry_for_scrap")}
