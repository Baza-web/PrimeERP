# Copyright (c) 2026, Prime Lands PLC and Contributors
# See license.txt

import frappe
from frappe.tests.utils import FrappeTestCase

from primeos.prime_os.documents_report import files_of, list_documents, remove_file, summary


class TestDocumentsReport(FrappeTestCase):
	def setUp(self):
		self.lead = frappe.get_doc({"doctype": "Lead", "lead_name": "Test Docs Lead"}).insert(
			ignore_permissions=True
		)
		self.file_on_lead = frappe.get_doc({
			"doctype": "File", "file_name": "test_docs_lead.txt", "content": "lead attachment",
			"attached_to_doctype": "Lead", "attached_to_name": self.lead.name,
		}).insert(ignore_permissions=True)

		self.todo = frappe.get_doc({"doctype": "ToDo", "description": "Test Docs ToDo"}).insert(
			ignore_permissions=True
		)
		self.file_outside_scope = frappe.get_doc({
			"doctype": "File", "file_name": "test_docs_todo.txt", "content": "todo attachment",
			"attached_to_doctype": "ToDo", "attached_to_name": self.todo.name,
		}).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.delete_doc("File", self.file_on_lead.name, force=True, ignore_permissions=True)
		frappe.delete_doc("File", self.file_outside_scope.name, force=True, ignore_permissions=True)
		frappe.delete_doc("ToDo", self.todo.name, force=True, ignore_permissions=True)
		frappe.delete_doc("Lead", self.lead.name, force=True, ignore_permissions=True)
		frappe.db.commit()

	def test_file_on_allowed_doctype_is_listed(self):
		names = [row.name for row in list_documents()]
		self.assertIn(self.file_on_lead.name, names)

	def test_file_outside_allowed_doctypes_is_excluded(self):
		names = [row.name for row in list_documents()]
		self.assertNotIn(self.file_outside_scope.name, names)

	def test_filter_by_doctype(self):
		rows = list_documents(doctype="Lead")
		self.assertTrue(all(row.attached_to_doctype == "Lead" for row in rows))
		self.assertIn(self.file_on_lead.name, [row.name for row in rows])

	def test_filter_by_doctype_outside_allowed_list_returns_nothing(self):
		rows = list_documents(doctype="ToDo")
		self.assertEqual(rows, [])

	def test_the_files_of_one_record_and_who_may_take_them_off(self):
		email = "test_docs_seller@example.com"
		if not frappe.db.exists("User", email):
			frappe.get_doc({
				"doctype": "User", "email": email, "first_name": "Seller", "send_welcome_email": 0,
				"roles": [{"role": "Sales Manager"}],
			}).insert(ignore_permissions=True)
		self.addCleanup(frappe.delete_doc, "User", email, force=True, ignore_permissions=True)
		self.addCleanup(frappe.set_user, "Administrator")
		self.assertEqual([f.name for f in files_of("Lead", self.lead.name)], [self.file_on_lead.name])
		with self.assertRaises(frappe.ValidationError):
			files_of("ToDo", self.todo.name)
		with self.assertRaises(frappe.ValidationError):
			remove_file(self.file_outside_scope.name)

		frappe.set_user(email)
		seen = files_of("Lead", self.lead.name)
		self.assertEqual([(f.name, f.mine) for f in seen], [(self.file_on_lead.name, False)])
		with self.assertRaises(frappe.PermissionError):
			remove_file(self.file_on_lead.name)
		frappe.set_user("Administrator")
		frappe.db.set_value("File", self.file_on_lead.name, "owner", email)
		frappe.set_user(email)
		remove_file(self.file_on_lead.name)
		self.assertEqual(files_of("Lead", self.lead.name), [])
		with self.assertRaises(frappe.PermissionError):
			frappe.set_user("Guest")
			files_of("Lead", self.lead.name)

	def test_summary_counts_reflect_listed_documents(self):
		result = summary()
		lead_count = next((row["count"] for row in result["by_doctype"] if row["doctype"] == "Lead"), 0)
		self.assertGreaterEqual(lead_count, 1)
		self.assertGreaterEqual(result["total"], 1)

	def test_permission_denied_user_sees_no_documents_without_lead_read(self):
		user = frappe.get_doc({
			"doctype": "User", "email": "test_docs_norole@example.com", "first_name": "NoRole",
			"send_welcome_email": 0,
		})
		if not frappe.db.exists("User", user.email):
			user.insert(ignore_permissions=True)
		try:
			frappe.set_user(user.email)
			rows = list_documents()
			self.assertNotIn(self.file_on_lead.name, [row.name for row in rows])
		finally:
			frappe.set_user("Administrator")
			frappe.delete_doc("User", "test_docs_norole@example.com", force=True, ignore_permissions=True)
