"""The server's provisioner (infra/server/tenant_provision.py): what it decides, read without a
server. Its commands are stood in for here; nothing is run and no site is touched."""

import contextlib
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

HERE = os.path.dirname(os.path.realpath(__file__))
SCRIPT = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "infra", "server", "tenant_provision.py"))
SITE = "acme.tenants.example.test"
PLATFORM = "platform.tenants.example.test"


def load():
	spec = importlib.util.spec_from_file_location("tenant_provision", SCRIPT)
	module = importlib.util.module_from_spec(spec)
	spec.loader.exec_module(module)
	return module


def done(stdout="", code=0, stderr=""):
	return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=code)


def said(result=None, error=None):
	out = {"ok": False, "error": error} if error else {"ok": True, "result": result}
	return done("some chatter\n\nPRIMEOS_JOB " + json.dumps(out) + "\n", 1 if error else 0)


class Server:
	"""Stands in for the server: which sites exist, and what each tool call answers."""

	def __init__(self, tp, sites=()):
		self.tp = tp
		self.sites = set(sites)
		self.calls = []  # (job or command, site, payload)
		self.reports = []
		self.fail = {}  # job -> error text
		self.exec_fails = False
		self.busy = False
		self.wanted = {}  # site -> what the console wants of it now
		self.gone = set()  # sites whose request was withdrawn or replaced

	def run(self, cmd, timeout=900, what="A step", stdin=None):
		if "sh" in cmd and "-c" in cmd and "test -d" in cmd[cmd.index("-c") + 1]:
			if self.exec_fails:
				return done("", 1, "service backend is not running")
			return done("PRESENT\n" if cmd[-1] in self.sites else "ABSENT\n")
		if "run_job" in cmd:
			job, site = cmd[-2], cmd[-1]
			payload = json.loads(stdin or "{}")
			self.calls.append((job, site, payload))
			if job in self.fail:
				return said(error=self.fail[job])
			if job == "busy":
				return said({"busy": self.busy})
			if job == "new_site":
				self.sites.add(site)
				return said({"site": site})
			if job == "drop_empty_site":
				self.sites.discard(site)
				return said({"site": site, "dropped": True})
			if job == "report":
				if payload["site"] in self.gone:
					return said({"site": payload["site"], "gone": True})
				self.reports.append(payload)
				return said({"site": payload["site"], "status": payload.get("status"), "wanted": self.wanted.get(payload["site"])})
			if job == "setup":
				return said({"owners": [{"email": o["email"], "link": "https://x/update-password?key=k"} for o in payload["owners"]]})
			return said(None)
		self.calls.append((" ".join(cmd[-3:]), None, None))
		return done()


