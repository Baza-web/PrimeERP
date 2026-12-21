"""Fill the new `company` field on doctypes that derive it from a parent record
(DATABASE_ARCHITECTURE.md §7), for rows saved before the field existed. Without this, those rows
would have a blank company, which Frappe's non-strict User Permissions treat as visible to every
company's users."""

import frappe

# doctype -> (link field on it, doctype that link points to)
SOURCES = {
	"Reservation": ("property_unit", "Property Unit"),
	"Site Visit": ("project", "Project"),
	"Construction Milestone": ("project", "Project"),
	"Site Progress Report": ("project", "Project"),
	"Unit Type": ("project", "Project"),
	"Sales Target": ("sales_agent", "Sales Agent"),
	"Payment Plan Template": ("project", "Project"),
}


def execute():
	for doctype, (link_field, source_doctype) in SOURCES.items():
		frappe.db.sql(
			f"""
			update `tab{doctype}` child
			inner join `tab{source_doctype}` source on source.name = child.`{link_field}`
			set child.company = source.company
			where coalesce(child.company, '') = '' and coalesce(source.company, '') != ''
			"""
		)
