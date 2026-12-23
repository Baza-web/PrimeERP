"""How the server's provisioner (infra/server/tenant_provision.py, root, on the host) asks a site
for something, or makes or clears away a site. Run inside the bench, from the `sites` folder:

	../env/bin/python -m primeos.saas_platform.run_job <job> <site>   < payload.json

Everything the job needs comes in as one JSON object on standard input, never as an argument: a
command line is visible to every process on the machine, and `bench` writes each one it runs into
logs/bench.log. That is why this is not `bench execute`, and why the database root password and a
new site's Administrator password come the same way.

Only the jobs listed here can be run. The answer is the last line printed, after MARK:
	PRIMEOS_JOB {"ok": true, "result": ...}     or     PRIMEOS_JOB {"ok": false, "error": "..."}
"""

import fcntl
import hashlib
import json
import os
import re
import shutil
import sys
import time

MARK = "PRIMEOS_JOB "
SITE = re.compile(r"[a-z][a-z0-9-]{1,30}[a-z0-9](\.[a-z0-9-]+)+")
APPS = ("erpnext", "hrms", "primeos")
# the only database names this tool will look into or drop: the ones Frappe makes from a path
DB_NAME = re.compile(r"_[0-9a-f]{16}")


class Refusal(RuntimeError):
	"""Said in full to the console: what was found, and that nothing was removed."""

# what may be asked of a site: the name the provisioner uses, and the function it stands for
SITE_JOBS = {
	"pending": "primeos.saas_platform.jobs.pending",
	"live_sites": "primeos.saas_platform.jobs.live_sites",
	"report": "primeos.saas_platform.jobs.report",
	"adopt": "primeos.saas_platform.jobs.adopt",
	"add_platform_admin": "primeos.saas_platform.jobs.add_platform_admin",
	"site_stats": "primeos.saas_platform.jobs.site_stats",
	"next_check": "primeos.saas_platform.jobs.next_check",
	"report_checks": "primeos.saas_platform.jobs.report_checks",
	"system_check": "primeos.system_check.run",
	"setup": "primeos.tenant_setup.setup",
	"owner_links": "primeos.tenant_setup.owner_links",
	"set_plan": "primeos.plans.set_plan",
}


def on_site(site, method, kwargs):
	"""Call one of the listed functions on a site, as its Administrator, and keep what it did."""
	import frappe

	if not os.path.exists(os.path.join(site, "site_config.json")):
		raise ValueError(f"There is no site {site} on this server.")
	frappe.init(site=site)
	try:
		frappe.connect()
		frappe.set_user("Administrator")
		result = frappe.get_attr(method)(**kwargs)
		frappe.db.commit()
		return result
	except Exception:
		if getattr(frappe.local, "db", None):
			frappe.db.rollback()
		raise
	finally:
		frappe.destroy()


