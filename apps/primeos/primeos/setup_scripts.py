"""One-off setup scripts, run via `bench --site <site> execute primeos.setup_scripts.<fn>`.
Not wired into hooks.py — invoked manually, kept here only so they're auditable (see ORG_SETUP.md).
"""

import frappe


def check_state():
	companies = frappe.get_all("Company", fields=["name", "abbr", "default_currency", "country"])
	print("Companies:", companies)
	for c in companies:
		n = frappe.db.count("Department", {"company": c["name"]})
		print(f"  {c['name']} -> {n} departments")
	print("Roles with 'Super Admin':", frappe.db.exists("Role", "Super Admin"))


DEPARTMENTS = [
	"Executive & Group Management",
	"Sales & Marketing",
	"CRM & Customer Service",
	"Land & Project Development",
	"Construction",
	"Engineering & Quantity Surveying",
	"Procurement & Supply Chain",
	"Inventory & Warehouse",
	"Finance & Accounts",
	"Human Resources",
	"Legal & Compliance",
	"IT & Systems",
	"Facilities Management",
]


def create_departments_for_all_companies():
	"""Mirror the 13 provisional departments (ORG_SETUP.md §3) onto every company that lacks them.

	Department.validate() calls nestedset.get_root_of("Department") whenever parent_department
	is empty, which finds the *first* root in the whole tree (Prime Lands Public Limited's) and
	assigns it regardless of company — fine for a single-company install, wrong for a forest of
	per-company roots. Patched out for just the root-department inserts below.
	"""
	import erpnext.setup.doctype.department.department as department_module

	original_get_root_of = department_module.get_root_of
	department_module.get_root_of = lambda doctype: None
	try:
		for company in frappe.get_all("Company", pluck="name"):
			if frappe.db.count("Department", {"company": company}) > 0:
				print("skip (already has departments):", company)
				continue
			abbr = frappe.db.get_value("Company", company, "abbr")
			root_name = f"All Departments-{abbr}"
			if not frappe.db.exists("Department", root_name):
				root = frappe.get_doc(
					{
						"doctype": "Department",
						"department_name": "All Departments",
						"company": company,
						"is_group": 1,
					}
				)
				root.insert(ignore_permissions=True, ignore_mandatory=True)
				root_name = root.name
			for dept in DEPARTMENTS:
				if frappe.db.exists("Department", {"department_name": dept, "company": company}):
					continue
				doc = frappe.get_doc(
					{
						"doctype": "Department",
						"department_name": dept,
						"company": company,
						"parent_department": root_name,
						"is_group": 0,
					}
				)
				doc.insert(ignore_permissions=True)
			frappe.db.commit()
			print("created departments for:", company)
	finally:
		department_module.get_root_of = original_get_root_of


def create_super_admin_role():
	"""DATABASE_ARCHITECTURE.md §7: Super Admin = no User Permission restriction row, sees every company."""
	if frappe.db.exists("Role", "Super Admin"):
		print("already exists: Super Admin")
	else:
		role = frappe.get_doc(
			{
				"doctype": "Role",
				"role_name": "Super Admin",
				"desk_access": 1,
			}
		)
		role.insert(ignore_permissions=True)
		frappe.db.commit()
		print("created role: Super Admin")

	# Administrator is the one real account on this dev site so far (ORG_SETUP.md:
	# "no employees, users... created — no confirmed staff list yet"). Give it the
	# Super Admin role so the access-control design is demonstrable end-to-end without
	# inventing fictitious named staff.
	admin = frappe.get_doc("User", "Administrator")
	if not any(r.role == "Super Admin" for r in admin.roles):
		admin.append("roles", {"role": "Super Admin"})
		admin.save(ignore_permissions=True)
		frappe.db.commit()
		print("assigned Super Admin role to Administrator")


def inspect_departments():
	rows = frappe.get_all(
		"Department",
		fields=["name", "company", "parent_department", "is_group", "department_name"],
		order_by="lft",
	)
	for r in rows:
		print(r)


def mark_setup_complete():
	"""We configured Company/Departments/Roles directly via console (ORG_SETUP.md), bypassing
	ERPNext's Setup Wizard UI entirely — which left the site thinking setup was never finished,
	so /app kept redirecting to the wizard. This just tells it the truth."""
	frappe.db.set_single_value("System Settings", "setup_complete", 1)
	frappe.db.commit()
	print("setup_complete set to 1")


def mark_installed_apps_setup_complete():
	"""frappe.is_setup_complete() actually checks Installed Application.is_setup_complete
	for frappe + erpnext, not System Settings — that's the real switch."""
	rows = frappe.get_all("Installed Application", filters={"app_name": ["in", ["frappe", "erpnext"]]}, pluck="name")
	for name in rows:
		frappe.db.set_value("Installed Application", name, "is_setup_complete", 1)
	frappe.db.commit()
	frappe.cache.delete_value("app_hooks")
	print("Installed Application rows updated:", rows)
	print("is_setup_complete() now:", frappe.is_setup_complete())
