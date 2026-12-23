# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Payment Plans builder (docs/design/payment-plans-mockup.html): edit the installment rows of a
Payment Plan Template or of one sale's Sale Payment Plan, in one atomic save.

No new doctype. Templates and per-sale plans already share `Payment Plan Installment Row`, and the
rules that matter already live on the doctypes and run on every save: rows must sum to 100%, and
(on a sale plan) a row with a recorded payment cannot be removed or have its terms changed. This
module only applies the edit and re-derives amounts and due dates with the existing
`resolve_due_dates()`, so nothing here can bypass those rules.

Editing a sale plan never touches the template it was copied from (DATABASE_ARCHITECTURE.md §4);
`save_as_template()` is the explicit, separate step that creates a new template from a plan.
"""

import json

from math import floor

import frappe
from frappe import _
from frappe.utils import cint, flt

EDITABLE_DOCTYPES = ("Payment Plan Template", "Sale Payment Plan")
EDITABLE_ROW_FIELDS = ("period_label", "percent_of_price", "due_date_basis", "milestone")


@frappe.whitelist()
def list_plans():
	templates = frappe.get_list(
		"Payment Plan Template",
		fields=["name", "template_name", "project", "is_default"],
		order_by="is_default desc, template_name asc",
	)
	plans = frappe.get_list(
		"Sale Payment Plan",
		fields=["name", "customer", "property_unit", "company", "total_price", "template", "anchor_date"],
		order_by="modified desc",
	)
	unit_projects = dict(
		frappe.get_all(
			"Property Unit",
			filters={"name": ["in", [plan.property_unit for plan in plans] or [""]]},
			fields=["name", "project"],
			as_list=True,
		)
	)
	for plan in plans:
		plan["project"] = unit_projects.get(plan.property_unit)
	return {"templates": templates, "plans": plans}


@frappe.whitelist()
def save_rows(doctype, name, rows):
	if doctype not in EDITABLE_DOCTYPES:
		frappe.throw(_("Only payment plan templates and sale payment plans can be edited here."))
	if isinstance(rows, str):
		rows = json.loads(rows)

	doc = frappe.get_doc(doctype, name)
	doc.check_permission("write")

	existing = {row.name: row for row in doc.installments}
	kept = []
	for incoming in rows:
		values = {field: incoming.get(field) for field in EDITABLE_ROW_FIELDS}
		if values["due_date_basis"] != "Construction Milestone":
			values["milestone"] = None
		row = existing.get(incoming.get("name"))
		if row:
			row.update(values)
		else:
			row = doc.append("installments", values)
		kept.append(row)

	doc.set("installments", kept)
	for index, row in enumerate(doc.installments, start=1):
		row.idx = index
		row.installment_no = index

	if doctype == "Sale Payment Plan" and doc.anchor_date:
		doc.resolve_due_dates()  # computes amounts and due dates, then saves (validation included)
	else:
		if doctype == "Sale Payment Plan":
			for row in doc.installments:
				row.amount = flt(row.percent_of_price) / 100 * flt(doc.total_price)
		doc.save()

	return doc.as_dict()


MAX_MONTHS = 360


@frappe.whitelist(methods=["POST"])
def new_template(template_name, first_percent=20, months=12, project=None):
	"""A template from two numbers: what is paid when the sale is signed, and over how many months
	the rest is spread evenly. A new business has no sale to copy a template from, and a sale's
	plan cannot be made without one. Every row can be changed afterwards."""
	template_name = (template_name or "").strip()
	if not template_name:
		frappe.throw(_("Give the new template a name."))
	first, months = flt(first_percent, 2), cint(months)
	if not 0 <= first <= 100:
		frappe.throw(_("The first payment is a share of the price, from 0 to 100%."))
	if first == 100:
		months = 0
	elif not 1 <= months <= MAX_MONTHS:
		frappe.throw(_("The rest can be spread over 1 to {0} months.").format(MAX_MONTHS))

	shares = [("On signing", first)] if first else []
	if months:
		each = floor(flt((100 - first) / months * 100, 6)) / 100  # down, so that the last month is never below zero
		# the last month takes what rounding leaves, so the rows come to exactly 100
		shares += [(f"Month {m}", each) for m in range(1, months)]
		shares.append(("Final balance" if months > 1 else "Month 1", flt(100 - sum(s for _label, s in shares), 2)))
	template = frappe.get_doc({
		"doctype": "Payment Plan Template", "template_name": template_name, "project": project or None,
		"is_default": 0 if frappe.db.count("Payment Plan Template") else 1,
		"installments": [
			{
				"installment_no": number, "period_label": label, "percent_of_price": share,
				"due_date_basis": "Calendar Month from Agreement Date",
			}
			# number 1 falls due on the day of signing, 2 a month later
			for number, (label, share) in enumerate(shares, start=1 if first else 2)
		],
	})
	template.insert()
	return template.name


@frappe.whitelist()
def save_as_template(plan, template_name):
	template_name = (template_name or "").strip()
	if not template_name:
		frappe.throw(_("Give the new template a name."))

	source = frappe.get_doc("Sale Payment Plan", plan)
	source.check_permission("read")

	template = frappe.get_doc({
		"doctype": "Payment Plan Template",
		"template_name": template_name,
		"project": frappe.db.get_value("Property Unit", source.property_unit, "project"),
		"is_default": 0,
		"installments": [
			{
				"installment_no": row.installment_no,
				"period_label": row.period_label,
				"percent_of_price": row.percent_of_price,
				"due_date_basis": row.due_date_basis,
				"milestone": row.milestone,
			}
			for row in source.installments
		],
	})
	template.insert()
	return template.name
