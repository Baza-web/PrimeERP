#!/usr/bin/env python3
"""Does what the Platform console asks for. Run by root on the server, once a minute, by
primeos-tenants.timer; one run at a time.

It reads what is waiting from the platform site, does it with the server's own tools, and writes
the outcome back. The web application never runs a command and never holds the database root
password: that is the reason this is separate.

    create    a new site with its own database, the business's company and its owners
    address   once the address points here: the web server's entry, then a check that it answers
    owners    owners added later, or a fresh set-password link
    suspend   the site answers "under maintenance"; nothing is deleted
    resume    the reverse

Beside those, once an hour it asks each running business how many people it has (stats), and
once a night, or when the console's "Check now" is pressed, it has the business's records and
flows checked (checks). What that finds goes to the platform's site only.

By hand, to make one empty site (what tenant_new.sh runs):
    tenant_provision.py new-site <site>

Three rules it keeps:
  - Nothing secret goes on a command line or into a log. A site is asked through
    primeos.saas_platform.run_job, which takes its payload (and, for a new site, the database
    root password and the new Administrator password) on standard input.
  - It never removes a site it did not itself start making for this very request. A marker in
    /opt/primeos/tenants says so: <site>.making while the site is being made, <site>.ready once
    it is whole, each holding the request it was made for. A site with no marker is someone's.
  - It never removes a site with a business in it. Only a half-made one, or one made and never
    set up, is cleared away; its folder is set aside under archived/sites, not deleted.
  - It never drops a database it cannot prove is the half-made site's own and empty. Before a
    site is made, run_job's check_free refuses an address whose folder, or whose database (Frappe
    names it after the folder's path), is already on the server. Clearing a half-made site asks
    the database's root what is in it, and "could not tell" removes nothing.
  - A web server entry it adds is tagged "# primeos <site>". An address the web server already
    serves without that tag belongs to something else on this server and is refused.

Settings: /opt/primeos/platform.json
    {"platform_site": "platform.example.com", "server_ip": "203.0.113.5", "upstream": "127.0.0.1:8070"}
"""

import fcntl
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

ROOT = "/opt/primeos"
CADDYFILE = "/etc/caddy/Caddyfile"
SITE = re.compile(r"[a-z][a-z0-9-]{1,30}[a-z0-9](\.[a-z0-9-]+)+")
MARK = "PRIMEOS_JOB "
# run inside the bench: the job and the site are its only arguments
TOOL = 'cd sites && exec ../env/bin/python -m primeos.saas_platform.run_job "$@"'
# what the console must still want for a suspend or a resume to go ahead
WANTED = {"suspend": "Suspended", "resume": "Live"}
# how long a check of one business may take
CHECK_SECONDS = 300
KINDS = {"create": "set it up", "address": "set its address up", "owners": "add the owners", "plan": "set its plan", "suspend": "suspend it", "resume": "bring it back"}


class NotNow(Exception):
	"""The server cannot be asked right now, or is busy. Nothing is changed and nothing is marked
	as failed: the next run tries again."""


class Refused(Exception):
	"""What was asked for would touch something that is not this request's to touch."""


def log(*parts):
	print(time.strftime("%Y-%m-%d %H:%M:%S"), *parts, flush=True)


def dc():
	return ["docker", "compose", "-f", f"{ROOT}/docker-compose.yml", "exec", "-T", "backend"]


def run(cmd, timeout=900, what="A step", stdin=None):
	try:
		return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, input=stdin)
	except subprocess.TimeoutExpired:
		# said in our own words: the error's own text is the whole command
		raise RuntimeError(f"{what} took longer than {timeout // 60} minutes and was stopped.") from None


def tail(text, lines=3):
	kept = [line.strip() for line in (text or "").strip().splitlines() if line.strip() and not line.startswith(MARK)]
	return " | ".join(kept[-lines:])[:600]


def answer(stdout):
	"""What run_job said: the last line it marked. None when it said nothing we can read."""
	for line in reversed((stdout or "").splitlines()):
		if line.startswith(MARK):
			try:
				return json.loads(line[len(MARK):])
			except ValueError:
				return None
	return None


