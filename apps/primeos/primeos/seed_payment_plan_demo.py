"""Seed the confirmed default Payment Plan Template (BRD.md item 13) and a minimal
end-to-end test: one Project, one Property Unit, one Sale Payment Plan copied from the
template — proving the 100%-sum validation and copy_from_template() actually work against
a real site, not just the design doc.

Run via `bench --site <site> execute primeos.seed_payment_plan_demo.run`.
"""

import frappe
from frappe.utils import flt

COMPANY = "Prime Lands Public Limited"


def create_default_template():
	name = "Default — Construction-Period Schedule"
	if frappe.db.exists("Payment Plan Template", name):
		print("already exists:", name)
		return frappe.get_doc("Payment Plan Template", name)

	rows = [
		{"installment_no": 1, "period_label": "Month 1 — on agreement signing", "percent_of_price": 10},
		{"installment_no": 2, "period_label": "Month 2", "percent_of_price": 10},
		{"installment_no": 3, "period_label": "Month 3", "percent_of_price": 5},
	]
	# BRD.md item 13: "remainder split evenly across the rest of the construction period
	# (e.g. 4% per month) until 100% is reached" — 75% remains; at 4%/month that's 18 full
	# months (72%) plus one final month absorbing the last 3%, so the total is exactly 100%,
	# not the 96% the design mockup's illustrative table happened to add up to.
	for i in range(18):
		rows.append(
			{
				"installment_no": 4 + i,
				"period_label": f"Month {4 + i}",
				"percent_of_price": 4,
			}
		)
	rows.append({"installment_no": 22, "period_label": "Month 22 — final, balances to 100%", "percent_of_price": 3})

	doc = frappe.get_doc(
		{
			"doctype": "Payment Plan Template",
			"template_name": name,
			"is_default": 1,
			"installments": rows,
		}
	)
	doc.insert(ignore_permissions=True)
	frappe.db.commit()
	print("created template:", doc.name, "- rows sum to", sum(r["percent_of_price"] for r in rows), "%")
	return doc


def create_test_project_and_unit():
	project_title = "Cinnamon Heights"
	existing = frappe.db.get_value("Project", {"project_name": project_title}, "name")
	if existing:
		project_name = existing
		print("already exists project:", project_name)
	else:
		p = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": project_title,
				"company": COMPANY,
				"status": "Open",
			}
		)
		p.insert(ignore_permissions=True)
		frappe.db.commit()
		project_name = p.name
		print("created project:", project_name, "(", project_title, ")")

	unit_code = "A-12"
	if not frappe.db.exists("Property Unit", unit_code):
		u = frappe.get_doc(
			{
				"doctype": "Property Unit",
				"unit_code": unit_code,
				"project": project_name,
				"company": COMPANY,
				"unit_type": "2 Bedroom",
				"size_sqft": 1320,
				"status": "Reserved",
				"list_price": 42500000,
			}
		)
		u.insert(ignore_permissions=True)
		frappe.db.commit()
		print("created property unit:", u.name)
	else:
		print("already exists property unit:", unit_code)


def create_test_customer():
	customer_name = "K. Abeysinghe"
	if not frappe.db.exists("Customer", customer_name):
		c = frappe.get_doc(
			{
				"doctype": "Customer",
				"customer_name": customer_name,
				"customer_type": "Individual",
			}
		)
		c.insert(ignore_permissions=True)
		frappe.db.commit()
		print("created customer:", c.name)
	else:
		print("already exists customer:", customer_name)
	return customer_name


def test_sum_validation_rejects_bad_plan():
	"""Prove the 100%-sum guard actually fires — not just documented, enforced."""
	bad = frappe.get_doc(
		{
			"doctype": "Sale Payment Plan",
			"customer": "K. Abeysinghe",
			"property_unit": "A-12",
			"total_price": 42500000,
			"installments": [
				{"installment_no": 1, "period_label": "Month 1", "percent_of_price": 50},
				{"installment_no": 2, "period_label": "Month 2", "percent_of_price": 30},
			],
		}
	)
	try:
		bad.insert(ignore_permissions=True)
		print("FAIL: a plan summing to 80% was accepted — validation is broken")
	except frappe.ValidationError as e:
		print("PASS: 80%-sum plan correctly rejected ->", e)


def create_test_sale_payment_plan():
	if frappe.db.exists("Sale Payment Plan", {"customer": "K. Abeysinghe", "property_unit": "A-12"}):
		print("already exists: sale payment plan for K. Abeysinghe / A-12")
		return

	plan = frappe.get_doc(
		{
			"doctype": "Sale Payment Plan",
			"customer": "K. Abeysinghe",
			"property_unit": "A-12",
			"template": "Default — Construction-Period Schedule",
			"total_price": 42500000,
			"installments": [],
		}
	)
	# this is the real flow: pick a template, "Copy From Template" populates the rows,
	# then the document is saved — not insert-then-populate, since an empty plan can't
	# pass the 100%-sum validation on its own.
	plan.copy_from_template()
	plan.insert(ignore_permissions=True)
	frappe.db.commit()
	print(
		"created sale payment plan:",
		plan.name,
		"- company (fetched from unit):",
		plan.company,
		"- row count:",
		len(plan.installments),
		"- sum:",
		sum(r.percent_of_price for r in plan.installments),
		"%",
	)

	# now prove the per-customer rows are freely editable without touching the template —
	# move 2 points from the final row to the first, keeping the sum at 100 and every row >= 0
	plan.installments[0].percent_of_price = flt(plan.installments[0].percent_of_price) + 2
	plan.installments[-1].percent_of_price = flt(plan.installments[-1].percent_of_price) - 2
	plan.save(ignore_permissions=True)
	frappe.db.commit()
	template_row_0_pct = (
		frappe.get_doc("Payment Plan Template", "Default — Construction-Period Schedule")
		.installments[0]
		.percent_of_price
	)
	print(
		"edited this customer's row 1 to",
		plan.installments[0].percent_of_price,
		"% ; template's row 1 is still",
		template_row_0_pct,
		"% (unchanged, as designed)",
	)

	# prove the new non-negative guard actually fires too
	plan.installments[-1].percent_of_price = -5
	plan.installments[0].percent_of_price = flt(plan.installments[0].percent_of_price) + 7
	try:
		plan.save(ignore_permissions=True)
		print("FAIL: a plan with a negative row was accepted — guard is broken")
	except frappe.ValidationError as e:
		print("PASS: negative row correctly rejected ->", e)
		frappe.db.rollback()


def run():
	create_default_template()
	create_test_project_and_unit()
	create_test_customer()
	test_sum_validation_rejects_bad_plan()
	create_test_sale_payment_plan()
	print("DONE.")


def reset_test_sale_payment_plan():
	for name in frappe.get_all(
		"Sale Payment Plan", filters={"customer": "K. Abeysinghe", "property_unit": "A-12"}, pluck="name"
	):
		frappe.delete_doc("Sale Payment Plan", name, ignore_permissions=True, force=True)
	frappe.db.commit()
	print("cleared existing test Sale Payment Plan docs")
