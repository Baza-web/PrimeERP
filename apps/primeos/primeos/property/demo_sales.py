"""Demo sales for a project whose real sales list has not come yet: some homes shown as Sold and some
as Reserved, so that the Studio, the building and the lists can be seen working.

They set the home's status only, and mark it `status_is_demo`. No customer, reservation, agreement or
payment is invented, so Sales, Collections and Finance stay as they are. Every screen that shows one
says "Demo", and a buyer's own page never does: there such a home is what it really is, available.
It can be shared, held and quoted like any other; a real reservation takes the demo mark away.

	bench --site <site> execute primeos.property.demo_sales.load --kwargs "{'project': 'PROJ-0002'}"

`clear` puts them all back, from the Properties screen or with `bench execute`."""

import zlib

import frappe
from frappe import _
from frappe.utils import cint

from primeos.prime_os.access import company_scope
from primeos.property.sample_marina import _with_records
from primeos.property.studio import parse_floor

# Of every 100 homes from this floor up, how many are shown as sold and how many as reserved. The
# lower floors have sold furthest, as in a building on sale from the ground up.
SHARES = ((0, 42, 14), (8, 30, 13), (15, 20, 11), (20, 12, 12))
# the draw is by the home's code, not by chance: running it again gives the same homes


def shown_as(code, floor):
	sold, reserved = next((s, r) for start, s, r in reversed(SHARES) if max(cint(floor), 0) >= start)
	draw = zlib.crc32((code or "").encode()) % 100
	return "Sold" if draw < sold else "Reserved" if draw < sold + reserved else None


def load(project, commit=1):
	"""Show some of a project's homes as sold or reserved. Only an available home that no sales
	record names is touched, so running it again changes nothing."""
	if not frappe.db.exists("Project", project):
		frappe.throw(_("There is no project {0} here.").format(project))
	homes = frappe.get_all(
		"Property Unit", filters={"project": project, "status": "Available", "is_sample_data": 0}, fields=["name", "unit_code", "floor_no"],
	)
	taken = _with_records([h.name for h in homes])
	marked = {"Sold": 0, "Reserved": 0}
	for home in homes:
		status = None if home.name in taken else shown_as(home.unit_code, parse_floor(home.floor_no) or 0)
		if status:
			marked[status] += _put(home.name, status, 1, "status = 'Available'")
	if cint(commit):
		frappe.db.commit()
	return {"project": project, "sold": marked["Sold"], "reserved": marked["Reserved"]}


def _put(name, status, demo, only_if):
	"""Straight to the database: the home's own rules move its status only through a reservation. A
	home that somebody really reserved a moment ago is left as it is."""
	frappe.db.sql(
		f"""update `tabProperty Unit` set status = %s, status_is_demo = %s
			where name = %s and {only_if} and coalesce(active_reservation, '') = ''""",
		(status, demo, name),
	)
	done = frappe.db._cursor.rowcount
	frappe.clear_document_cache("Property Unit", name)
	return done


@frappe.whitelist(methods=["POST"])
def clear(project):
	"""Every home shown as sold or reserved for a demo is available again. A real sale is not touched."""
	frappe.has_permission("Property Unit", "write", throw=True)
	company = frappe.db.get_value("Project", project, "company")
	if not company:
		frappe.throw(_("Choose the project first."))
	company_scope(company)
	names = frappe.get_list("Property Unit", filters={"project": project, "status_is_demo": 1}, pluck="name", limit_page_length=0)
	return {"cleared": sum(_put(name, "Available", 0, "status_is_demo = 1") for name in names)}