def tool(job, site, payload=None, timeout=900):
	"""Ask a site for something, or have a site made or cleared away, and hand back the answer."""
	done = run(dc() + ["bash", "-c", TOOL, "run_job", job, site], timeout, f"{job} on {site}", json.dumps(payload or {}))
	out = answer(done.stdout)
	if out and out.get("ok"):
		return out.get("result")
	# everything it printed goes in the log; the console gets one plain line
	for name, text in (("output", done.stdout), ("errors", done.stderr)):
		if (text or "").strip():
			log(f"{job} on {site}, {name}:\n" + "\n".join(line for line in text.strip().splitlines() if not line.startswith(MARK))[-6000:])
	said = (out or {}).get("error") or "It gave no answer."
	more = tail(done.stdout) or tail(done.stderr)
	raise RuntimeError(f"{said} {more}".strip()[:800])


def site_state(site):
	"""'present' or 'absent'. A server that cannot say is neither: NotNow."""
	done = run(dc() + ["sh", "-c", 'test -d "sites/$0" && echo PRESENT || echo ABSENT', site], 60, "Checking for the site")
	word = (done.stdout or "").strip()
	if done.returncode or word not in ("PRESENT", "ABSENT"):
		raise NotNow("The server could not say whether the site exists.")
	return word.lower()


def marker(site, kind):
	path = f"{ROOT}/tenants/{site}.{kind}"
	if not os.path.exists(path):
		return None
	with open(path) as f:
		return f.read().strip()


def set_marker(site, kind, value):
	with open(f"{ROOT}/tenants/{site}.{kind}", "w") as f:
		f.write(value + "\n")


def clear_marker(site, kind):
	path = f"{ROOT}/tenants/{site}.{kind}"
	if os.path.exists(path):
		os.remove(path)


def next_step(state, making, ready, request):
	"""What making a site for `request` has to do, given what is on the server.

	make     nothing is there: make it
	setup    it was made whole for this request: go on from there
	remake   this request's own making was cut off: clear the half-made site away, make it again
	Anything else on the server under that address is not this request's, and is left alone."""
	if state == "absent":
		return "make"
	if ready is not None:
		if ready == request:
			return "setup"
		raise Refused(
			"A site with this address is left on the server from an earlier request. "
			"It has to be removed there by hand before the address can be used again. Nothing was changed."
		)
	if making is not None and making == request:
		return "remake"
	raise Refused("A site with this address is already on the server and was not made for this request. Nothing was changed.")


def has_entry(text, site):
	"""Does the web server's file already serve this address (alone or among others)?"""
	return bool(re.search(rf"^[^#\n]*(?<![\w.-]){re.escape(site)}(?![\w.-])[^\n]*\{{", text, re.M))


def tag(site):
	return f"# primeos {site}"


def is_ours(text, site):
	"""Was this address's entry added by this tool: its tag, on the line above the entry?"""
	return bool(re.search(rf"^{re.escape(tag(site))}[ \t]*\n{re.escape(site)} \{{", text, re.M))


def entry(site, upstream):
	return (
		f"\n{tag(site)}\n{site} {{\n    encode gzip\n    request_body {{\n        max_size 200MB\n    }}\n"
		f"    reverse_proxy {upstream}\n}}\n"
	)


def web_text():
	if not os.path.exists(CADDYFILE):
		return ""
	with open(CADDYFILE) as f:
		return f.read()


def served_by_something_else(site):
	return has_entry(web_text(), site) and not is_ours(web_text(), site)


def pong(body):
	"""Is this what a PRIME OS site answers to /api/method/ping, and not some other application?"""
	try:
		return json.loads(body).get("message") == "pong"
	except (ValueError, AttributeError):
		return False


def added(owners):
	"""The owners a site did add, as the platform is told of them."""
	return [{"email": o["email"], "link": o.get("link")} for o in owners or [] if not o.get("error")]


def not_added(owners):
	"""A sentence about the owners a site could not add; empty when it added them all."""
	failed = [f"{o['email']} ({str(o['error'])[:120]})" for o in owners or [] if o.get("error")]
	return (" Could not add: " + "; ".join(failed) + ".")[:600] if failed else ""


def db_root_password():
	with open(f"{ROOT}/primeos.env") as f:
		for line in f:
			if line.startswith("DB_PASSWORD="):
				return line.split("=", 1)[1].strip()
	raise RuntimeError("The database password is not in the server's settings.")


def admin_password(site):
	"""The new site's own Administrator password, kept in a file only root can read."""
	path = f"{ROOT}/tenants/{site}.admin"
	kept = ""
	if os.path.exists(path):
		with open(path) as f:
			kept = f.read().strip()
	if not kept:
		# none yet, or a run that died left the file empty
		kept = secrets.token_urlsafe(18)
		with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
			f.write(kept + "\n")
		os.chmod(path, 0o600)
	return kept


