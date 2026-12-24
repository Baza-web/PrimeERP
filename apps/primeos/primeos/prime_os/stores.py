# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Goods in and out of the stores: a delivery received against its purchase order, material used on
site, and what is in store now.

The records are ERPNext's own (Purchase Receipt, Stock Entry), so stock and its value in the books
follow by themselves. Every one is made as the signed-in user, under their own permissions."""

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from primeos.prime_os.access import company_scope, visible_companies

OPEN_ORDERS = ("To Receive and Bill", "To Receive")
MOST_LINES = 200


@frappe.whitelist()
def to_receive(order):
	"""What is still to come on a purchase order."""
	doc = _order(order)
	return {
		"name": doc.name, "supplier": doc.supplier_name or doc.supplier, "project": doc.project,
		"company": doc.company, "lines": [_line(row) for row in doc.items if _left(row) > 0],
	}


@frappe.whitelist(methods=["POST"])
def receive(order, lines, received_on=None, delivery_note=None):
	"""Record a delivery. `lines` = [{"line": <the order's line>, "qty": <what came>}]. Never more
	than is still to come: a second person recording the same delivery is refused."""
	from erpnext.buying.doctype.purchase_order.purchase_order import make_purchase_receipt

	frappe.has_permission("Purchase Receipt", "submit", throw=True)
	doc = _order(order, lock=True)
	day = _day(received_on)
	if day < getdate(doc.transaction_date):
		frappe.throw(_("The order was placed on {0}. A delivery cannot be before that.").format(frappe.format(doc.transaction_date)))
	came = _quantities(lines, "line")
	rows = {row.name: row for row in doc.items}
	for name, qty in came.items():
		row = rows.get(name)
		if not row:
			frappe.throw(_("A line of this delivery is not on the order. Reload and try again."))
		if qty > _left(row) + 1e-6:
			frappe.throw(
				_("{0}: {1} came, but only {2} {3} are still to come on this order.").format(
					row.item_name or row.item_code, flt(qty, 3), flt(_left(row), 3), row.uom or ""
				)
			)
	receipt = make_purchase_receipt(doc.name)
	receipt.items = [row for row in receipt.items if row.purchase_order_item in came]
	for idx, row in enumerate(receipt.items, 1):
		qty = came[row.purchase_order_item]
		row.update({"idx": idx, "qty": qty, "received_qty": qty, "rejected_qty": 0, "stock_qty": qty * flt(row.conversion_factor or 1)})
	if len(receipt.items) != len(came):
		frappe.throw(_("A line of this delivery has already been received. Reload and try again."))
	receipt.supplier_delivery_note = _text(delivery_note, 140)
	_dated(receipt, day)
	receipt.insert()
	receipt.submit()
	return {"name": receipt.name, "status": frappe.db.get_value("Purchase Order", doc.name, "status")}


@frappe.whitelist()
def in_store(company=None):
	"""What each store holds now, for the stores the user may see."""
	frappe.has_permission("Warehouse", "read", throw=True)
	stores = {
		row.name: row
		for row in frappe.get_list(
			"Warehouse", filters={"is_group": 0, "company": ["in", visible_companies(company_scope(company))]},
			fields=["name", "warehouse_name", "company", "project"], limit_page_length=0,
		)
	}
	if not stores:
		return []
	held = frappe.get_all(
		"Bin", filters={"warehouse": ["in", list(stores)], "actual_qty": ["!=", 0]},
		fields=["item_code", "warehouse", "actual_qty", "stock_uom", "stock_value"], order_by="item_code",
	)
	names = dict(frappe.get_all("Item", filters={"name": ["in", {b.item_code for b in held}]}, fields=["name", "item_name"], as_list=True)) if held else {}
	return [
		{
			"item": b.item_code, "item_name": names.get(b.item_code) or b.item_code, "qty": flt(b.actual_qty, 3),
			"unit": b.stock_uom, "value": flt(b.stock_value, 2), "store": b.warehouse,
			"store_name": stores[b.warehouse].warehouse_name, "company": stores[b.warehouse].company,
			"project": stores[b.warehouse].project,
		}
		for b in held
	]


@frappe.whitelist(methods=["POST"])
def issue(store, lines, used_on=None, project=None, note=None):
	"""Record material used from a store. `lines` = [{"item": <item code>, "qty": <how much>}].
	Never more than the store holds."""
	frappe.has_permission("Stock Entry", "submit", throw=True)
	if not isinstance(store, str):
		frappe.throw(_("Choose a store."))
	place = frappe.get_doc("Warehouse", store)
	place.check_permission("read")
	if place.is_group or place.disabled:
		frappe.throw(_("{0} is not a store in use.").format(place.warehouse_name))
	project = project or place.project
	if project:
		if not isinstance(project, str) or frappe.db.get_value("Project", project, "company") != place.company:
			frappe.throw(_("The project belongs to another company than the store."))
		frappe.has_permission("Project", "read", doc=project, throw=True)
	used = _quantities(lines, "item")
	for item, qty in used.items():
		# held until this is stored, so two people cannot use the same material
		have = flt(frappe.db.get_value("Bin", {"item_code": item, "warehouse": store}, "actual_qty", for_update=True))
		if qty > have + 1e-6:
			frappe.throw(_("{0}: only {1} in {2}.").format(frappe.db.get_value("Item", item, "item_name") or item, flt(have, 3), place.warehouse_name))
	doc = frappe.get_doc({
		"doctype": "Stock Entry", "stock_entry_type": "Material Issue", "company": place.company, "project": project or None,
		"from_warehouse": store, "remarks": _text(note, 500),
		"items": [{"item_code": item, "qty": qty, "s_warehouse": store, "project": project or None} for item, qty in used.items()],
	})
	_dated(doc, _day(used_on))
	doc.insert()
	doc.submit()
	return {"name": doc.name}


def _order(name, lock=False):
	if not isinstance(name, str):
		frappe.throw(_("Choose an order."))
	doc = frappe.get_doc("Purchase Order", name, for_update=lock)
	doc.check_permission("read")
	if doc.docstatus != 1 or doc.status not in OPEN_ORDERS:
		frappe.throw(_("Nothing is to come on order {0}: it is {1}.").format(doc.name, _(doc.status)))
	return doc


def _left(row):
	return 0 if row.delivered_by_supplier else flt(row.qty) - flt(row.received_qty)


def _line(row):
	return {
		"line": row.name, "item": row.item_code, "item_name": row.item_name or row.item_code, "unit": row.uom,
		"ordered": flt(row.qty, 3), "received": flt(row.received_qty, 3), "left": flt(_left(row), 3), "store": row.warehouse,
	}


def _quantities(lines, key):
	"""{line or item: quantity}, for the lines with a quantity."""
	try:
		lines = frappe.parse_json(lines)
	except ValueError:
		lines = None
	if not isinstance(lines, list) or len(lines) > MOST_LINES:
		frappe.throw(_("Enter what moved, line by line."))
	out = {}
	for line in lines:
		name = line.get(key) if isinstance(line, dict) else None
		if not isinstance(name, str) or not name:
			frappe.throw(_("Enter what moved, line by line."))
		qty = line.get("qty")
		if isinstance(qty, bool) or not isinstance(qty, (int, float, str, type(None))):
			frappe.throw(_("A quantity must be a number."))
		qty = flt(qty)
		if not 0 <= qty < 1e9:
			frappe.throw(_("A quantity cannot be below zero."))
		if qty:
			out[name] = out.get(name, 0) + qty
	if not out:
		frappe.throw(_("Enter at least one quantity."))
	return out


def _day(value):
	day = getdate(value or nowdate())
	if day > getdate(nowdate()):
		frappe.throw(_("The date has not come yet."))
	return day


def _dated(doc, day):
	if day != getdate(nowdate()):
		doc.update({"set_posting_time": 1, "posting_date": day, "posting_time": "12:00:00"})


def _text(value, most):
	return value.strip()[:most] or None if isinstance(value, str) else None
