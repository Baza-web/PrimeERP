# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""The check of a business (primeos.system_check): it finds what is broken, and leaves nothing."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from primeos import demo, system_check
from primeos.demo.test_demo import series, table_counts
from primeos.system_check import flows, invariants


def failed():
	return {c["check"]: c["detail"] for c in invariants.run() if not c["ok"]}


class TestSystemCheck(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		if not demo.status()["loaded"]:
			demo.load(confirm=frappe.local.site)  # rolled back with the rest at the end

	def setUp(self):
		frappe.set_user("Administrator")

	def test_every_flow_works_and_nothing_of_it_is_left(self):
		rows, numbers = table_counts(), series()
		out = system_check.run()
		steps = [c for c in out["checks"] if (c["area"], c["check"]) in {s[:2] for s in flows.STEPS}]
		self.assertEqual(len(steps), len(flows.STEPS))
		self.assertEqual([(c["check"], c["detail"]) for c in steps if not c["ok"]], [])
		self.assertEqual(len(out["checks"]), len(flows.STEPS) + len(invariants.CHECKS))
		self.assertEqual(out["passed"] + out["failed"], len(out["checks"]))
		self.assertEqual(table_counts(), rows)
		self.assertEqual(series(), numbers)
		self.assertEqual(frappe.session.user, "Administrator")
		self.assertNotIn(system_check.run, frappe.whitelisted)

	def test_what_is_broken_is_found_and_named(self):
		"""Each: a record broken underneath, as a bug would leave it, and the check that names it."""
		def one(doctype, **filters):
			names = [n for n in frappe.get_all(doctype, filters=filters, pluck="name") if n in demo.names(doctype)]
			self.assertTrue(names, f"no sample {doctype} {filters}")
			return names[0]

		live = frappe.get_doc("Reservation", one("Reservation", status="Active"))
		signed = frappe.get_doc("Sales Agreement", one("Sales Agreement", docstatus=1, sale_payment_plan=["is", "set"]))
		row = frappe.get_all("Payment Plan Installment Row", filters={"parent": signed.sale_payment_plan}, pluck="name", order_by="idx")[0]
		commission = one("Commission Entry", docstatus=1)
		stage = one("Construction Milestone", status="Completed")
		receipt = one("Payment Entry", docstatus=1)
		waiting = frappe.db.sql("""
			select i.name, i.parent from `tabPayment Plan Installment Row` i join `tabSales Agreement` a
			on a.sale_payment_plan = i.parent and a.docstatus = 1
			where i.due_date_basis = 'Construction Milestone' and i.paid_amount = 0""")[0]

		def put(doctype, name, **values):
			return lambda: frappe.db.set_value(doctype, name, values, update_modified=False)

		def second_reservation():
			copy = frappe.copy_doc(live)
			copy.name = "RES-CHECK-2"
			copy.status = "Active"
			copy.db_insert()

		broken = (
			("A home has at most one live reservation", second_reservation, live.property_unit),
			("A reserved home is held by a live reservation", put("Reservation", live.name, status="Cancelled"), live.property_unit),
			("No reservation past its date still holds a home", put("Reservation", live.name, expiry_date=add_days(nowdate(), -5)), live.name),
			("A signed agreement's home is sold", put("Property Unit", signed.property_unit, status="Available"), signed.name),
			("A sold home has exactly one signed agreement", put("Sales Agreement", signed.name, docstatus=2), signed.property_unit),
			("No home was signed for below its list price", put("Property Unit", signed.property_unit, list_price=signed.sale_price + 1), signed.name),
			("Commission is the agreed rate on the signed value", put("Commission Entry", commission, commission_amount=1), commission),
			("Instalments add up to the price", put("Payment Plan Installment Row", row, amount=1), signed.sale_payment_plan),
			("What is marked paid is what was received", put("Payment Plan Installment Row", row, paid_amount=12), signed.sale_payment_plan),
			("Instalments due with a building stage follow the stage", put("Payment Plan Installment Row", waiting[0], due_date="2031-01-01"), waiting[1]),
			("A finished stage is at 100% and has the day it was finished", put("Construction Milestone", stage, percent_complete=40), stage),
			("Every posting balances", lambda: frappe.db.sql("delete from `tabGL Entry` where voucher_no = %s and debit > 0", receipt), receipt),
			("Records that belong together are in the same company", put("Sales Agreement", signed.name, company="Elsewhere"), signed.name),
			("No record points at one that is gone", put("Reservation", live.name, customer="Nobody at all"), live.name),
		)
		for check, break_it, named in broken:
			with self.subTest(check):
				frappe.db.savepoint("broken")
				self.assertNotIn(named, failed().get(check, ""))
				break_it()
				self.assertIn(named, failed().get(check, ""))
				frappe.db.rollback(save_point="broken")

	def test_a_flow_that_no_longer_refuses_is_a_failed_check(self):
		from unittest.mock import patch

		from primeos.sales_pipeline.doctype.sales_agreement.sales_agreement import SalesAgreement

		with patch.object(SalesAgreement, "validate", lambda self: None):
			wrong = {c["check"]: c["detail"] for c in flows.run() if not c["ok"]}
		self.assertIn("must not", wrong["Nothing is signed below the list price or beyond the approved discount"])

	def test_a_check_that_breaks_says_so_without_quoting_anything_and_time_runs_out(self):
		def bad():
			raise ValueError("Somebody Perera, somebody@example.test")

		with_bad = [*invariants.CHECKS[:1], ("Homes", "Bad", bad)]
		kept, invariants.CHECKS[:] = list(invariants.CHECKS), with_bad
		try:
			out = invariants.run()
			self.assertFalse(out[1]["ok"])
			self.assertNotIn("Perera", out[1]["detail"])
			self.assertTrue(all("time" in c["detail"] and not c["ok"] for c in invariants.run(deadline=1)))
		finally:
			invariants.CHECKS[:] = kept
		self.assertTrue(all(not c["ok"] for c in flows.run(deadline=1)))

	def test_people_are_never_named(self):
		"""What is broken about a person's record is said by its kind."""
		lead = sorted(demo.names("Lead"))[0]
		customer = frappe.db.get_value("Customer", {"name": ["in", list(demo.names("Customer"))]})
		frappe.db.savepoint("person")
		frappe.db.set_value("Lead", lead, "prime_project", "PROJ-GONE")
		frappe.db.set_value("Customer", customer, "customer_group", "Gone Group")
		said = " ".join(failed().values())
		frappe.db.rollback(save_point="person")
		self.assertNotIn(customer, said)
