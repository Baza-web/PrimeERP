# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Admin Panel: users and company access (BRD.md item 2, DATABASE_ARCHITECTURE.md §7,
docs/design/admin-panel-mockup.html).

No new doctype -- per §7's own note, this is purely Frappe/ERPNext's own `User`, `Role` and
`User Permission` doctypes, which already give exactly the access model the client confirmed:
a `Super Admin` role (already seeded, see ORG_SETUP.md) sees every company, and a `User
Permission` row per user x `Company` narrows everyone else to the companies they're assigned
to -- multiple rows for multi-company staff, no special case needed.

The mockup's "Directors" vs "Staff" tab split is not built here: it has no real stored backing
(no confirmed org-chart seniority tier exists per BRD.md item 2, still provisional per
ORG_SETUP.md), and guessing it from a role name (e.g. does "Group Chief Executive Officer"
count as a director the same way "Group Sales Director" obviously does?) would be inventing a
classification nobody has confirmed. A single honest "Users & Access" list is built instead;
the KPI tiles and table below use only what is actually stored (role membership, User
Permission rows, enabled/last_login).

User *creation* is also not duplicated here: Frappe's own New User form already handles
validation, invite emails and password policy, so "Add" in the frontend opens that screen
directly rather than reimplementing it. What's new here -- and what the mockup's edit drawer
is really for -- is managing company access on an existing user, which has no native Frappe UI.

Scope is deliberately limited to real work accounts: Frappe's own core test suite seeds a
handful of throwaway accounts (e.g. `test1@example.com`, `testdelete@example.com`) left over
from earlier `bench run-tests` runs. Some only ever hold `All`/`Guest`, but others pick up
`System Manager`, `Desk User` or a `_Test Role` from whatever core test created them last --
so a role-based filter alone cannot catch them all. The one thing every one of them shares,
and no real Prime Group account ever would, is the `@example.com` email domain (ERPNext's own
test-fixture convention) -- the same reasoning `finance_report.py` applies to ERPNext's own
`_Test Company%` fixtures, just keyed on email instead of name.
"""

import frappe

NOISE_ROLES = {"All", "Guest"}
TEST_FIXTURE_EMAIL_DOMAIN = "@example.com"
SUPER_ADMIN_ROLE = "Super Admin"


def _require_admin_permission():
    user_roles = set(frappe.get_roles(frappe.session.user))
    if not ({"System Manager", SUPER_ADMIN_ROLE} & user_roles):
        frappe.throw(
            frappe._("Only System Manager or Super Admin may view or change user access."),
            frappe.PermissionError,
        )


def _is_real_user(name, roles):
    if name in ("Administrator", "Guest"):
        return False
    if name.lower().endswith(TEST_FIXTURE_EMAIL_DOMAIN):
        return False
    return bool(set(roles) - NOISE_ROLES)


@frappe.whitelist()
def list_users():
    _require_admin_permission()

    users = frappe.get_all(
        "User",
        filters={"user_type": "System User"},
        fields=["name", "full_name", "enabled", "last_login", "creation"],
    )

    companies = frappe.get_all("Company", filters={"name": ["not like", "_Test%"]}, pluck="name")
    employees_by_user = {
        row.user_id: row
        for row in frappe.get_all(
            "Employee", filters={"user_id": ["is", "set"]}, fields=["user_id", "department", "designation"]
        )
    }

    result = []
    for u in users:
        roles = frappe.get_roles(u.name)
        if not _is_real_user(u.name, roles):
            continue

        is_super_admin = SUPER_ADMIN_ROLE in roles
        assigned_companies = frappe.get_all(
            "User Permission",
            filters={"user": u.name, "allow": "Company", "for_value": ["in", companies]},
            pluck="for_value",
        )

        if is_super_admin:
            access = {"mode": "all", "companies": []}
        elif assigned_companies:
            access = {"mode": "scoped", "companies": assigned_companies}
        else:
            access = {"mode": "unrestricted", "companies": []}

        employee = employees_by_user.get(u.name)

        if u.last_login:
            status = "Active"
        elif u.enabled:
            status = "Invited"
        else:
            status = "Suspended"

        result.append({
            "name": u.name,
            "full_name": u.full_name,
            "enabled": u.enabled,
            "status": status,
            "last_login": u.last_login,
            "is_super_admin": is_super_admin,
            "access": access,
            "department": employee.department if employee else None,
            "designation": employee.designation if employee else None,
        })

    return {
        "users": result,
        "companies": companies,
        "summary": {
            "total": len(result),
            "super_admins": sum(1 for r in result if r["is_super_admin"]),
            "companies": len(companies),
            "invited": sum(1 for r in result if r["status"] == "Invited"),
        },
    }


@frappe.whitelist()
def set_company_access(user, is_super_admin, companies=None):
    _require_admin_permission()

    if not frappe.db.exists("User", user):
        frappe.throw(frappe._("User {0} does not exist.").format(user))

    is_super_admin = frappe.utils.cint(is_super_admin)
    companies = frappe.parse_json(companies) if isinstance(companies, str) else (companies or [])

    user_doc = frappe.get_doc("User", user)
    has_role = SUPER_ADMIN_ROLE in frappe.get_roles(user)

    if is_super_admin and not has_role:
        user_doc.add_roles(SUPER_ADMIN_ROLE)
    elif not is_super_admin and has_role:
        user_doc.remove_roles(SUPER_ADMIN_ROLE)

    existing = frappe.get_all(
        "User Permission", filters={"user": user, "allow": "Company"}, fields=["name", "for_value"]
    )

    if is_super_admin:
        for row in existing:
            frappe.delete_doc("User Permission", row.name, ignore_permissions=True)
    else:
        existing_companies = {row.for_value for row in existing}
        wanted = set(companies)

        for row in existing:
            if row.for_value not in wanted:
                frappe.delete_doc("User Permission", row.name, ignore_permissions=True)

        for company in wanted - existing_companies:
            frappe.get_doc({
                "doctype": "User Permission", "user": user, "allow": "Company", "for_value": company,
            }).insert(ignore_permissions=True)

    frappe.db.commit()


@frappe.whitelist()
def toggle_user_enabled(user, enabled):
    _require_admin_permission()

    if user == frappe.session.user:
        frappe.throw(frappe._("You cannot disable your own account from here."))

    if not frappe.db.exists("User", user):
        frappe.throw(frappe._("User {0} does not exist.").format(user))

    frappe.db.set_value("User", user, "enabled", frappe.utils.cint(enabled))
    frappe.db.commit()