class Provisioner:
	def __init__(self, conf):
		self.platform = conf.get("platform_site") or ""
		self.ip = conf.get("server_ip") or ""
		self.upstream = conf.get("upstream", "127.0.0.1:8070")
		self.default_site = conf.get("default_site") or ""
		# the request each site's job was read for: every report says which one it speaks of
		self.requests = {}

	def report(self, site, **kw):
		"""Write back what was done, for the request this run read. The platform answers `gone`
		when that request has been withdrawn, or withdrawn and asked for again, in the meantime."""
		if self.requests.get(site):
			kw["request_id"] = self.requests[site]
		return tool("report", self.platform, {"site": site, **kw}) or {}

	def still_asked(self, site):
		"""Before a job is started: is its request still there, and what is wanted of it now?
		A platform that cannot say is "not now", never a failure of the job."""
		try:
			return self.report(site)
		except Exception as e:
			raise NotNow(f"The platform's site did not answer: {e}") from None

	def tell(self, site, **kw):
		"""Report, where a failure to report must not stop the run (the request may have been
		withdrawn, or the platform's site may be restarting)."""
		try:
			return self.report(site, **kw)
		except Exception as e:
			log("could not report on", site + ":", e)
			return {}

	# ---- a site ----
	def clear_half_made(self, site):
		if tool("busy", site, timeout=60).get("busy"):
			raise NotNow(f"{site} is still being made by an earlier run.")
		tool("drop_empty_site", site, {"db_root_password": db_root_password()}, timeout=1800)
		if site_state(site) != "absent":
			raise RuntimeError("The half-made site could not be cleared away.")
		clear_marker(site, "making")
		log("half-made site cleared away:", site)

	def make_site(self, site, request):
		"""Make the site whole, or find it already made for this request. Never touches a site
		that is not this request's."""
		if not SITE.fullmatch(site) or site == self.platform:
			raise Refused("That address cannot be used for a business.")
		step = next_step(site_state(site), marker(site, "making"), marker(site, "ready"), request)
		if step == "remake":
			self.clear_half_made(site)
			step = "make"
		if step == "make":
			if served_by_something_else(site):
				raise Refused("The web server on this machine already serves that address for something else. Nothing was changed.")
			# the address and the database a site there would be given are free: only then is
			# anything marked as this request's
			tool("check_free", site, {"db_root_password": db_root_password()}, timeout=300)
			clear_marker(site, "ready")
			clear_marker(site, "routed")
			secret = {"db_root_password": db_root_password(), "admin_password": admin_password(site)}
			set_marker(site, "making", request)
			try:
				tool("new_site", site, secret, timeout=3600)
			except Exception as e:
				# start clean next time, if what is left can be cleared now
				try:
					if site_state(site) == "present":
						self.clear_half_made(site)
					else:
						clear_marker(site, "making")
				except Exception as left:
					log("left half made:", site, left)
					raise RuntimeError(f"The site could not be made: {e} A half-made site is left on the server; trying again clears it first.") from None
				raise RuntimeError(f"The site could not be made: {e}") from None
			set_marker(site, "ready", request)
			clear_marker(site, "making")
			log("site made:", site)
		for words in (["set-config", "host_name", f"https://{site}"], ["enable-scheduler"]):
			done = run(dc() + ["bench", "--site", site, *words], what="Finishing the site")
			if done.returncode:
				raise RuntimeError("The site is made but could not be finished: " + tail(done.stderr or done.stdout))
		if self.default_site:
			run(dc() + ["bench", "use", self.default_site])

	# ---- create ----
	def create(self, job):
		site = job["site"]
		if self.report(site, status="Setting up", note="Making the site and its database. This takes about 10 minutes.").get("gone"):
			log("withdrawn before it was started:", site)
			return
		self.make_site(site, job.get("request_id") or "")
		self.report(site, site_made=True, note="The site is made. Setting up the company and its owners.")
		out = tool("setup", site, {"company": job["company"], "abbr": job["abbr"], "owners": job["owners"],
			"country": job.get("country"), "currency": job.get("currency")})
		self.report(
			site, status="Waiting for address",
			note=f"The site is made. Waiting for {site} to point to this server." + not_added(out["owners"]),
			owners=added(out["owners"]),
		)
		# The business is set up whatever happens next: a web server that will not take the
		# address is a note on a waiting business, not a failed one.
		try:
			self.address(job)
		except Exception as e:
			log("failed: address", site, e)
			self.tell(site, note=f"The site is made, but its address could not be set up: {str(e)[:700]}")

	# ---- address ----
	def address(self, job):
		site = job["site"]
		try:
			ips = {info[4][0] for info in socket.getaddrinfo(site, 443, socket.AF_INET)}
		except OSError:
			ips = set()
		if self.ip not in ips:
			note = f"Waiting for {site} to point to this server ({self.ip})."
			if job.get("note") != note:
				self.report(site, note=note)
			return
		self.web_entry(site)
		for _ in range(8):
			try:
				with urllib.request.urlopen(f"https://{site}/api/method/ping", timeout=10) as reply:
					if reply.status == 200 and pong(reply.read(2000)):
						self.report(site, status="Live", note="")
						return
			except Exception:
				pass
			time.sleep(6)
		note = "The address points here. Waiting for its security certificate."
		if job.get("note") != note:
			self.report(site, note=note)

	def web_entry(self, site):
		"""The web server's entry for this address, added once and loaded. <site>.routed says the
		web server has taken it; without that it is loaded again (a run that died after writing
		the entry never loaded it)."""
		text = web_text()
		if has_entry(text, site):
			if not is_ours(text, site):
				raise Refused("The web server already serves this address for something else. Its entry was left as it is.")
			if marker(site, "routed") is None:
				self.load_web_server(None)
				set_marker(site, "routed", "1")
			return
		backup = f"{CADDYFILE}.bak-{time.strftime('%Y%m%d%H%M%S')}"
		shutil.copy2(CADDYFILE, backup)
		with open(CADDYFILE, "a") as f:
			f.write(entry(site, self.upstream))
		self.load_web_server(backup)
		set_marker(site, "routed", "1")
		log("web entry added for", site)

	def load_web_server(self, backup):
		"""Check the web server's file and load it. Where it is refused, or will not load, the
		file from before this run's change is put back, so nothing half-taken is left."""
		try:
			check = run(["caddy", "validate", "--config", CADDYFILE, "--adapter", "caddyfile"], what="Checking the web server's settings")
			refused = tail(check.stderr or check.stdout) if check.returncode else ""
		except Exception as e:  # caddy is not where we look for it, or it hung
			refused = str(e)
		if refused:
			if backup:
				shutil.copy2(backup, CADDYFILE)
			raise RuntimeError("The web server's settings were refused" + (" and put back: " if backup else ": ") + refused)
		loaded = run(["systemctl", "reload", "caddy"], what="Reloading the web server")
		if loaded.returncode:
			if backup:
				shutil.copy2(backup, CADDYFILE)
			raise RuntimeError("The web server did not load the new address" + (", which was taken out again: " if backup else ": ") + tail(loaded.stderr))

	# ---- the rest ----
	def owners(self, job):
		out = tool("owner_links", job["site"], {"owners": job["owners"]})
		kw = {"owners": added(out)} if added(out) else {}
		# said once, not every minute, while an owner the site will not take is still waiting
		note = not_added(out).strip()
		if note and job.get("note") != note:
			kw["note"] = note
		if kw:
			self.report(job["site"], **kw)

	def plan(self, job):
		"""The plan chosen in the console, written in the business's own settings file."""
		tool("set_plan", job["site"], {"plan": job.get("plan") or ""})
		said = {"note": ""} if (job.get("note") or "").startswith("Could not set its plan") else {}
		self.report(job["site"], plan_on_site=job.get("plan") or "", **said)

	def maintenance(self, site, word):
		done = run(dc() + ["bench", "--site", site, "set-maintenance-mode", word], what="Changing the site's maintenance mode")
		if done.returncode:
			log("maintenance mode", word, site + ":\n" + (done.stderr or done.stdout)[-4000:])
			raise RuntimeError(tail(done.stderr or done.stdout))

	def suspend(self, job):
		self.maintenance(job["site"], "on")
		try:
			self.report(job["site"], status="Suspended", note="")
		except Exception:
			# Not written down, so the console still says Live: the site must not stay shut under
			# that. If it is still to be suspended, the next run does both again.
			self.maintenance(job["site"], "off")
			raise

	def resume(self, job):
		self.maintenance(job["site"], "off")
		self.report(job["site"], status="Live", note="")

	def made_for(self, site):
		"""After a failure: is a site this very request made (whole or half) on the server?
		False where that cannot be told."""
		try:
			mine = self.requests.get(site) in (marker(site, "making"), marker(site, "ready"))
			return bool(self.requests.get(site)) and mine and site_state(site) == "present"
		except Exception:
			return False

	def stats(self):
		"""Once an hour: how many people each business has, when one last signed in, and which
		owners have used their set-password link."""
		stamp = f"{ROOT}/tenants/.stats"
		if os.path.exists(stamp) and time.time() - os.path.getmtime(stamp) < 3600:
			return
		for row in tool("live_sites", self.platform) or []:
			site = row.get("site") or ""
			if not SITE.fullmatch(site) or site == self.platform:
				continue
			try:
				self.requests[site] = row.get("request_id") or ""
				s = tool("site_stats", site, {"owners": row.get("owners") or []})
				self.report(site, users=s["users"], last_seen=s["last_seen"], link_used=s["link_used"])
			except Exception as e:
				log("stats failed for", site, e)
		open(stamp, "w").close()

	def checks(self):
		"""Check one business, where the platform says one is due: at most one a run, so nothing
		else waits long behind it. It is done on the business's own site, which keeps nothing of
		it (primeos/system_check rolls everything back), and what it found is handed to the
		platform's site. It keeps to CHECK_SECONDS by itself in there: stopping it only out here
		would leave it going on inside."""
		due = tool("next_check", self.platform, timeout=120)
		if not due:
			return
		site = due.get("site") or ""
		if not SITE.fullmatch(site) or site == self.platform:
			log("refused: check", site)
			return
		told = {"site": site, "request_id": due.get("request_id") or "", "by_hand": due.get("by_hand") or 0}
		try:
			told["result"] = tool("system_check", site, {"time_limit": CHECK_SECONDS}, timeout=CHECK_SECONDS + 300)
			log("checked", site)
		except Exception as e:
			log("check failed:", site, e)
			told["problem"] = str(e)[:500]
		tool("report_checks", self.platform, told, timeout=120)

	def work(self):
		making = False
		for job in tool("pending", self.platform) or []:
			site, kind = job.get("site") or "", job.get("kind")
			if not SITE.fullmatch(site) or site == self.platform or kind not in KINDS:
				log("refused:", kind, site)
				continue
			if kind == "create":
				# one new site a run: the next request waits a minute, not behind a time limit
				if making:
					continue
				making = True
			log(kind, site)
			self.requests[site] = job.get("request_id") or ""
			try:
				# The list was read when the run started, and a new site takes minutes: the
				# request may have been withdrawn, asked for again, or changed its mind since.
				now = self.still_asked(site)
				if now.get("gone"):
					log("withdrawn or replaced meanwhile:", kind, site)
					continue
				if kind in WANTED and now.get("wanted") != WANTED[kind]:
					log("no longer wanted:", kind, site)
					continue
				getattr(self, kind)(job)
			except NotNow as e:
				log("not now:", kind, site, e)
			except Exception as e:
				log("failed:", kind, site, e)
				# a business that is already running stays as it is; only a setting up is marked failed
				if kind == "create":
					# a site this request made, whole or half, is said to be there: withdrawing
					# the request then says so, and the address is not offered as free
					made = {"site_made": True} if self.made_for(site) else {}
					self.tell(site, status="Failed", note=str(e)[:900], **made)
				else:
					self.tell(site, note=f"Could not {KINDS[kind]}: {str(e)[:800]}")
		self.stats()
		try:
			self.checks()
		except Exception as e:
			# the businesses' own work above is done; a check is tried again another night
			log("not checked:", e)


