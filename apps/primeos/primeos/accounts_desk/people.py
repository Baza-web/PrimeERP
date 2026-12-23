# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Giving people access to Accounts, from the Admin Panel.

Access is ERPNext's own role, so there is one answer to "may this person see the books": Accounts
User does the day to day work, Accounts Manager also changes the accounts, taxes and companies'
settings. Taking access away removes both. Who may do this is who may use the Admin Panel."""

import frappe
from frappe import _

from primeos.accounts_desk.access import MANAGER, ROLES, USER, is_on
from primeos.prime_os.admin_panel import _is_real_user, _require_admin_permission

LEVELS = {"none": (), "user": (USER,), "manager": (USER, MANAGER)}


def level_of(roles):
	return "manager" if MANAGER in roles else "user" if USER in roles else "none"


@frappe.whitelist()
def access_list():
	"""For the Admin Panel: is there an Accounts department on this site, and who may open it."""
	_require_admin_permission()
	if not is_on():
		return {"on": False, "levels": {}}
	held = {}
	for r in frappe.get_all("Has Role", filters={"parenttype": "User", "role": ["in", ROLES]}, fields=["parent", "role"]):
		held.setdefault(r.parent, set()).add(r.role)
	return {"on": True, "levels": {user: level_of(roles) for user, roles in held.items()}}


@frappe.whitelist(methods=["POST"])
def set_access(user: str, level: str):
	_require_admin_permission()
	if not is_on():
		frappe.throw(_("The Accounts department is not switched on for this business."), frappe.PermissionError)
	if level not in LEVELS:
		frappe.throw(_("Choose no access, day to day, or full."))
	if not frappe.db.exists("User", user) or not _is_real_user(user, frappe.get_roles(user)):
		frappe.throw(_("{0} is not a person on this site.").format(user))
	doc = frappe.get_doc("User", user)
	wanted, held = set(LEVELS[level]), {r.role for r in doc.roles} & set(ROLES)
	if wanted - held:
		doc.append_roles(*sorted(wanted - held))
	for row in [r for r in doc.roles if r.role in held - wanted]:
		doc.roles.remove(row)
	if wanted != held:
		doc.save(ignore_permissions=True)
		now = level_of(set(frappe.get_all("Has Role", filters={"parent": user, "parenttype": "User"}, pluck="role")))
		if now != level:
			frappe.throw(_("{0} gets their roles from the profile {1}. Change it there, or take the profile off them first.")
				.format(user, doc.get("role_profile_name") or ""))
		doc.add_comment("Info", _("Accounts access set to {0} by {1}").format(level, frappe.session.user))
	return {"user": user, "level": level}