def _making_lock(wait=False):
	"""Held for as long as a site is being made. A run that was cut off on the host leaves the
	making going on in here; nothing may clear that site away until it has stopped."""
	lock = open(".primeos_new_site.lock", "w")
	try:
		fcntl.flock(lock, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
	except OSError:
		lock.close()
		return None
	return lock


def busy(site):
	lock = _making_lock()
	if lock:
		lock.close()
	return {"busy": lock is None}


def new_site(site, db_root_password, admin_password, apps=None):
	"""`bench new-site`, with the two passwords handed over in memory."""
	import frappe
	from frappe.commands.site import new_site as command

	apps = list(apps or APPS)
	if any(app not in APPS for app in apps):
		raise ValueError("Only ERPNext, HR and PRIME OS are installed on a business's site.")
	lock = _making_lock()
	if not lock:
		raise RuntimeError("Another site is still being made. Try again when it has finished.")
	try:
		# again, now that nothing else can be making a site: the address and its database are free
		check_free(site, db_root_password)
	except Exception:
		lock.close()
		raise
	args = [
		site, "--mariadb-user-host-login-scope=%",
		"--db-root-password", db_root_password, "--admin-password", admin_password,
	]
	for app in apps:
		args += ["--install-app", app]
	try:
		command.main(args=args, standalone_mode=False)
	finally:
		frappe.destroy()
		lock.close()
	return {"site": site}


def path_db_name(site):
	"""The database name Frappe gives a site made at this path (frappe/installer.py: an underscore
	and the first 16 hex digits of the SHA-1 of the site folder's real path)."""
	return "_" + hashlib.sha1(os.path.realpath(site).encode(), usedforsecurity=False).hexdigest()[:16]


def site_settings(site):
	"""The site's own site_config.json. {} when it has none; one that cannot be read raises."""
	path = os.path.join(site, "site_config.json")
	if not os.path.exists(path):
		return {}
	with open(path) as f:
		return json.load(f)


def named_elsewhere(site, db_name):
	"""Another site on this server that keeps its data in this database, or None. A settings file
	that cannot be read cannot be ruled out, so that raises."""
	for other in sorted(os.listdir(".")):
		if other == site or not os.path.isfile(os.path.join(other, "site_config.json")):
			continue
		if site_settings(other).get("db_name") == db_name:
			return other
	return None


def _root(db_root_password):
	import frappe
	# named in full: `import frappe` alone does not load frappe.database (it is only there once
	# something else has connected to a site in the same process)
	from frappe.database import get_db

	return get_db(
		socket=frappe.conf.db_socket, host=frappe.conf.db_host, port=frappe.conf.db_port,
		user="root", password=db_root_password, cur_db_name=None,
	)


def database_state(db_name, db_root_password):
	"""'absent', 'empty' or 'occupied' (a company, or anyone beyond Administrator and Guest).

	Asked as the database's root, never through a site's own sign-in: a half-made site's settings
	can hold a password the database never took, and "access denied" must not read as "empty".
	Anything that goes wrong raises. The caller reads that as "cannot tell" and removes nothing."""
	import frappe

	if not DB_NAME.fullmatch(db_name or ""):
		raise ValueError("That is not the name of a database this tool makes.")
	frappe.init(site="")
	root = None
	try:
		root = _root(db_root_password)
		if db_name not in {row[0] for row in root.sql("show databases")}:
			return "absent"
		tables = {
			row[0] for row in root.sql("select table_name from information_schema.tables where table_schema = %s", (db_name,))
		}
		if "tabCompany" in tables and root.sql(f"select count(*) from `{db_name}`.`tabCompany`")[0][0]:
			return "occupied"
		if "tabUser" in tables and root.sql(f"select count(*) from `{db_name}`.`tabUser`")[0][0] > 2:
			return "occupied"
		return "empty"
	finally:
		if root:
			root.close()
		frappe.destroy()


def drop_database(db_name, db_root_password):
	"""Drop a database and its user. Only ever called by drop_empty_site, after it has been told
	as root that the database is this site's own and has no business in it."""
	import frappe
	from frappe.database.db_manager import DbManager

	if not DB_NAME.fullmatch(db_name or ""):
		raise ValueError("That is not the name of a database this tool makes.")
	frappe.init(site="")
	root = None
	try:
		root = _root(db_root_password)
		manager = DbManager(root)
		manager.drop_database(db_name)
		manager.delete_user(db_name, host="%")
		manager.delete_user(db_name)
	finally:
		if root:
			root.close()
		frappe.destroy()


def set_aside(site):
	"""Move a site's folder to archived/sites, as Frappe's own drop-site does. Nothing is deleted."""
	aside = os.path.join("..", "archived", "sites")
	os.makedirs(aside, exist_ok=True)
	shutil.move(site, os.path.join(aside, f"{site}-half-{time.strftime('%Y%m%d%H%M%S')}"))


def check_free(site, db_root_password):
	"""May a new site be made at this address? Asked before anything is marked or made.

	Frappe names a site's database after the folder it is made in. A site that was moved keeps
	its old database, so an address can look free (no folder) while the database a new site there
	would be given is another site's, in use. Making the site would then fail part way, and
	clearing the half-made site away must never reach that database. So all three are refused
	here: a folder, a database of that name, another site whose settings name it."""
	if os.path.lexists(site):
		raise RuntimeError(f"{site} is already on this server. Nothing was changed.")
	db_name = path_db_name(site)
	other = named_elsewhere(site, db_name)
	if other:
		raise RuntimeError(f"The database a site at {site} would be given belongs to {other}. Nothing was changed.")
	if database_state(db_name, db_root_password) != "absent":
		raise RuntimeError(
			f"A database for {site} is already on this server, left from a site that was moved or removed. "
			"It has to be dealt with there by hand. Nothing was changed."
		)
	return {"site": site, "free": True}


def drop_empty_site(site, db_root_password):
	"""Clear away a site that was left half made, or made and never set up.

	Its database is dropped only when all of this is known, and known as the database's root:
	  - the site is not the platform's own;
	  - the database is the one Frappe makes for a site at this very path (so one this tool's
	    new_site made, after check_free found no such database), and no other site names it;
	  - it holds no company and nobody but Administrator and Guest.
	Where any of it cannot be told (a settings file that will not read, a database that will not
	answer), nothing is dropped and nothing is moved. A site with a business in it is only ever
	removed by hand, after a backup. The folder is set aside under archived/sites, not deleted."""
	if not os.path.isdir(site):
		return {"site": site, "dropped": False}
	lock = _making_lock()
	if not lock:
		raise RuntimeError("This site is still being made. It is left alone until that has stopped.")
	try:
		try:
			config = site_settings(site)
			if str(config.get("primeos_platform") or "0").strip() not in ("0", ""):
				raise Refusal(f"{site} is the platform's own site. It was not removed.")
			db_name = config.get("db_name") or path_db_name(site)
			if db_name != path_db_name(site):
				raise Refusal(f"{site} keeps its data in a database that was not made for a site at this address. It was not removed.")
			other = named_elsewhere(site, db_name)
			if other:
				raise Refusal(f"{site} and {other} name the same database. Nothing was removed.")
			state = database_state(db_name, db_root_password)
		except Refusal:
			raise
		except Exception as error:
			raise RuntimeError(f"Could not tell whether {site} is empty ({_plain(error)[:300]}). It was not removed.") from None
		if state == "occupied":
			raise Refusal(f"{site} has a business in it. It was not removed.")
		if state == "empty":
			drop_database(db_name, db_root_password)
		set_aside(site)
	finally:
		lock.close()
	return {"site": site, "dropped": not os.path.isdir(site), "database": state}


SERVER_JOBS = {"busy": busy, "check_free": check_free, "new_site": new_site, "drop_empty_site": drop_empty_site}


def _plain(error):
	text = re.sub(r"<[^>]+>", " ", str(error) or type(error).__name__)
	return re.sub(r"\s+", " ", text).strip()[:900]


def main(argv):
	out = {"ok": False, "error": "usage: run_job <job> <site>"}
	if len(argv) == 2:
		name, site = argv
		try:
			if not SITE.fullmatch(site):
				raise ValueError("That is not a site's address.")
			payload = json.loads(sys.stdin.read() or "{}")
			if name in SERVER_JOBS:
				result = SERVER_JOBS[name](site, **payload)
			elif name in SITE_JOBS:
				result = on_site(site, SITE_JOBS[name], payload)
			else:
				raise ValueError(f"{name} is not something this tool does.")
			out = {"ok": True, "result": result}
		except SystemExit as stop:
			# Frappe's own commands stop the program where they refuse; what they said is above
			out = {"ok": False, "error": f"The command stopped (code {stop.code})."}
		except Exception as error:
			out = {"ok": False, "error": _plain(error)}
	print("\n" + MARK + json.dumps(out, default=str), flush=True)
	return 0 if out["ok"] else 1


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
