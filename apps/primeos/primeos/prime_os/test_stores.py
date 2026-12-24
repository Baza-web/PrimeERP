# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""Deliveries against purchase orders, material used on site and what is in store (primeos.prime_os.stores)."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, flt, nowdate

from primeos.prime_os import stores

MARK = "Test Stores "
KEEPER = "test_stores_keeper@example.com"
BUYER = "test_stores_buyer@example.com"
SELLER = "test_stores_seller@example.com"


class TestStores(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.company, cls.other = frappe.get_all(
			"Company", filters={"name": ["not like", "_Test%"], "is_group": 0, "default_inventory_account": ["is", "set"]},
			pluck="name", order_by="creation", limit=2,
		)
		for email, role in ((KEEPER, "Inventory Controller"), (BUYER, "Procurement Officer"), (SELLER, "Sales Executive")):
			if not frappe.db.exists("User", email):
				frappe.get_doc({
					"doctype": "User", "email": email, "first_name": role, "send_welcome_email": 0, "roles": [{"role": role}],
				}).insert(ignore_permissions=True)
			if not frappe.db.exists("User Permission", {"user": email, "allow": "Company"}):
				frappe.get_doc({
					"doctype": "User Permission", "user": email, "allow": "Company", "for_value": cls.company,
				}).insert(ignore_permissions=True)
		group = frappe.db.get_value("Item Group", {"is_group": 0})
		cls.cement, cls.steel = (
			frappe.get_doc({
				"doctype": "Item", "item_code": MARK + name, "item_name": MARK + name, "item_group": group,
				"stock_uom": "Nos", "is_stock_item": 1,
			}).insert(ignore_permissions=True).name
			for name in ("Cement", "Steel")
		)
		cls.supplier = frappe.get_doc({
			"doctype": "Supplier", "supplier_name": MARK + "Supplier", "supplier_type": "Company",
		}).insert(ignore_permissions=True).name
		cls.store, cls.foreign = (
			frappe.get_doc({"doctype": "Warehouse", "warehouse_name": MARK + "Store", "company": c}).insert(ignore_permissions=True).name
			for c in (cls.company, cls.other)
		)

	def setUp(self):
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user("Administrator")

	def order(self, company=None, store=None, submit=True):
		company = company or self.company
		doc = frappe.get_doc({
			"doctype": "Purchase Order", "supplier": self.supplier, "company": company, "transaction_date": add_days(nowdate(), -5),
			"schedule_date": nowdate(), "currency": frappe.db.get_value("Company", company, "default_currency"), "conversion_rate": 1,
			"items": [
				{"item_code": item, "qty": qty, "rate": 100, "warehouse": store or self.store, "schedule_date": nowdate()}
				for item, qty in ((self.cement, 10), (self.steel, 4))
			],
		}).insert()
		if submit:
			doc.submit()
		return doc

	def held(self, item, store=None):
		return flt(frappe.db.get_value("Bin", {"item_code": item, "warehouse": store or self.store}, "actual_qty"))

	def refused(self, fn, *args, error=frappe.ValidationError, **kwargs):
		frappe.db.savepoint("refused")
		with self.assertRaises(error):
			fn(*args, **kwargs)
		frappe.db.rollback(save_point="refused")

	def test_the_storekeeper_receives_an_order_in_two_deliveries(self):
		order = self.order()
		cement, steel = (row.name for row in order.items)
		before = self.held(self.cement)
		frappe.set_user(KEEPER)
		self.assertEqual([line["left"] for line in stores.to_receive(order.name)["lines"]], [10, 4])
		first = stores.receive(order.name, [{"line": cement, "qty": 6}, {"line": steel, "qty": 0}], add_days(nowdate(), -1), " DN-7 ")
		self.assertEqual(first["status"], "To Receive and Bill")
		self.assertEqual(self.held(self.cement), before + 6)
		receipt = frappe.get_doc("Purchase Receipt", first["name"])
		self.assertEqual((receipt.docstatus, receipt.owner, receipt.supplier_delivery_note), (1, KEEPER, "DN-7"))
		self.assertEqual(str(receipt.posting_date), add_days(nowdate(), -1))
		self.assertEqual([(r.item_code, r.qty) for r in receipt.items], [(self.cement, 6)])
		self.assertEqual([line["left"] for line in stores.to_receive(order.name)["lines"]], [4, 4])
		last = stores.receive(order.name, frappe.as_json([{"line": cement, "qty": 4}, {"line": steel, "qty": 4}]))
		self.assertEqual(last["status"], "To Bill")
		self.refused(stores.to_receive, order.name)

	def test_a_delivery_that_cannot_be_right_is_refused(self):
		order = self.order()
		line = order.items[0].name
		frappe.set_user(BUYER)
		receive = lambda lines, **more: self.refused(stores.receive, order.name, lines, **more)  # noqa: E731
		receive([{"line": line, "qty": 11}])
		receive([{"line": line, "qty": 6}, {"line": line, "qty": 5}])
		receive([{"line": line, "qty": -1}])
		receive([{"line": line, "qty": 0}])
		receive([{"line": line, "qty": True}])
		receive([{"line": ["like", "%"], "qty": 1}])
		receive([{"line": "another-order", "qty": 1}])
		receive("cement")
		receive([{"line": line, "qty": 1}], received_on=add_days(nowdate(), 1))
		receive([{"line": line, "qty": 1}], received_on=add_days(nowdate(), -9))
		self.refused(stores.receive, ["like", "%"], [{"line": line, "qty": 1}])
		self.assertEqual(frappe.db.get_value("Purchase Order Item", line, "received_qty"), 0)

	def test_a_draft_order_has_nothing_to_receive(self):
		self.refused(stores.to_receive, self.order(submit=False).name)

	def test_who_may_and_for_which_company(self):
		order = self.order()
		line = [{"line": order.items[0].name, "qty": 1}]
		foreign = self.order(self.other, self.foreign)
		frappe.set_user(SELLER)
		self.refused(stores.to_receive, order.name, error=frappe.PermissionError)
		self.refused(stores.receive, order.name, line, error=frappe.PermissionError)
		self.refused(stores.issue, self.store, [{"item": self.cement, "qty": 1}], error=frappe.PermissionError)
		self.refused(stores.in_store, error=frappe.PermissionError)
		frappe.set_user(KEEPER)
		self.refused(stores.to_receive, foreign.name, error=frappe.PermissionError)
		self.refused(stores.receive, foreign.name, [{"line": foreign.items[0].name, "qty": 1}], error=frappe.PermissionError)
		self.refused(stores.issue, self.foreign, [{"item": self.cement, "qty": 1}], error=frappe.PermissionError)
		self.refused(stores.in_store, self.other, error=frappe.PermissionError)
		frappe.set_user(BUYER)
		self.refused(stores.issue, self.store, [{"item": self.cement, "qty": 1}], error=frappe.PermissionError)

	def test_material_is_used_and_never_more_than_there_is(self):
		order = self.order()
		foreign = self.order(self.other, self.foreign)
		stores.receive(foreign.name, [{"line": foreign.items[0].name, "qty": 3}])
		frappe.set_user(KEEPER)
		stores.receive(order.name, [{"line": row.name, "qty": row.qty} for row in order.items])
		cement, steel = self.held(self.cement), self.held(self.steel)
		made = stores.issue(self.store, [{"item": self.cement, "qty": 2}, {"item": self.steel, "qty": 1}], note="Level 3 slab")
		self.assertEqual((self.held(self.cement), self.held(self.steel)), (cement - 2, steel - 1))
		self.assertEqual(frappe.db.get_value("Stock Entry", made["name"], ["docstatus", "owner"]), (1, KEEPER))
		self.refused(stores.issue, self.store, [{"item": self.cement, "qty": cement}])
		self.refused(stores.issue, self.store, [{"item": self.cement, "qty": 1}], used_on=add_days(nowdate(), 1))
		self.refused(stores.issue, self.store, [])
		abroad = frappe.db.get_value("Project", {"company": self.other})
		if abroad:
			self.refused(stores.issue, self.store, [{"item": self.cement, "qty": 1}], project=abroad)
		rows = {row["item"]: row for row in stores.in_store() if row["store"] == self.store}
		self.assertEqual((rows[self.cement]["qty"], rows[self.cement]["unit"]), (cement - 2, "Nos"))
		self.assertEqual({row["company"] for row in stores.in_store()}, {self.company})