class TestProvisioner(TestCase):
	def setUp(self):
		if not os.path.exists(SCRIPT):
			self.skipTest("The server scripts are not part of this installation.")
		self.tp = load()
		self.dir = tempfile.TemporaryDirectory()
		self.addCleanup(self.dir.cleanup)
		self.tp.ROOT = self.dir.name
		self.tp.CADDYFILE = os.path.join(self.dir.name, "Caddyfile")
		os.makedirs(os.path.join(self.dir.name, "tenants"))
		with open(os.path.join(self.dir.name, "primeos.env"), "w") as f:
			f.write("OTHER=1\nDB_PASSWORD=db-root-secret\n")
		self.server = Server(self.tp)
		patcher = patch.object(self.tp, "run", self.server.run)
		patcher.start()
		self.addCleanup(patcher.stop)
		quiet = patch.object(self.tp, "log", lambda *a: None)
		quiet.start()
		self.addCleanup(quiet.stop)
		self.p = self.tp.Provisioner({"platform_site": PLATFORM, "server_ip": "203.0.113.5"})
		self.job = {
			"kind": "create", "site": SITE, "request_id": "req-1", "company": "Acme", "abbr": "AC",
			"owners": [{"email": "o@acme.test", "first_name": "O"}],
		}

	def marker(self, kind, site=SITE):
		return self.tp.marker(site, kind)

	def jobs(self):
		return [c[0] for c in self.server.calls if c[1]]

	def work(self, pending):
		"""One whole run, with these requests waiting."""
		real = self.tp.tool
		answer = lambda job, site, payload=None, timeout=900: pending if job == "pending" else real(job, site, payload, timeout)  # noqa: E731
		with patch.object(self.tp, "tool", answer), patch.object(self.p, "stats") as stats, \
				patch.object(self.p, "checks"):
			self.p.work()
		return stats

	# ---- reading what a site said ----
	def test_the_answer_is_the_last_marked_line_and_an_error_is_said_plainly(self):
		tp = self.tp
		self.assertEqual(tp.answer('noise\nPRIMEOS_JOB {"ok": true, "result": [1]}\n'), {"ok": True, "result": [1]})
		self.assertIsNone(tp.answer("Traceback (most recent call last):\n  boom\n"))
		self.assertIsNone(tp.answer("PRIMEOS_JOB not json"))
		self.server.fail["setup"] = "This site already belongs to another company."
		with self.assertRaises(RuntimeError) as failed:
			tp.tool("setup", SITE, {})
		self.assertIn("already belongs to another company", str(failed.exception))
		self.assertNotIn("NameError", str(failed.exception))

	def test_nothing_secret_is_on_a_command_line_and_a_time_limit_does_not_quote_one(self):
		lines = []
		real = self.server.run

		def watch(cmd, timeout=900, what="A step", stdin=None):
			lines.append(" ".join(cmd))
			return real(cmd, timeout, what, stdin)

		with patch.object(self.tp, "run", watch), patch.object(self.p, "address"):
			self.p.create(self.job)
		admin = open(os.path.join(self.dir.name, "tenants", SITE + ".admin")).read().strip()
		new_site = next(c for c in self.server.calls if c[0] == "new_site")
		# the two passwords went in on standard input
		self.assertEqual(new_site[2], {"db_root_password": "db-root-secret", "admin_password": admin})
		for line in lines:
			for secret in ("db-root-secret", admin, "update-password", "o@acme.test"):
				self.assertNotIn(secret, line)

		# the real `run`: when a command overruns, the error names the step, never the command
		patch.stopall()

		def overrun(cmd, **kw):
			raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))

		with patch.object(subprocess, "run", overrun):
			with self.assertRaises(RuntimeError) as failed:
				self.tp.run(["docker", "x", "--password", "hunter2"], timeout=120, what="Making the site", stdin='{"p": "s3cret"}')
		self.assertEqual(str(failed.exception), "Making the site took longer than 2 minutes and was stopped.")
		self.assertTrue(failed.exception.__suppress_context__)

	# ---- which sites may be made, kept, cleared away ----
	def test_what_making_a_site_has_to_do(self):
		step = self.tp.next_step
		self.assertEqual(step("absent", None, None, "r1"), "make")
		self.assertEqual(step("absent", "old", "old", "r1"), "make")  # stale markers of a site long gone
		self.assertEqual(step("present", None, "r1", "r1"), "setup")
		self.assertEqual(step("present", "r1", None, "r1"), "remake")
		for making, ready in ((None, None), ("r0", None), (None, "r0"), ("r1", "r0"), (None, "by-hand")):
			self.assertRaises(self.tp.Refused, step, "present", making, ready, "r1")

	def test_a_new_business_is_made_set_up_and_left_waiting_for_its_address(self):
		with patch.object(self.p, "address") as address:
			self.p.create(self.job)
		# the address and its database are checked free before anything is marked or made
		self.assertEqual(self.jobs(), ["report", "check_free", "new_site", "report", "setup", "report"])
		self.assertEqual((self.marker("ready"), self.marker("making")), ("req-1", None))
		self.assertEqual(os.stat(os.path.join(self.dir.name, "tenants", SITE + ".admin")).st_mode & 0o777, 0o600)
		self.assertEqual(self.server.reports[1]["site_made"], True)
		last = self.server.reports[-1]
		self.assertEqual((last["status"], last["owners"][0]["link"][:8]), ("Waiting for address", "https://"))
		address.assert_called_once()

	def test_a_site_that_is_someone_elses_is_never_made_over_or_dropped(self):
		self.server.sites = {SITE}  # there already, and no marker says this request made it
		with self.assertRaises(self.tp.Refused):
			self.p.make_site(SITE, "req-1")
		self.assertEqual(self.jobs(), [])
		# through a whole run: marked failed, nothing made, nothing dropped
		self.work([self.job])
		self.assertNotIn("new_site", self.jobs())
		self.assertNotIn("drop_empty_site", self.jobs())
		self.assertEqual(self.server.reports[-1]["status"], "Failed")
		self.assertIn("not made for this request", self.server.reports[-1]["note"])
		self.assertNotIn("site_made", self.server.reports[-1])  # the site there is not this request's
		self.assertIn(SITE, self.server.sites)
		# the platform's own site, or something that is not an address
		for site in (PLATFORM, "x", "a b.example.com", "acme.example.com\n"):
			self.assertRaises(self.tp.Refused, self.p.make_site, site, "req-1")

	def test_a_server_that_cannot_answer_is_not_read_as_no_site(self):
		self.server.sites = {SITE}
		self.server.exec_fails = True  # the backend is being restarted by a release
		self.assertRaises(self.tp.NotNow, self.tp.site_state, SITE)
		self.assertRaises(self.tp.NotNow, self.p.make_site, SITE, "req-1")
		self.assertEqual(self.jobs(), [])
		self.assertIsNone(self.marker("making"))

	def test_a_half_made_site_of_this_request_is_cleared_and_made_again(self):
		self.server.sites = {SITE}
		self.tp.set_marker(SITE, "making", "req-1")
		self.server.busy = True  # the cut-off making is still going on inside
		self.assertRaises(self.tp.NotNow, self.p.make_site, SITE, "req-1")
		self.assertNotIn("drop_empty_site", self.jobs())
		self.server.busy = False
		self.p.make_site(SITE, "req-1")
		self.assertEqual([j for j in self.jobs() if j != "busy"], ["drop_empty_site", "check_free", "new_site"])
		self.assertEqual((self.marker("ready"), self.marker("making")), ("req-1", None))
		# the same address asked for again later is another request: the made site is not its
		self.assertRaises(self.tp.Refused, self.p.make_site, SITE, "req-2")

	def test_a_failed_making_clears_up_after_itself_or_says_what_is_left(self):
		real = self.server.run

		def half(cmd, timeout=900, what="A step", stdin=None):
			if "run_job" in cmd and cmd[-2] == "new_site":
				self.server.sites.add(SITE)  # the folder is there, the install died
				self.server.calls.append(("new_site", SITE, {}))
				return said(error="Access denied")
			return real(cmd, timeout, what, stdin)

		with patch.object(self.tp, "run", half):
			with self.assertRaises(RuntimeError) as failed:
				self.p.make_site(SITE, "req-1")
			self.assertIn("Access denied", str(failed.exception))
			self.assertNotIn(SITE, self.server.sites)
			self.assertEqual((self.marker("making"), self.marker("ready")), (None, None))
			# where it cannot be cleared now, the marker stays so the next try clears it first
			self.server.fail["drop_empty_site"] = "has a business in it"
			with self.assertRaises(RuntimeError) as failed:
				self.p.make_site(SITE, "req-1")
			self.assertIn("half-made site is left", str(failed.exception))
			self.assertEqual(self.marker("making"), "req-1")
			self.assertIn(SITE, self.server.sites)

	def test_a_setup_that_fails_after_the_site_is_made_says_the_site_exists(self):
		self.server.fail["setup"] = "This site already belongs to another company."
		self.work([self.job, {**self.job, "site": "second.tenants.example.test", "request_id": "req-9"}])
		mine = [r for r in self.server.reports if r["site"] == SITE]
		self.assertTrue(any(r.get("site_made") for r in mine))
		self.assertEqual((mine[-1]["status"], mine[-1]["note"][:44]), ("Failed", "This site already belongs to another company"))
		self.assertTrue(mine[-1]["site_made"])
		# every report says which request it speaks of
		self.assertEqual({r.get("request_id") for r in mine}, {"req-1"})
		# one new site a run: the second request waits for the next
		self.assertEqual([c[1] for c in self.server.calls if c[0] == "new_site"], [SITE])

	def test_an_address_that_will_not_set_up_does_not_fail_a_made_business(self):
		with patch.object(self.p, "address", side_effect=RuntimeError("The web server's settings were refused and put back: bad")):
			self.p.create(self.job)
		statuses = [r.get("status") for r in self.server.reports if r.get("status")]
		self.assertEqual(statuses, ["Setting up", "Waiting for address"])
		self.assertIn("address could not be set up", self.server.reports[-1]["note"])

	def test_a_request_withdrawn_meanwhile_stops_quietly_and_a_lost_report_does_not_stop_the_run(self):
		real = self.server.run

		def gone(cmd, timeout=900, what="A step", stdin=None):
			if "run_job" in cmd and cmd[-2] == "report":
				return said({"site": SITE, "gone": True})
			return real(cmd, timeout, what, stdin)

		with patch.object(self.tp, "run", gone):
			self.p.create(self.job)
		self.assertNotIn("new_site", self.jobs())
		# the platform's site is restarting: nothing can be asked, so nothing is done and nothing
		# is marked as failed; the run still reaches the end
		self.server.fail["report"] = "Service Unavailable"
		self.server.calls.clear()
		stats = self.work([self.job, {"kind": "suspend", "site": "second.tenants.example.test"}, {"kind": "rm -rf", "site": SITE}])
		stats.assert_called_once()
		# one question each for the two real jobs, both unanswered; the unknown job ran nothing
		self.assertEqual([c[0] for c in self.server.calls], ["report"] * 2)
		self.assertEqual(self.server.reports, [])

	def test_a_job_is_done_only_if_it_is_still_asked_for_when_its_turn_comes(self):
		other = "second.tenants.example.test"
		commands = lambda: [c[0] for c in self.server.calls if not c[1]]  # noqa: E731
		# suspended in the list this run read, brought back by the admin while a site was being made
		self.server.wanted[other] = "Live"
		self.work([{"kind": "suspend", "site": other, "request_id": "req-2"}])
		self.assertEqual(commands(), [])
		self.server.wanted[other] = "Suspended"
		self.work([{"kind": "suspend", "site": other, "request_id": "req-2"}])
		self.assertEqual(len(commands()), 1)
		self.assertEqual(self.server.reports[-1], {"site": other, "status": "Suspended", "note": "", "request_id": "req-2"})
		# withdrawn, or withdrawn and asked for again: the old job makes nothing
		self.server.gone.add(SITE)
		self.server.calls.clear()
		self.work([self.job])
		self.assertEqual(self.jobs(), ["report"])

	def test_a_suspension_that_could_not_be_written_down_opens_the_site_again(self):
		self.server.wanted[SITE] = "Suspended"
		real = self.p.report

		def lost(site, **kw):
			if kw.get("status") == "Suspended":
				raise RuntimeError("Service Unavailable")
			return real(site, **kw)

		with patch.object(self.p, "report", lost):
			self.work([{"kind": "suspend", "site": SITE, "request_id": "req-1"}])
		commands = [c[0] for c in self.server.calls if not c[1]]
		self.assertEqual([c.split()[-1] for c in commands], ["on", "off"])
		self.assertIn("Could not suspend it", self.server.reports[-1]["note"])

	def test_one_business_a_run_is_checked_and_what_it_found_goes_to_the_platform_only(self):
		answers = {
			"next_check": {"site": SITE, "request_id": "req-1", "by_hand": 1},
			"system_check": {"seconds": 9, "passed": 1, "failed": 0, "checks": [{"area": "Homes", "check": "x", "ok": True}]},
		}
		asked = []

		def tool(job, site, payload=None, timeout=900):
			asked.append((job, site, payload, timeout))
			if isinstance(answers.get(job), Exception):
				raise answers[job]
			return answers.get(job)

		with patch.object(self.tp, "tool", tool), patch.object(self.p, "stats"):
			self.p.work()
			self.assertEqual([(a[0], a[1]) for a in asked], [
				("pending", PLATFORM), ("next_check", PLATFORM), ("system_check", SITE), ("report_checks", PLATFORM),
			])
			# held to a time limit on the inside, and to a longer one out here
			self.assertEqual(asked[2][2], {"time_limit": self.tp.CHECK_SECONDS})
			self.assertGreater(asked[2][3], self.tp.CHECK_SECONDS)
			told = asked[3][2]
			self.assertEqual((told["site"], told["request_id"], told["by_hand"]), (SITE, "req-1", 1))
			self.assertEqual(told["result"], answers["system_check"])
			# a site that cannot be checked: the platform is told why, and the run goes on
			answers["system_check"] = RuntimeError("system_check took longer than 10 minutes and was stopped.")
			asked.clear()
			self.p.work()
			self.assertNotIn("result", asked[3][2])
			self.assertIn("longer than", asked[3][2]["problem"])
			# nothing due, a strange address, the platform itself, a platform that does not answer
			for due in (None, {"site": "../etc"}, {"site": PLATFORM}, RuntimeError("Service Unavailable")):
				answers["next_check"] = due
				asked.clear()
				self.p.work()
				self.assertEqual([a[0] for a in asked], ["pending", "next_check"])

	def test_an_address_whose_database_is_already_there_is_refused_before_anything_is_marked(self):
		self.server.fail["check_free"] = "A database for acme is already on this server"
		self.work([self.job])
		self.assertNotIn("new_site", self.jobs())
		self.assertNotIn("drop_empty_site", self.jobs())
		self.assertEqual((self.marker("making"), self.marker("ready")), (None, None))
		last = self.server.reports[-1]
		self.assertEqual(last["status"], "Failed")
		self.assertIn("already on this server", last["note"])
		self.assertNotIn("site_made", last)

	def test_a_half_made_site_left_behind_is_said_to_be_there(self):
		real = self.server.run

		def half(cmd, timeout=900, what="A step", stdin=None):
			if "run_job" in cmd and cmd[-2] == "new_site":
				self.server.sites.add(SITE)
				return said(error="Access denied")
			return real(cmd, timeout, what, stdin)

		self.server.fail["drop_empty_site"] = "Could not tell whether it is empty"
		with patch.object(self.tp, "run", half):
			self.work([self.job])
		last = self.server.reports[-1]
		self.assertEqual((last["status"], last.get("site_made")), ("Failed", True))
		self.assertEqual(self.marker("making"), "req-1")

	def test_one_owner_the_site_will_not_take_does_not_hold_up_the_rest(self):
		answer = [{"email": "a@acme.test", "link": "https://x/a"}, {"email": "bad@acme.test", "error": "Not a valid email"}]
		real = self.tp.tool
		stand_in = lambda job, site, payload=None, timeout=900: answer if job == "owner_links" else real(job, site, payload, timeout)  # noqa: E731
		with patch.object(self.tp, "tool", stand_in):
			self.p.owners({"site": SITE, "owners": [], "note": ""})
			said_ = self.server.reports[-1]
			self.assertEqual(said_["owners"], [{"email": "a@acme.test", "link": "https://x/a"}])
			self.assertEqual(said_["note"], "Could not add: bad@acme.test (Not a valid email).")
			# the next minute: the same owner still fails, and nothing new is written
			answer.pop(0)
			count = len(self.server.reports)
			self.p.owners({"site": SITE, "owners": [], "note": said_["note"]})
			self.assertEqual(len(self.server.reports), count)

	def test_a_plan_is_set_on_the_site_and_then_noted(self):
		self.work([{"site": SITE, "kind": "plan", "plan": "Tower", "request_id": "req-1"}])
		self.assertIn(("set_plan", SITE, {"plan": "Tower"}), self.server.calls)
		self.assertEqual(self.server.reports[-1]["plan_on_site"], "Tower")
		# the site did not take it: nothing is noted, so the next run tries again
		self.server.fail["set_plan"] = "no"
		self.work([{"site": SITE, "kind": "plan", "plan": "", "request_id": "req-1"}])
		self.assertNotIn("plan_on_site", self.server.reports[-1])

	def test_an_empty_password_file_left_by_a_crash_is_filled(self):
		path = os.path.join(self.dir.name, "tenants", SITE + ".admin")
		open(path, "w").close()
		first = self.tp.admin_password(SITE)
		self.assertGreater(len(first), 20)
		self.assertEqual(self.tp.admin_password(SITE), first)
		self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)

	def test_by_hand_a_refusal_is_a_plain_line_not_a_traceback(self):
		self.server.sites = {SITE}  # there already, with no marker
		out = io.StringIO()
		with contextlib.redirect_stdout(out):
			code = self.tp.main(["new-site", SITE])
		self.assertEqual(code, 1)
		self.assertIn("TENANT_SITE_NOT_MADE: A site with this address is already on the server", out.getvalue())
		self.assertNotIn("Traceback", out.getvalue())
		self.assertNotIn("new_site", self.jobs())

	# ---- the web server's entry ----
	def test_the_web_entry_is_added_once_and_an_address_inside_another_is_not_mistaken(self):
		tp = self.tp
		block = tp.entry(SITE, "127.0.0.1:8070")
		self.assertIn(f"{SITE} {{", block)
		self.assertIn("reverse_proxy 127.0.0.1:8070", block)
		self.assertTrue(tp.has_entry(block, SITE))
		self.assertTrue(tp.has_entry(f"other.example.com, {SITE} {{\n}}\n", SITE))
		self.assertTrue(tp.has_entry(f"https://{SITE} {{\n}}\n", SITE))
		for text in (f"x{SITE} {{\n}}", f"sub.{SITE} {{\n}}", f"{SITE}.au {{\n}}", f"# {SITE} {{\n", f"other.example.com {{\n  # for {SITE}\n}}"):
			self.assertFalse(tp.has_entry(text, SITE), text)

	def test_an_entry_is_ours_only_with_its_tag_and_another_applications_address_is_refused(self):
		tp = self.tp
		block = tp.entry(SITE, "127.0.0.1:8070")
		self.assertTrue(tp.is_ours(block, SITE))
		self.assertFalse(tp.is_ours(f"{SITE} {{\n}}\n", SITE))
		self.assertFalse(tp.is_ours(tp.entry("x" + SITE, "u"), SITE))
		# something else on this server already answers at the address
		with open(tp.CADDYFILE, "w") as f:
			f.write(f"trade.example.com, {SITE} {{\n    reverse_proxy 127.0.0.1:9000\n}}\n")
		before = open(tp.CADDYFILE).read()
		self.assertRaises(tp.Refused, self.p.web_entry, SITE)
		self.assertRaises(tp.Refused, self.p.make_site, SITE, "req-1")
		self.assertEqual(self.jobs(), [])
		self.assertEqual(open(tp.CADDYFILE).read(), before)
		# and only a PRIME OS site's own answer counts as "it is live"
		self.assertTrue(tp.pong(b'{"message":"pong"}'))
		for body in (b"<html>ok</html>", b'{"message":"hello"}', b"[]", b""):
			self.assertFalse(tp.pong(body))

	def test_a_web_server_that_will_not_load_the_entry_gets_its_file_back_and_is_tried_again(self):
		tp = self.tp
		with open(tp.CADDYFILE, "w") as f:
			f.write("trade.example.com {\n}\n")
		real = self.server.run
		reload_fails = [True]

		def web(cmd, timeout=900, what="A step", stdin=None):
			if cmd[:2] == ["systemctl", "reload"] and reload_fails[0]:
				return done("", 1, "Job for caddy.service failed")
			return real(cmd, timeout, what, stdin)

		with patch.object(tp, "run", web):
			self.assertRaises(RuntimeError, self.p.web_entry, SITE)
			self.assertEqual(open(tp.CADDYFILE).read(), "trade.example.com {\n}\n")
			self.assertIsNone(self.marker("routed"))
			reload_fails[0] = False
			self.p.web_entry(SITE)
			self.assertTrue(tp.is_ours(open(tp.CADDYFILE).read(), SITE))
			self.assertEqual(self.marker("routed"), "1")
			# a run that died after writing the entry: it is loaded once more, not written twice
			tp.clear_marker(SITE, "routed")
			self.server.calls.clear()
			self.p.web_entry(SITE)
			self.assertEqual(open(tp.CADDYFILE).read().count(SITE + " {"), 1)
			self.assertEqual(len(self.server.calls), 2)  # checked and loaded
			self.assertEqual(self.marker("routed"), "1")
			self.server.calls.clear()
			self.p.web_entry(SITE)
			self.assertEqual(self.server.calls, [])


