"""What people send from the product's public website, and the platform admin's list of it.

`enquire` is the one call here that anyone may make without signing in. It only ever adds a line:
it reads nothing back, says the same thing whatever is stored, and takes a limited number an hour,
counted for the whole site. (Not by address: behind the web servers every visitor can look like the
same one, and a limit by address would then shut out everybody or nobody.)"""

import frappe
from frappe.utils import add_to_date, now_datetime, validate_email_address

from primeos.saas_platform import api
from primeos.tenant_setup import is_platform_site

STATUSES = ("New", "In talks", "Won", "Closed")
PER_HOUR = 40
PER_EMAIL_A_DAY = 3
LENGTHS = {"person": 100, "email": 140, "phone": 40, "business_name": 120, "plan": 60, "size": 60, "message": 1500}
THANKS = {"ok": True}


def _clean(value, length):
	"""Plain text. Control characters go; it is shown as text, never as a page."""
	text = "".join(c for c in str(value or "") if c == "\n" or c.isprintable())
	return text.strip()[:length]


@frappe.whitelist(allow_guest=True, methods=["POST"])
def enquire(person=None, email=None, phone=None, business_name=None, plan=None, size=None, message=None, website=None):
	"""`website` is a field no person sees. Something that fills it in is not a person: it is
	thanked and nothing is kept."""
	if not is_platform_site():
		frappe.throw("Enquiries are not taken here.", frappe.PermissionError)
	if website:
		return THANKS
	given = {"person": person, "email": email, "phone": phone, "business_name": business_name,
		"plan": plan, "size": size, "message": message}
	row = {k: _clean(v, LENGTHS[k]) for k, v in given.items()}
	row["email"] = row["email"].lower()
	if not row["person"]:
		frappe.throw("Please give your name.")
	if not validate_email_address(row["email"]):
		frappe.throw("Please give an email address we can answer to.")
	if frappe.db.count("Platform Enquiry", {"creation": [">", add_to_date(now_datetime(), hours=-1)]}) >= PER_HOUR:
		frappe.throw("We are getting a lot of messages just now. Please try again in an hour.")
	today = {"email": row["email"], "creation": [">", add_to_date(now_datetime(), days=-1)]}
	if frappe.db.count("Platform Enquiry", today) >= PER_EMAIL_A_DAY:
		return THANKS  # we have their message already
	frappe.get_doc({"doctype": "Platform Enquiry", "status": "New", **row}).insert(ignore_permissions=True)
	return THANKS


@frappe.whitelist()
def enquiries():
	api._require_admin()
	rows = frappe.get_all(
		"Platform Enquiry",
		fields=["name", "person", "email", "phone", "business_name", "plan", "size", "message", "status", "handled_by", "creation"],
		order_by="creation desc", limit=200,
	)
	return {"enquiries": rows, "new": frappe.db.count("Platform Enquiry", {"status": "New"}), "statuses": STATUSES}


@frappe.whitelist(methods=["POST"])
def set_status(name, status):
	api._require_admin()
	if status not in STATUSES:
		frappe.throw("Choose one of: " + ", ".join(STATUSES))
	doc = frappe.get_doc("Platform Enquiry", name)
	doc.status = status
	doc.handled_by = frappe.session.user
	doc.save(ignore_permissions=True)
	return {"name": name, "status": status}


@frappe.whitelist(methods=["POST"])
def remove(name):
	"""Take an enquiry away for good: junk, or a person who asks for their details to be removed."""
	api._require_admin()
	frappe.delete_doc("Platform Enquiry", name, ignore_permissions=True, force=True, delete_permanently=True)
	return {"removed": name}
