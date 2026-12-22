# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

"""What PRIME OS's own roles may do on ERPNext's records (install.ERPNEXT_ACCESS), and the two
cost approvals that finance gives on records it can read but not edit."""

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from primeos.prime_os.project_budget import is_cost_approver, set_budget_status

# two of the site's own companies, found when the tests start (never ERPNext's test fixtures)
COMPANY = OTHER_COMPANY = None
MARK = "Test RA "
USERS = {
	"pm": ("test_ra_pm@example.com", "Project Manager"),
	"fm": ("test_ra_fm@example.com", "Finance Manager"),
	"qs": ("test_ra_qs@example.com", "Quantity Surveyor"),
	"buyer": ("test_ra_buyer@example.com", "Procurement Officer"),
	"stores": ("test_ra_stores@example.com", "Inventory Controller"),
	"sales": ("test_ra_sales@example.com", "Sales Executive"),
	"service": ("test_ra_service@example.com", "Customer Service Officer"),
}


class TestRoleAccess(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		global COMPANY, OTHER_COMPANY
		names = frappe.get_all(
			"Company", filters={"name": ["not like", "\\_Test%"], "is_group": 0}, pluck="name", order_by="creation"
		)
		COMPANY, OTHER_COMPANY = names[0], (names[1] if len(names) > 1 else None)
		for email, role in USERS.values():
			if not frappe.db.exists("User", email):
				frappe.get_doc(
					{
						"doctype": "User",
						"email": email,
						"first_name": role,
						"send_welcome_email": 0,
						"roles": [{"role": role}],
					}
				).insert(ignore_permissions=True)

	@classmethod
	def tearDownClass(cls):
		frappe.set_user("Administrator")
		for email, _role in USERS.values():
			frappe.delete_doc("User", email, force=1, ignore_permissions=True)
		super().tearDownClass()

	def setUp(self):
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user("Administrator")
		for name in frappe.get_all("Purchase Order", filters={"supplier": ["like", MARK + "%"]}, pluck="name"):
			doc = frappe.get_doc("Purchase Order", name)
			if doc.docstatus == 1:
				doc.cancel()
			frappe.delete_doc("Purchase Order", name, force=1, ignore_permissions=True)
		for name in frappe.get_all("BOQ", filters={"project": ["like", MARK + "%"]}, pluck="name"):
			frappe.delete_doc("BOQ", name, force=1, ignore_permissions=True)
		for doctype, field in (
			("Project", "project_name"),
			("Supplier", "supplier_name"),
			("Item", "item_name"),
			("Warehouse", "warehouse_name"),
		):
			for name in frappe.get_all(doctype, filters={field: ["like", MARK + "%"]}, pluck="name"):
				frappe.delete_doc(doctype, name, force=1, ignore_permissions=True)

	def as_(self, who):
		frappe.set_user(USERS[who][0])

	def project(self, lines=True, company=None):
		"""A project made by the administrator, named so tearDown finds it."""
		frappe.set_user("Administrator")
		doc = frappe.get_doc(
			{
				"doctype": "Project",
				"project_name": MARK + frappe.generate_hash(length=8),
				"company": company or COMPANY,
				"budget_lines": [{"category": "Construction", "description": "Build", "budgeted_amount": 5000}]
				if lines
				else [],
			}
		).insert()
		return doc.name

	# --- projects -------------------------------------------------------------------------

	def test_a_project_manager_registers_a_project(self):
		self.as_("pm")
		doc = frappe.get_doc(
			{"doctype": "Project", "project_name": MARK + frappe.generate_hash(length=8), "company": COMPANY}
		).insert()
		self.assertTrue(frappe.db.exists("Project", doc.name))

	def test_sales_staff_cannot_register_a_project(self):
		self.as_("sales")
		doc = frappe.get_doc(
			{"doctype": "Project", "project_name": MARK + frappe.generate_hash(length=8), "company": COMPANY}
		)
		self.assertRaises(frappe.PermissionError, doc.insert)

	def test_finance_reads_a_project_but_cannot_edit_it(self):
		name = self.project()
		self.as_("fm")
		doc = frappe.get_doc("Project", name)
		self.assertTrue(doc.has_permission("read"))
		self.assertFalse(doc.has_permission("write"))
		doc.project_name = MARK + "renamed by finance"
		self.assertRaises(frappe.PermissionError, doc.save)

	# --- the budget's steps -----------------------------------------------------------------

	def test_finance_approves_a_budget_the_project_manager_submitted(self):
		name = self.project()
		self.as_("pm")
		self.assertFalse(is_cost_approver())
		self.assertEqual(set_budget_status(name, "Submitted for Approval"), "Submitted for Approval")
		# the one who asks cannot also approve
		self.assertRaises(frappe.PermissionError, set_budget_status, name, "Approved")

		self.as_("fm")
		self.assertTrue(is_cost_approver())
		self.assertEqual(set_budget_status(name, "Approved"), "Approved")
		stored = frappe.db.get_value("Project", name, ["budget_status", "budget_approved_by"], as_dict=True)
		self.assertEqual(stored.budget_status, "Approved")
		self.assertEqual(stored.budget_approved_by, USERS["fm"][0])

	def test_a_budget_cannot_skip_the_request(self):
		name = self.project()
		self.as_("fm")
		self.assertRaises(frappe.ValidationError, set_budget_status, name, "Approved")
		self.assertEqual(frappe.db.get_value("Project", name, "budget_status"), "Draft")

	def test_a_budget_without_lines_cannot_be_submitted(self):
		name = self.project(lines=False)
		self.as_("pm")
		self.assertRaises(frappe.ValidationError, set_budget_status, name, "Submitted for Approval")

	def test_finance_cannot_submit_or_redraft_a_budget_for_the_project_team(self):
		name = self.project()
		self.as_("fm")
		self.assertRaises(frappe.PermissionError, set_budget_status, name, "Submitted for Approval")

	def test_someone_who_cannot_read_the_project_cannot_move_its_budget(self):
		name = self.project()
		self.as_("sales")
		self.assertRaises(frappe.PermissionError, set_budget_status, name, "Submitted for Approval")

	def test_finance_reopens_an_approved_budget_and_the_team_redrafts_it(self):
		name = self.project()
		self.as_("pm")
		set_budget_status(name, "Submitted for Approval")
		self.as_("fm")
		set_budget_status(name, "Approved")
		self.assertEqual(set_budget_status(name, "Rejected"), "Rejected")
		self.as_("pm")
		self.assertEqual(set_budget_status(name, "Draft"), "Draft")
		self.assertIsNone(frappe.db.get_value("Project", name, "budget_approved_by"))

	def test_finance_approves_the_budget_it_was_shown(self):
		name = self.project()
		self.as_("pm")
		set_budget_status(name, "Submitted for Approval")
		self.as_("fm")
		# the team changed the lines after finance opened the budget
		self.assertRaises(frappe.ValidationError, set_budget_status, name, "Approved", expected_total=4000)
		self.assertEqual(frappe.db.get_value("Project", name, "budget_status"), "Submitted for Approval")
		self.assertEqual(set_budget_status(name, "Approved", expected_total=5000), "Approved")

	def test_saving_the_project_directly_does_not_get_round_finance(self):
		name = self.project()
		self.as_("pm")
		set_budget_status(name, "Submitted for Approval")
		doc = frappe.get_doc("Project", name)
		doc.budget_status = "Rejected"
		self.assertRaises(frappe.PermissionError, doc.save)
		self.as_("fm")
		set_budget_status(name, "Approved")

		# the team cannot withdraw finance's approval, nor rewrite who gave it
		self.as_("pm")
		doc = frappe.get_doc("Project", name)
		doc.budget_status = "Draft"
		self.assertRaises(frappe.PermissionError, doc.save)
		doc = frappe.get_doc("Project", name)
		doc.budget_approved_by = USERS["pm"][0]
		doc.save()
		self.assertEqual(frappe.db.get_value("Project", name, "budget_approved_by"), USERS["fm"][0])

	# --- bills of quantities ------------------------------------------------------------------

	def boq(self, project):
		self.as_("qs")
		return frappe.get_doc(
			{
				"doctype": "BOQ",
				"project": project,
				"items": [{"category": "Civil", "description": "Excavation", "uom": "Cum", "quantity": 10, "rate": 50}],
			}
		).insert()

	def test_a_quantity_surveyor_prepares_a_bill_and_finance_approves_it(self):
		bill = self.boq(self.project())
		self.assertEqual(bill.total_amount, 500)
		# the surveyor cannot approve their own bill
		self.assertRaises(frappe.PermissionError, bill.approve)
		self.assertEqual(frappe.db.get_value("BOQ", bill.name, "status"), "Draft")

		self.as_("fm")
		frappe.get_doc("BOQ", bill.name).approve(expected_total=500)
		stored = frappe.db.get_value("BOQ", bill.name, ["status", "approved_by"], as_dict=True)
		self.assertEqual(stored.status, "Approved")
		self.assertEqual(stored.approved_by, USERS["fm"][0])

	def test_finance_cannot_edit_a_bill_it_approves(self):
		bill = self.boq(self.project())
		self.as_("fm")
		doc = frappe.get_doc("BOQ", bill.name)
		doc.items[0].rate = 1
		self.assertRaises(frappe.PermissionError, doc.save)

	def test_a_bill_changed_since_it_was_shown_is_not_approved(self):
		bill = self.boq(self.project())
		self.as_("fm")
		self.assertRaises(frappe.ValidationError, frappe.get_doc("BOQ", bill.name).approve, expected_total=499)
		self.assertEqual(frappe.db.get_value("BOQ", bill.name, "status"), "Draft")

	def test_approve_acts_on_the_stored_bill_not_the_copy_sent(self):
		bill = self.boq(self.project())
		self.as_("fm")
		sent = frappe.get_doc("BOQ", bill.name)
		sent.items[0].rate = 1  # what a caller could post with the request
		sent.approve()
		self.assertEqual(frappe.db.get_value("BOQ", bill.name, "total_amount"), 500)

	def test_an_approved_bill_is_reopened(self):
		bill = self.boq(self.project())
		self.as_("fm")
		frappe.get_doc("BOQ", bill.name).approve()
		self.as_("sales")
		self.assertRaises(frappe.PermissionError, frappe.get_doc("BOQ", bill.name).reopen)
		self.as_("qs")
		frappe.get_doc("BOQ", bill.name).reopen()
		stored = frappe.db.get_value("BOQ", bill.name, ["status", "approved_by"], as_dict=True)
		self.assertEqual(stored.status, "Draft")
		self.assertIsNone(stored.approved_by)

	def test_an_approved_bill_keeps_its_approver_and_its_project(self):
		first, second = self.project(), self.project()
		bill = self.boq(first)
		self.as_("fm")
		frappe.get_doc("BOQ", bill.name).approve()
		self.as_("qs")
		doc = frappe.get_doc("BOQ", bill.name)
		doc.approved_by = USERS["qs"][0]
		doc.save()
		self.assertEqual(frappe.db.get_value("BOQ", bill.name, "approved_by"), USERS["fm"][0])
		doc = frappe.get_doc("BOQ", bill.name)
		doc.project = second
		self.assertRaises(frappe.ValidationError, doc.save)

	def test_a_bill_cannot_be_put_into_a_company_the_surveyor_is_not_in(self):
		if not OTHER_COMPANY:
			self.skipTest("needs two companies")
		theirs = self.project(company=OTHER_COMPANY)
		frappe.set_user("Administrator")
		frappe.permissions.add_user_permission("Company", COMPANY, USERS["qs"][0])
		self.addCleanup(self.lift_company_limit, USERS["qs"][0])
		self.as_("qs")
		for company in (None, COMPANY):
			with self.subTest(company=company):
				doc = frappe.get_doc(
					{
						"doctype": "BOQ", "project": theirs, "company": company,
						"items": [{"category": "Civil", "description": "x", "uom": "Cum", "quantity": 1, "rate": 1}],
					}
				)
				self.assertRaises(frappe.PermissionError, doc.insert)
		# and a bill always takes its project's company, whatever was sent
		frappe.set_user("Administrator")
		self.lift_company_limit(USERS["qs"][0])
		bill = frappe.get_doc(
			{
				"doctype": "BOQ", "project": theirs, "company": COMPANY,
				"items": [{"category": "Civil", "description": "x", "uom": "Cum", "quantity": 1, "rate": 1}],
			}
		).insert()
		self.assertEqual(bill.company, OTHER_COMPANY)

	def lift_company_limit(self, user):
		frappe.set_user("Administrator")
		for name in frappe.get_all("User Permission", filters={"user": user, "allow": "Company"}, pluck="name"):
			frappe.delete_doc("User Permission", name, force=1, ignore_permissions=True)
		frappe.clear_cache(user=user)

	# --- the grants themselves --------------------------------------------------------------

	def test_each_role_is_granted_once_and_a_removed_grant_stays_removed(self):
		from primeos import install

		frappe.set_user("Administrator")
		rule = {"parent": "Warehouse", "role": "Inventory Controller", "permlevel": 0}
		row = frappe.db.get_value("Custom DocPerm", rule, ["name", "read", "create", "export", "delete", "if_owner"], as_dict=True)
		self.assertTrue(row and row.read and row.create)
		self.assertFalse(row.export or row.delete or row.if_owner)
		install.grant_erpnext_access()
		self.assertEqual(frappe.db.count("Custom DocPerm", rule), 1)  # no second row
		# an administrator takes the grant away: the next update does not put it back
		frappe.delete_doc("Custom DocPerm", row.name, force=1, ignore_permissions=True)
		install.grant_erpnext_access()
		self.assertEqual(frappe.db.count("Custom DocPerm", rule), 0)

	def test_the_roles_can_pick_what_their_forms_ask_for(self):
		for who, doctypes in (
			("stores", ("Item Group", "UOM", "Company", "Project", "Warehouse")),
			("buyer", ("Supplier Group", "Item", "Warehouse", "Project", "Company", "Supplier")),
			("pm", ("Company", "Land Parcel")),
			("qs", ("Project",)),
			("service", ("Customer", "Property Unit", "Issue Priority", "Issue Type", "Company")),
			("sales", ("Project", "Customer", "Lead", "Property Unit", "Unit Type", "Construction Milestone", "Company")),
			("pm", ("Sales Agreement", "Supplier", "Customer", "Property Unit")),
		):
			self.as_(who)
			for doctype in doctypes:
				with self.subTest(who=who, doctype=doctype):
					self.assertTrue(frappe.has_permission(doctype, "select") or frappe.has_permission(doctype, "read"))

	def test_picking_a_record_is_not_reading_it(self):
		self.as_("service")
		self.assertTrue(frappe.has_permission("Customer", "select"))
		self.assertFalse(frappe.has_permission("Customer", "read"))
		self.assertFalse(frappe.has_permission("Customer", "write"))
		self.as_("pm")
		self.assertTrue(frappe.has_permission("Sales Agreement", "select"))
		self.assertFalse(frappe.has_permission("Sales Agreement", "read"))

	def test_a_sales_executive_cannot_set_commission(self):
		self.as_("sales")
		self.assertTrue(frappe.has_permission("Sales Agent", "read"))
		self.assertFalse(frappe.has_permission("Sales Agent", "write"))
		self.assertFalse(frappe.has_permission("Sales Agent", "create"))

	def test_an_edit_is_refused_when_someone_else_saved_first(self):
		from primeos.prime_os.forms import save_changes

		name = self.project()
		opened = str(frappe.db.get_value("Project", name, "modified"))
		self.as_("pm")
		save_changes("Project", name, {"notes": "first"}, modified=opened)
		# a second person still has the form they opened before that save
		self.assertRaises(frappe.TimestampMismatchError, save_changes, "Project", name, {"notes": "second"}, modified=opened)
		self.assertIn("first", frappe.db.get_value("Project", name, "notes"))
		# and the form's save keeps the document's own permissions
		self.as_("fm")
		now = str(frappe.db.get_value("Project", name, "modified"))
		self.assertRaises(frappe.PermissionError, save_changes, "Project", name, {"notes": "finance"}, modified=now)
		self.assertRaises(frappe.ValidationError, save_changes, "Project", name, {"owner": "x@example.com"})

	# --- buying and stores ------------------------------------------------------------------

	def item(self):
		frappe.set_user("Administrator")
		return frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": "TEST-RA-" + frappe.generate_hash(length=6).upper(),
				"item_name": MARK + "survey service",
				"item_group": "Services",
				"stock_uom": "Nos",
				"is_stock_item": 0,
			}
		).insert()

	def test_a_procurement_officer_adds_a_supplier_and_places_an_order(self):
		item = self.item()
		self.as_("buyer")
		supplier = frappe.get_doc(
			{"doctype": "Supplier", "supplier_name": MARK + frappe.generate_hash(length=6), "supplier_type": "Company"}
		).insert()
		due = add_days(today(), 7)
		order = frappe.get_doc(
			{
				"doctype": "Purchase Order",
				"supplier": supplier.name,
				"company": COMPANY,
				"schedule_date": due,
				"items": [{"item_code": item.name, "qty": 3, "rate": 100, "schedule_date": due}],
			}
		).insert()
		self.assertEqual(order.docstatus, 0)
		self.assertEqual(order.total, 300)
		order.submit()
		self.assertEqual(frappe.db.get_value("Purchase Order", order.name, "docstatus"), 1)

	def test_a_project_manager_sees_orders_but_cannot_place_one(self):
		self.as_("pm")
		self.assertTrue(frappe.has_permission("Purchase Order", "read"))
		self.assertFalse(frappe.has_permission("Purchase Order", "create"))

	def test_an_inventory_controller_adds_an_item_and_a_store(self):
		self.as_("stores")
		item = frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": "TEST-RA-" + frappe.generate_hash(length=6).upper(),
				"item_name": MARK + "cement",
				"item_group": "Raw Material",
				"stock_uom": "Nos",
				"is_stock_item": 1,
			}
		).insert()
		self.assertTrue(frappe.db.exists("Item", item.name))
		store = frappe.get_doc(
			{"doctype": "Warehouse", "warehouse_name": MARK + frappe.generate_hash(length=6), "company": COMPANY}
		).insert()
		self.assertTrue(frappe.db.exists("Warehouse", store.name))

	def test_sales_staff_cannot_buy_or_stock(self):
		self.as_("sales")
		for doctype in ("Purchase Order", "Supplier", "Item", "Warehouse"):
			self.assertFalse(frappe.has_permission(doctype, "create"), doctype)
