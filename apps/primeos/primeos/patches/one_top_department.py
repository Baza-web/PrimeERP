# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""One top department for the whole site. ERPNext hangs a new company's departments under the first
department that has nothing above it, and refuses when that one belongs to another company. Where every
company had its own top, no further company could be added."""

import frappe
from frappe.utils.nestedset import rebuild_tree

TOP = "All Departments"


def execute():
	tops = frappe.get_all("Department", filters={"parent_department": ["in", ["", None]]}, fields=["name", "company"])
	if not tops or any(not t.company for t in tops):
		return
	if not frappe.db.exists("Department", TOP):
		top = frappe.new_doc("Department", department_name=TOP, is_group=1)
		top.name = TOP
		# its own rules would put it under a company's department, which is what this undoes
		top.db_insert()
	for t in tops:
		frappe.db.set_value("Department", t.name, "parent_department", TOP, update_modified=False)
	rebuild_tree("Department")