class TestRunJob(TestCase):
	"""run_job.py: what may be cleared away, and what an address must be to take a new site.
	The database is stood in for; the folders are real ones in a throwaway place."""

	def setUp(self):
		from primeos.saas_platform import run_job

		self.rj = run_job
		self.dir = tempfile.TemporaryDirectory()
		self.addCleanup(self.dir.cleanup)
		self.sites = os.path.join(self.dir.name, "sites")
		os.makedirs(self.sites)
		self.addCleanup(os.chdir, os.getcwd())
		os.chdir(self.sites)
		self.state = patch.object(run_job, "database_state", return_value="empty")
		self.drop = patch.object(run_job, "drop_database")
		self.asked, self.dropped = self.state.start(), self.drop.start()
		self.addCleanup(self.state.stop)
		self.addCleanup(self.drop.stop)

	def site(self, name=SITE, **config):
		os.makedirs(name)
		if config.get("db_name") == "own":
			config["db_name"] = self.rj.path_db_name(name)
		if config:
			with open(os.path.join(name, "site_config.json"), "w") as f:
				json.dump(config, f)
		return name

	def refused(self, *words, site=SITE):
		with self.assertRaises(RuntimeError) as failed:
			self.rj.drop_empty_site(site, "root-pw")
		for word in words:
			self.assertIn(word, str(failed.exception))
		self.dropped.assert_not_called()
		self.assertTrue(os.path.isdir(site))  # nothing was moved either
		self.assertFalse(os.path.exists(os.path.join("..", "archived")))

	def test_a_sites_database_is_named_after_its_folder_as_frappe_names_it(self):
		path = os.path.realpath(os.path.join(self.sites, SITE))
		self.assertEqual(self.rj.path_db_name(SITE), "_" + hashlib.sha1(path.encode()).hexdigest()[:16])
		self.assertRegex(self.rj.path_db_name(SITE), self.rj.DB_NAME)

	def test_a_site_with_a_business_in_it_is_never_cleared_away(self):
		self.site(db_name="own")
		self.asked.return_value = "occupied"
		self.refused("has a business in it")

	def test_a_database_that_cannot_be_asked_is_not_read_as_empty(self):
		self.site(db_name="own")
		self.asked.side_effect = Exception("(1045, \"Access denied for user 'root'\")")
		self.refused("Could not tell", "It was not removed")

	def test_the_platforms_own_site_is_refused_before_its_database_is_even_looked_at(self):
		for n, flag in enumerate((1, "1", True)):
			with self.subTest(flag=flag):
				name = self.site(f"platform{n}.example.test", db_name="own", primeos_platform=flag)
				self.refused("platform's own site", site=name)
		self.asked.assert_not_called()

	def test_a_database_another_site_names_or_one_not_made_for_this_address_is_never_dropped(self):
		self.site(db_name="own")
		# a site that was moved keeps its database: its settings still name this one
		self.site("moved.example.test", db_name=self.rj.path_db_name(SITE))
		self.refused("name the same database")
		os.remove(os.path.join("moved.example.test", "site_config.json"))
		# settings that name some other database: not one this tool made for this address
		with open(os.path.join(SITE, "site_config.json"), "w") as f:
			json.dump({"db_name": "_0123456789abcdef"}, f)
		self.refused("not made for a site at this address")
		# settings that will not read: cannot tell
		with open(os.path.join(SITE, "site_config.json"), "w") as f:
			f.write("{ half written")
		self.refused("Could not tell")
		self.asked.assert_not_called()

	def test_a_half_made_site_is_set_aside_and_only_an_empty_database_of_its_own_is_dropped(self):
		# the making died before there was a database: the folder goes, nothing is dropped
		self.site()
		self.asked.return_value = "absent"
		self.assertEqual(self.rj.drop_empty_site(SITE, "root-pw"), {"site": SITE, "dropped": True, "database": "absent"})
		self.dropped.assert_not_called()
		kept = os.listdir(os.path.join("..", "archived", "sites"))
		self.assertEqual(len(kept), 1)
		self.assertTrue(kept[0].startswith(SITE + "-half-"))
		# made, never set up: its own empty database goes with it
		self.site(db_name="own")
		self.asked.return_value = "empty"
		self.assertTrue(self.rj.drop_empty_site(SITE, "root-pw")["dropped"])
		self.dropped.assert_called_once_with(self.rj.path_db_name(SITE), "root-pw")
		self.asked.assert_called_with(self.rj.path_db_name(SITE), "root-pw")
		# nothing there at all
		self.assertEqual(self.rj.drop_empty_site(SITE, "root-pw"), {"site": SITE, "dropped": False})

	def test_a_site_still_being_made_is_left_alone(self):
		self.site(db_name="own")
		held = self.rj._making_lock()
		self.addCleanup(held.close)
		self.refused("still being made")

	def test_an_address_is_free_only_with_no_folder_no_database_and_no_other_site_naming_it(self):
		free = lambda: self.rj.check_free(SITE, "root-pw")  # noqa: E731
		self.asked.return_value = "absent"
		self.assertEqual(free(), {"site": SITE, "free": True})
		self.asked.assert_called_once_with(self.rj.path_db_name(SITE), "root-pw")
		# a database of the name a site here would be given: left from a site that was moved
		for state in ("empty", "occupied"):
			self.asked.return_value = state
			self.assertRaisesRegex(RuntimeError, "already on this server", free)
		# the database cannot be asked: not free
		self.asked.side_effect = Exception("cannot connect")
		self.assertRaises(Exception, free)
		self.asked.side_effect = None
		self.asked.return_value = "absent"
		# another site's settings name it
		self.site("moved.example.test", db_name=self.rj.path_db_name(SITE))
		self.assertRaisesRegex(RuntimeError, "belongs to moved.example.test", free)
		os.remove(os.path.join("moved.example.test", "site_config.json"))
		# the folder is there
		self.site()
		self.assertRaisesRegex(RuntimeError, "already on this server", free)
		self.dropped.assert_not_called()

	def test_only_a_database_name_this_tool_makes_is_ever_looked_into_or_dropped(self):
		self.state.stop()
		self.drop.stop()
		self.addCleanup(self.state.start)
		self.addCleanup(self.drop.start)
		with patch("frappe.init") as init:
			for name in ("", "mysql", "_abc", "_0123456789abcdef; drop database x", "primeos`", None):
				self.assertRaises(ValueError, self.rj.database_state, name, "root-pw")
				self.assertRaises(ValueError, self.rj.drop_database, name, "root-pw")
			init.assert_not_called()

	def test_only_a_sites_address_and_a_listed_job_are_taken(self):
		def ask(job, site, payload="{}"):
			out = io.StringIO()
			with patch.object(sys, "stdin", io.StringIO(payload)), contextlib.redirect_stdout(out):
				code = self.rj.main([job, site])
			return code, json.loads(out.getvalue().strip().splitlines()[-1][len(self.rj.MARK):])

		for site in ("..", "../x.example.test", "x", "a b.example.test", "Acme.example.test", "assets", "common_site_config.json", "acme.example.test\n"):
			code, said_ = ask("drop_empty_site", site, json.dumps({"db_root_password": "root-pw"}))
			self.assertEqual((code, said_), (1, {"ok": False, "error": "That is not a site's address."}), site)
		self.assertEqual(ask("rm", SITE)[1]["error"], "rm is not something this tool does.")
		self.asked.assert_not_called()
		self.dropped.assert_not_called()
		# a listed job on a real address answers on the marked line
		self.asked.return_value = "absent"
		self.assertEqual(ask("check_free", SITE, json.dumps({"db_root_password": "root-pw"})), (0, {"ok": True, "result": {"site": SITE, "free": True}}))
		self.assertEqual(ask("busy", SITE), (0, {"ok": True, "result": {"busy": False}}))