def settings():
	path = f"{ROOT}/platform.json"
	if not os.path.exists(path):
		return {}
	with open(path) as f:
		return json.load(f)


def main(argv=None):
	argv = sys.argv[1:] if argv is None else argv
	os.makedirs(f"{ROOT}/tenants", exist_ok=True)
	lock = open(f"{ROOT}/tenants/.lock", "w")
	if argv[:1] == ["new-site"] and len(argv) == 2:
		# by hand: wait for a run in progress, then make the one site
		fcntl.flock(lock, fcntl.LOCK_EX)
		try:
			Provisioner(settings()).make_site(argv[1], "by-hand")
		except (Refused, NotNow, RuntimeError) as e:
			# said plainly: a refusal is an answer, not a fault to trace
			print("TENANT_SITE_NOT_MADE:", e)
			return 1
		print("TENANT_SITE_DONE")
		return 0
	if argv:
		print("usage: tenant_provision.py [new-site <site>]")
		return 2
	try:
		fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
	except OSError:
		return 0
	conf = settings()
	if not conf.get("platform_site") or not conf.get("server_ip"):
		log("nothing done: platform.json does not name the platform's site and this server's address")
		return 1
	try:
		Provisioner(conf).work()
	except NotNow as e:
		log("not now:", e)
	except Exception as e:
		log("the run stopped:", e)
		return 1
	return 0


if __name__ == "__main__":
	sys.exit(main())
