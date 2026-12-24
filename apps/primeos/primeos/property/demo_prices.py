"""Demo prices for a project whose real price list has not come yet.

They let the sales team see the Studio, the brochure and a payment plan working with figures of a
believable size. They are not the developer's prices, and every screen that shows one says "Demo
price". Where they come from is written in the project's book under "demo_prices": a starting rate a
square foot in US dollars, what a floor, a view and a class of home add, and the sources.

	bench --site <site> execute primeos.property.demo_prices.load --kwargs "{'folder': '/path'}"
	bench --site <site> execute primeos.property.demo_prices.remove --kwargs "{'project': 'PROJ-0002'}"

Only a home with no price, or with a demo price, is given one; a real price is never touched. The
real figures replace them on the Properties screen, one home at a time or with a whole price list
(property/price_list.py), and need no discount approval whatever they are. No sale agreement can be
drawn up on a demo price."""

import json
import os

import frappe
from frappe.utils import cint, flt

from primeos.property.sample_marina import _usd_rate
from primeos.property.studio import parse_floor

OPEN = ("Available", "Reserved")


def usd(plan, size, floor, view=None, residence_class=None):
	"""One home's demo price in US dollars, from the plan in the book."""
	rate = flt(plan["per_sqft"]) + flt(plan.get("floor_step")) * (cint(floor) - cint(plan.get("from_floor")))
	rate *= flt((plan.get("views") or {}).get(view or "", 1)) * flt((plan.get("classes") or {}).get(residence_class or "", 1))
	step = flt(plan.get("round_to")) or 1
	return round(flt(size) * rate / step) * step


def load(folder, commit=1):
	with open(os.path.join(folder, "project.json"), encoding="utf-8") as handle:
		book = json.load(handle)
	plan = book.get("demo_prices")
	if not plan:
		frappe.throw("The book has no demo prices.")
	project = frappe.db.get_value("Project", {"project_name": book["project"], "company": book["company"]})
	if not project:
		frappe.throw(f"There is no project {book['project']} of {book['company']} here.")
	rate = _usd_rate(frappe.db.get_value("Company", book["company"], "default_currency"))
	classes = dict(frappe.get_all("Unit Type", filters={"project": project}, fields=["name", "residence_class"], as_list=True))
	priced, left = 0, 0
	for row in frappe.get_all(
		"Property Unit", filters={"project": project}, fields=["name", "unit_type", "floor_no", "view", "size_sqft", "list_price", "peak_list_price", "price_is_demo", "status", "status_is_demo"],
	):
		# one whose real price was cleared had a real price all the same
		real = not row.price_is_demo and (flt(row.list_price) or flt(row.peak_list_price))
		if (row.status not in OPEN and not row.status_is_demo) or flt(row.size_sqft) <= 0 or real:
			left += 1
			continue
		dollars = usd(plan, row.size_sqft, parse_floor(row.floor_no) or 0, row.view, classes.get(row.unit_type))
		_set(row.name, round(dollars * rate, -3) if rate > 1 else dollars)
		priced += 1
	if cint(commit):
		frappe.db.commit()
	return {"project": project, "priced": priced, "left_alone": left, "rate": rate}


def remove(project, commit=1):
	"""Take every demo price of a project away again."""
	homes = frappe.get_all("Property Unit", filters={"project": project, "price_is_demo": 1}, fields=["name", "status", "status_is_demo"])
	names = [h.name for h in homes if h.status in OPEN or h.status_is_demo]
	for name in names:
		_set(name, 0)
	if cint(commit):
		frappe.db.commit()
	return {"removed": len(names)}


def _set(name, price):
	doc = frappe.get_doc("Property Unit", name)
	doc.list_price = price
	doc.flags.demo_price = True
	doc.flags.ignore_permissions = True
	doc.flags.ignore_version = True
	doc.save()
