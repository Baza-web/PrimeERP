# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""Minimal real HR reporting on top of ERPNext's own Employee doctype and the frappe/hrms app's
Leave Application / Attendance doctypes -- HR is not a new primeos module, per ARCHITECTURE.md
§4's module map (`hr` -> ERPNext's own Employee/Attendance/Leave Application/Salary Structure/
Salary Slip). There is no HR design mockup and no HR-specific BRD item yet (docs/BRD.md only
mentions generic admin/finance/HR roles as part of a provisional org chart), so this is
deliberately scoped to what is real and uncontroversial: headcount, an employee directory, and
pending leave approvals -- not an invented payroll/attendance dashboard with numbers the client
has not yet confirmed.
"""

import frappe
from frappe.utils import flt, nowdate

from primeos.prime_os.access import company_filters, company_scope, company_sql, visible_companies
from primeos.prime_os.staff import own_only


def _require_read_permission():
    frappe.has_permission("Employee", "read", throw=True)
    # being on the staff opens a person's own record, not the list of everybody
    if own_only("Employee"):
        frappe.throw(frappe._("Only HR may see this."), frappe.PermissionError)


def _company_filters(scope, extra=None):
    return {**(extra or {}), **company_filters(scope)}


@frappe.whitelist()
def headcount(company=None):
    _require_read_permission()
    scope = company_scope(company)
    scope_clause, scope_params = company_sql(scope, "e.company")

    active_filters = _company_filters(scope, {"status": "Active"})
    total_filters = _company_filters(scope)

    by_department = frappe.db.sql(
        """
        select coalesce(d.department_name, e.department, 'Unassigned') as department, count(*) as headcount
        from `tabEmployee` e left join `tabDepartment` d on d.name = e.department
        where e.status = 'Active' {company_clause}
        group by coalesce(d.department_name, e.department, 'Unassigned')
        order by headcount desc, department
        """.format(company_clause=scope_clause),
        scope_params,
        as_dict=True,
    )

    pending_leave_filters = _company_filters(scope, {"status": "Open"})

    return {
        "company": company,
        "total_employees": frappe.db.count("Employee", filters=total_filters),
        "active_employees": frappe.db.count("Employee", filters=active_filters),
        "by_department": by_department,
        "pending_leave_applications": frappe.db.count("Leave Application", filters=pending_leave_filters),
        "present_today": frappe.db.count(
            "Attendance", filters=_company_filters(scope, {"docstatus": 1, "status": "Present", "attendance_date": nowdate()})
        ),
        "on_leave_today": _on_leave_today(scope),
        "headcount_by_company": _headcount_by_company(scope) if not company else None,
    }


def _on_leave_today(scope):
    """People with approved leave over today, and those marked so by hand: on a holiday nobody is marked."""
    away = set(frappe.get_all("Leave Application", pluck="employee", filters=_company_filters(
        scope, {"docstatus": 1, "status": "Approved", "from_date": ["<=", nowdate()], "to_date": [">=", nowdate()]})))
    marked = frappe.get_all("Attendance", pluck="employee", filters=_company_filters(
        scope, {"docstatus": 1, "status": "On Leave", "attendance_date": nowdate()}))
    return len(away.union(marked))


def _headcount_by_company(scope):
    out = []
    for company_name in visible_companies(scope):
        count = frappe.db.count("Employee", filters={"company": company_name, "status": "Active"})
        out.append({"company": company_name, "active_employees": count})
    return out


@frappe.whitelist()
def employee_directory(company=None):
    _require_read_permission()
    # everyone still with the company: someone set Inactive or Suspended can be set back from here
    filters = _company_filters(company_scope(company), {"status": ["!=", "Left"]})
    return frappe.get_all(
        "Employee",
        filters=filters,
        fields=["name", "employee_name", "department", "department.department_name as department_name", "designation", "company", "date_of_joining", "status"],
        order_by="employee_name asc",
        limit_page_length=0,
    )


@frappe.whitelist()
def pending_leave_applications(company=None):
    _require_read_permission()
    filters = _company_filters(company_scope(company), {"status": "Open"})
    rows = frappe.get_all(
        "Leave Application",
        filters=filters,
        fields=["name", "employee_name", "leave_type", "from_date", "to_date", "total_leave_days", "company"],
        order_by="from_date asc",
        limit_page_length=0,
    )
    for row in rows:
        row["total_leave_days"] = flt(row["total_leave_days"])
    return rows
