"""The Prime Marina sample: one view per side and one price per place, in every wing.

An earlier version of the sample gave wings B to D a price premium and some wings a "Sea view".
The building's four wings are the same, so sample homes already made are brought in line once.
Homes a person has edited are no longer sample data (Property Unit clears the flag) and are not
touched; nor is the price of a home a reservation holds."""

import frappe

from primeos.property.sample_marina import same_in_every_wing, set_views


def execute():
	projects = frappe.get_all(
		"Property Unit", filters={"is_sample_data": 1, "tower": ["like", "Wing %"]}, pluck="project", distinct=True
	)
	for project in projects:
		if project:
			set_views(project)
			same_in_every_wing(project)
