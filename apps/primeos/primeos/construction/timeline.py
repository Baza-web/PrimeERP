"""A project's timeline: its construction milestones, how far each has got and the project as a whole.

Read by the Studio (buyers see how far the building has got) and the Projects screen. Built on
`Construction Milestone`; nothing is stored here."""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate


FIELDS = [
	"name", "project", "milestone_name", "sequence", "status", "percent_complete", "weight", "target_date",
	"actual_completion_date", "is_sample_data",
]


def timeline(project):
	"""The milestones of `project` in order, with the project's overall progress.

	Overall progress is the average of the milestones' progress, weighted by their share of the
	project when every milestone has one, otherwise counting each equally. A completed milestone
	counts as 100%. Callers check access to the project first."""
	return timelines([project])[project]


def timelines(projects):
	"""`timeline` for several projects with one query: {project: timeline}."""
	by_project = {name: [] for name in projects}
	if projects:
		for row in frappe.get_all(
			"Construction Milestone", filters={"project": ["in", list(projects)]}, fields=FIELDS,
			order_by="sequence asc, target_date asc, creation asc", limit_page_length=0,
		):
			by_project[row.project].append(row)
	return {name: _summarise(rows) for name, rows in by_project.items()}


def _summarise(rows):
	today = getdate(nowdate())
	milestones = []
	for row in rows:
		done = row.status == "Completed"
		percent = 100.0 if done else min(max(flt(row.percent_complete), 0), 100)
		target = getdate(row.target_date) if row.target_date else None
		milestones.append({
			"name": row.name,
			"title": row.milestone_name,
			"sequence": cint(row.sequence),
			"status": row.status or "Pending",
			"percent": round(percent, 1),
			"weight": flt(row.weight) if flt(row.weight) > 0 else None,
			"target_date": str(target) if target else None,
			"completed_on": str(row.actual_completion_date) if done and row.actual_completion_date else None,
			"overdue": bool(target and not done and target < today),
		})

	weighted = bool(milestones) and all(m["weight"] for m in milestones)
	if not milestones:
		overall = None
	elif weighted:
		overall = sum(m["percent"] * m["weight"] for m in milestones) / sum(m["weight"] for m in milestones)
	else:
		overall = sum(m["percent"] for m in milestones) / len(milestones)

	pending = [m for m in milestones if m["status"] != "Completed"]
	if milestones and not pending:
		# all done: the project finished on the last completion date
		dates = [m["completed_on"] or m["target_date"] for m in milestones]
	else:
		dates = [m["target_date"] for m in milestones]
	dates = [d for d in dates if d]
	return {
		"milestones": milestones,
		"percent_complete": round(overall, 1) if overall is not None else None,
		"weighted": weighted,
		"completed": len(milestones) - len(pending),
		"current": pending[0]["name"] if pending else None,
		"finished": bool(milestones) and not pending,
		"expected_completion": max(dates) if dates else None,
		"overdue": sum(1 for m in milestones if m["overdue"]),
		"is_sample_data": any(cint(r.is_sample_data) for r in rows),
	}


@frappe.whitelist()
def project_timeline(project):
	"""The timeline of a project the caller may read."""
	if not project or not frappe.db.exists("Project", project):
		frappe.throw(_("Project {0} was not found.").format(project), frappe.DoesNotExistError)
	if not frappe.has_permission("Project", "read", doc=project):
		frappe.throw(_("You may not see project {0}.").format(project), frappe.PermissionError)
	return timeline(project)


@frappe.whitelist()
def progress(projects):
	"""Overall progress of several projects at once, for lists: {project: percent or None}.

	Projects the caller may not read are left out."""
	try:
		names = frappe.parse_json(projects) if isinstance(projects, str) else projects
	except ValueError:
		names = None
	if not isinstance(names, list):
		frappe.throw(_("Give a list of projects."))
	names = [n for n in names[:200] if isinstance(n, str)]
	# get_list applies the caller's permissions, Company user permissions included
	readable = frappe.get_list("Project", filters={"name": ["in", names]}, pluck="name") if names else []
	return {
		name: {
			"percent_complete": result["percent_complete"],
			"expected_completion": result["expected_completion"],
			"is_sample_data": result["is_sample_data"],
		}
		for name, result in timelines(readable).items()
	}
