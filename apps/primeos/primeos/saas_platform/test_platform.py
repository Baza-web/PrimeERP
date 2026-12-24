from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, add_to_date, now_datetime, today

from primeos import tenant_setup
from primeos.saas_platform import api, checks, client_list, jobs

ADMIN = "platform.admin.test@example.com"
STAFF = "platform.staff.test@example.com"
DOMAIN = "tenants.example.test"


def _user(email, role=None):
	if not frappe.db.exists("User", email):
		user = frappe.get_doc({
			"doctype": "User", "email": email, "first_name": "Test", "send_welcome_email": 0,
			"user_type": "System User",
		})
		user.flags.no_welcome_mail = True
		user.insert(ignore_permissions=True)
	if role:
		frappe.get_doc("User", email).add_roles(role)


def _restore_conf(kept):
	for key, value in kept.items():
		frappe.conf[key] = value


class TestPlatform(FrappeTestCase):
	"""Nothing here is committed, and every test takes away what it made: its businesses, their
	history, its two people, the role if it made it, and the link setting it changed."""

	def setUp(self):
		frappe.set_user("Administrator")
		# put back whatever happens below, even where this set-up itself fails
		self.addCleanup(_restore_conf, {k: frappe.conf.get(k) for k in ("primeos_platform", "primeos_tenant_domain")})
		self.addCleanup(self._tidy)
		self._made_role = not frappe.db.exists("Role", api.ADMIN_ROLE)
		self._link_seconds = frappe.db.get_single_value("System Settings", "reset_password_link_expiry_duration")
		frappe.conf.primeos_platform = 1
		frappe.conf.primeos_tenant_domain = DOMAIN
		jobs.ensure_admin_role()
		_user(ADMIN, api.ADMIN_ROLE)
		_user(STAFF, "Sales User")
		self._clear()
		frappe.set_user(ADMIN)

	def _clear(self):
		for name in frappe.get_all("Tenant", filters={"site": ["like", f"%.{DOMAIN}"]}, pluck="name"):
			frappe.delete_doc("Tenant", name, force=True, delete_permanently=True)
		# history is never removed through the document; a test takes its own lines out underneath
		frappe.db.delete("Tenant Event", {"tenant": ["like", f"%.{DOMAIN}"]})
		frappe.db.delete("Tenant Check Run", {"tenant": ["like", f"%.{DOMAIN}"]})

	def _tidy(self):
		frappe.set_user("Administrator")
		frappe.conf.primeos_platform = 1
		self._clear()
		for email in (ADMIN, STAFF):
			if frappe.db.exists("User", email):
				frappe.delete_doc("User", email, ignore_permissions=True, force=True)
		if self._made_role and frappe.db.exists("Role", api.ADMIN_ROLE):
			frappe.delete_doc("Role", api.ADMIN_ROLE, ignore_permissions=True, force=True)
		if frappe.db.get_single_value("System Settings", "reset_password_link_expiry_duration") != self._link_seconds:
			frappe.db.set_single_value("System Settings", "reset_password_link_expiry_duration", self._link_seconds)

	def _as_admin_ask(self, address):
		"""Ask for a business from wherever a test stands, and come back to a business's own site."""
		frappe.conf.primeos_platform = 1
		frappe.set_user(ADMIN)
		return self._ask(address)["site"]

	def _ask(self, address="acme", **kw):
		return api.request_tenant(
			kw.pop("business_name", "Acme Homes"), address,
			owners=kw.pop("owners", [{"email": "Owner@Acme.test", "first_name": "Ann"}]), **kw
		)

	def test_a_business_abroad_keeps_its_books_in_its_own_currency(self):
		row = self._ask("abroad", country="India")
		job = next(j for j in jobs.pending() if j["site"] == row["site"])
		self.assertEqual((job["country"], job["currency"]), ("India", "INR"))
		self.assertIn({"country": "India", "currency": "INR"}, api.places())
		with self.assertRaises(frappe.ValidationError):
			self._ask("nowhere", country="Atlantis")
		frappe.set_user(STAFF)
		with self.assertRaises(frappe.PermissionError):
			api.places()

	def test_a_business_is_asked_for_set_up_and_goes_live(self):
		row = self._ask()
		self.assertEqual((row["site"], row["status"], row["abbr"]), (f"acme.{DOMAIN}", "Requested", "AH"))
		self.assertEqual(row["owners"][0]["email"], "owner@acme.test")

		job = next(j for j in jobs.pending() if j["site"] == row["site"])
		self.assertEqual((job["kind"], job["company"], job["abbr"]), ("create", "Acme Homes", "AH"))
		self.assertEqual((job["country"], job["currency"]), ("Sri Lanka", "LKR"))
		# a run that died part way is picked up again
		jobs.report(row["site"], status="Setting up")
		self.assertEqual(next(j for j in jobs.pending() if j["site"] == row["site"])["kind"], "create")

		jobs.report(
			row["site"], status="Waiting for address", note="Site made.",
			owners=[{"email": "owner@acme.test", "link": "https://acme/update-password?key=abc"}],
		)
		kinds = [j["kind"] for j in jobs.pending() if j["site"] == row["site"]]
		self.assertEqual(kinds, ["address"])
		jobs.report(row["site"], status="Live", note="")
		self.assertEqual([j for j in jobs.pending() if j["site"] == row["site"]], [])

		seen = next(t for t in api.tenants()["tenants"] if t["site"] == row["site"])
		self.assertEqual(seen["status"], "Live")
		self.assertTrue(seen["set_up_on"])
		self.assertEqual(seen["owners"][0]["state"], "Added")
		self.assertIn("update-password", seen["owners"][0]["password_link"])
		self.assertEqual((seen["owners"][0]["link_days_left"], seen["owners"][0]["link_expired"]), (7, False))
		# the business's site is asked only about the owners whose link is still shown
		request = frappe.db.get_value("Tenant", row["site"], "request_id")
		self.assertIn({"site": row["site"], "request_id": request, "owners": ["owner@acme.test"]}, jobs.live_sites())

		# once the owner has chosen a password, the link is dropped
		jobs.report(row["site"], users=1, last_seen="2026-12-22 10:00:00", link_used=["owner@acme.test"])
		seen = next(t for t in api.tenants()["tenants"] if t["site"] == row["site"])
		self.assertEqual((seen["users"], seen["owners"][0]["password_link"]), (1, None))
		self.assertFalse(seen["owners"][0]["link_expired"])

	def test_a_link_runs_out_and_a_new_one_outlives_an_old_sign_in(self):
		site = self._ask("kappa")["site"]
		jobs.report(site, status="Live", site_made=True, owners=[{"email": "owner@acme.test", "link": "https://kappa/first"}])
		owner = lambda: next(t for t in api.tenants()["tenants"] if t["site"] == site)["owners"][0]  # noqa: E731

		# seven days on the link is dead: it is not handed out, and a new one is on offer
		row = frappe.get_doc("Tenant", site).owners[0]
		row.db_set("link_made_on", add_days(now_datetime(), -tenant_setup.LINK_DAYS))
		self.assertEqual(
			(owner()["password_link"], owner()["link_expired"], owner()["link_days_left"]), (None, True, None)
		)
		row.db_set("link_made_on", add_to_date(now_datetime(), days=-tenant_setup.LINK_DAYS, hours=12))
		self.assertEqual((owner()["link_expired"], owner()["link_days_left"]), (False, 1))
		self.assertEqual(owner()["password_link"], "https://kappa/first")

		# an owner who signed in long ago asks for a new link: it stays until that link is used
		api.new_link(site, "owner@acme.test")
		self.assertEqual([j["kind"] for j in jobs.pending() if j["site"] == site], ["owners"])
		# the hourly count comes in while the new link is still being made: nothing is lost
		jobs.report(site, users=1, link_used=["owner@acme.test"])
		self.assertTrue(frappe.get_doc("Tenant", site).owners[0].wants_link)
		# the same report that brings the new link cannot also spend it
		jobs.report(site, owners=[{"email": "owner@acme.test", "link": "https://kappa/second"}], link_used=["owner@acme.test"])
		self.assertEqual(owner()["password_link"], "https://kappa/second")
		# the site says the key is still unused: the link stays
		jobs.report(site, users=1, link_used=[])
		self.assertEqual(owner()["password_link"], "https://kappa/second")
		jobs.report(site, link_used=["owner@acme.test"])
		self.assertIsNone(owner()["password_link"])
		# a link is not made for a business that is suspended (the server would never get to it)
		jobs.report(site, status="Suspended")
		self.assertRaises(frappe.ValidationError, api.new_link, site, "owner@acme.test")

	def test_a_business_site_says_which_owners_have_used_their_link(self):
		frappe.set_user("Administrator")
		frappe.conf.primeos_platform = 0  # a business's own site
		email = "owner.stats.test@example.com"
		made = tenant_setup.owner_links([{"email": email, "first_name": "Stat"}])[0]
		self.assertIn("/update-password?key=", made["link"])
		self.assertEqual(
			frappe.utils.cint(frappe.db.get_single_value("System Settings", "reset_password_link_expiry_duration")),
			tenant_setup.LINK_DAYS * 86400,
		)
		self.assertNotIn(api.ADMIN_ROLE, frappe.get_roles(email))
		self.assertNotIn(api.ADMIN_ROLE, tenant_setup.owner_roles())
		stats = jobs.site_stats(owners=[email.upper(), "stranger@example.com"])
		self.assertEqual(stats["link_used"], [])  # the key is still waiting
		self.assertEqual(set(stats), {"users", "last_seen", "link_used"})  # nobody's name leaves the site
		frappe.db.set_value("User", email, "reset_password_key", "")  # what choosing a password does
		self.assertEqual(jobs.site_stats(owners=[email])["link_used"], [email])
		self.assertEqual(jobs.site_stats()["link_used"], [])
		# one owner the site will not take does not hold up the next, and leaves nothing behind
		other = "owner.stats.two.test@example.com"
		with patch.object(tenant_setup, "add_owner", side_effect=[frappe.ValidationError("No such address"), {"email": other, "link": "L"}]):
			both = tenant_setup.owner_links([{"email": "Bad@Example.com"}, {"email": other}])
		self.assertEqual(both, [{"email": "bad@example.com", "error": "No such address"}, {"email": other, "link": "L"}])
		site = self._as_admin_ask("rho")
		jobs.report(site, status="Live", owners=both + [{"email": "owner@acme.test", "error": "refused"}])
		self.assertEqual(frappe.get_doc("Tenant", site).owners[0].state, "Waiting")  # not shown as added
		frappe.set_user("Administrator")
		frappe.conf.primeos_platform = 0
		frappe.delete_doc("User", email, ignore_permissions=True, force=True)
		# the platform's own site has platform admins, not owners
		frappe.conf.primeos_platform = 1
		self.assertRaises(frappe.ValidationError, tenant_setup.owner_links, [{"email": email}])

	def test_suspend_resume_owners_and_links(self):
		row = self._ask("beta", business_name="Beta")
		site = row["site"]
		self.assertRaises(frappe.ValidationError, api.set_wanted, site, "Suspended")  # not set up yet
		jobs.report(site, status="Live", owners=[{"email": "owner@acme.test", "link": "x"}])

		api.set_wanted(site, "Suspended")
		self.assertEqual([j["kind"] for j in jobs.pending() if j["site"] == site], ["suspend"])
		jobs.report(site, status="Suspended")
		self.assertNotIn(site, [s["site"] for s in jobs.live_sites()])
		api.set_wanted(site, "Live")
		self.assertEqual([j["kind"] for j in jobs.pending() if j["site"] == site], ["resume"])
		jobs.report(site, status="Live")

		api.add_owner(site, "second@acme.test", "Sam")
		self.assertRaises(frappe.ValidationError, api.add_owner, site, "Second@acme.test")
		job = next(j for j in jobs.pending() if j["site"] == site)
		self.assertEqual((job["kind"], [o["email"] for o in job["owners"]]), ("owners", ["second@acme.test"]))
		jobs.report(site, owners=[{"email": "second@acme.test", "link": "y"}])
		self.assertEqual([j for j in jobs.pending() if j["site"] == site], [])

		api.new_link(site, "owner@acme.test")
		job = next(j for j in jobs.pending() if j["site"] == site)
		self.assertEqual([o["email"] for o in job["owners"]], ["owner@acme.test"])

	def test_what_an_admin_does_is_written_down_and_a_link_for_someone_with_a_password_is_asked_twice(self):
		site = self._ask("omega", business_name="Omega")["site"]
		jobs.report(site, status="Live", site_made=True, owners=[{"email": "owner@acme.test", "link": "https://omega/update-password?key=SECRETKEY"}])
		owner = lambda: next(t for t in api.tenants()["tenants"] if t["site"] == site)["owners"][0]  # noqa: E731
		self.assertFalse(owner()["has_password"])  # the link is still waiting to be used
		api.new_link(site, "owner@acme.test")  # so a fresh one takes nothing from anybody
		jobs.report(site, owners=[{"email": "owner@acme.test", "link": "https://omega/update-password?key=SECOND"}])
		jobs.report(site, link_used=["owner@acme.test"])  # the owner chose a password
		self.assertTrue(owner()["has_password"])

		# a link now would let its holder choose that owner's password: refused until said again
		with self.assertRaises(frappe.ValidationError) as refused:
			api.new_link(site, "owner@acme.test")
		self.assertIn("already has a password", str(refused.exception))
		self.assertEqual([j for j in jobs.pending() if j["site"] == site], [])
		api.new_link(site, "owner@acme.test", confirm_signed_in=1)
		self.assertEqual([j["kind"] for j in jobs.pending() if j["site"] == site], ["owners"])

		api.add_owner(site, "second@acme.test", "Sam")
		api.set_wanted(site, "Suspended")
		api.set_wanted(site, "Suspended")  # asked twice, written once
		api.set_wanted(site, "Live")
		seen = api.history(site)
		self.assertEqual(
			[(e["action"], e["email"]) for e in reversed(seen)],
			[
				("Asked for this business", "owner@acme.test"),
				("New password link", "owner@acme.test"),
				("New password link (the owner already had a password)", "owner@acme.test"),
				("Added an owner", "second@acme.test"),
				("Suspended", ""),
				("Brought back", ""),
			],
		)
		self.assertEqual({e["by"] for e in seen}, {ADMIN})
		self.assertTrue(all(e["at"] and e["tenant"] == site and e["business_name"] == "Omega" for e in seen))
		# never the link, in any column
		stored = frappe.get_all("Tenant Event", filters={"tenant": site}, fields=["*"])
		self.assertNotIn("SECRETKEY", str(stored))
		self.assertNotIn("update-password", str(stored))
		self.assertEqual(len(api.history()), len(api.history(limit=500)))
		self.assertEqual(len(api.history(site, limit=2)), 2)

		# the history is read through the console only, and is not changed or removed
		event = frappe.get_doc("Tenant Event", stored[0].name)
		for kind in ("read", "write", "create", "delete"):
			self.assertFalse(frappe.has_permission("Tenant Event", kind), kind)
		self.assertRaises(frappe.PermissionError, frappe.get_list, "Tenant Event")
		event.action = "Nothing happened"
		self.assertRaises(frappe.PermissionError, event.save, ignore_permissions=True)
		self.assertRaises(frappe.PermissionError, frappe.delete_doc, "Tenant Event", event.name, force=True, ignore_permissions=True)
		frappe.set_user(STAFF)
		self.assertRaises(frappe.PermissionError, api.history)
		self.assertRaises(frappe.PermissionError, api.history, site)
		frappe.set_user("Administrator")
		frappe.conf.primeos_platform = 0  # a business's own site keeps no such history
		self.assertRaises(frappe.PermissionError, api.history)
		make = frappe.get_doc({"doctype": "Tenant Event", "tenant": site, "action": "x", "by": "y"})
		self.assertRaises(frappe.PermissionError, make.insert, ignore_permissions=True)

	def test_a_report_speaks_for_one_request_and_a_withdrawn_one_leaves_no_copy_behind(self):
		site = self._ask("sigma")["site"]
		first = frappe.db.get_value("Tenant", site, "request_id")
		# asking changes nothing, and says what is wanted now
		self.assertEqual(jobs.report(site, request_id=first), {"site": site, "status": "Requested", "wanted": "Live"})
		jobs.report(site, request_id=first, status="Waiting for address", site_made=True, owners=[{"email": "owner@acme.test", "link": "https://sigma/update-password?key=LEAK"}])
		self.assertEqual(api.withdraw(site)["site_left"], True)
		# no copy of the request, and so of its owners' links, is kept anywhere
		self.assertFalse(frappe.get_all("Deleted Document", filters={"deleted_doctype": "Tenant", "deleted_name": site}))
		self.assertFalse(frappe.get_all("Deleted Document", filters={"data": ["like", "%key=LEAK%"]}))
		self.assertEqual(api.history(site)[0]["action"], "Withdrawn (its site is left on the server)")

		# asked for again under the same address: the old request's job, still in the server's
		# hands, writes nothing to the new one
		self._ask("sigma")
		self.assertEqual(jobs.report(site, request_id=first, status="Live", site_made=True), {"site": site, "gone": True})
		doc = frappe.get_doc("Tenant", site)
		self.assertEqual((doc.status, doc.site_made, doc.request_id != first), ("Requested", 0, True))
		self.assertEqual(jobs.report(site, request_id=doc.request_id, status="Setting up")["status"], "Setting up")
		jobs.report(site, request_id=doc.request_id, status="Live")
		self.assertIn({"site": site, "request_id": doc.request_id, "owners": []}, jobs.live_sites())

	def test_bad_requests_are_refused(self):
		self._ask("gamma")
		for address in ("gamma", "www", "platform", "a", "-bad", "two.parts", "UPPER_case"):
			self.assertRaises(frappe.ValidationError, self._ask, address)
		self.assertRaises(frappe.ValidationError, self._ask, "delta", owners=[])
		self.assertRaises(frappe.ValidationError, self._ask, "delta", owners=[{"email": "not-an-email"}])
		self.assertRaises(frappe.ValidationError, self._ask, "delta", business_name=" ")
		# the full address is accepted too
		self.assertEqual(self._ask(f"epsilon.{DOMAIN}")["site"], f"epsilon.{DOMAIN}")

	def test_failed_setting_up_can_be_tried_again_or_withdrawn(self):
		site = self._ask("zeta")["site"]
		self.assertRaises(frappe.ValidationError, api.retry, site)
		jobs.report(site, status="Failed", note="The site could not be made.")
		self.assertEqual([j for j in jobs.pending() if j["site"] == site], [])
		api.retry(site)
		self.assertEqual(next(j for j in jobs.pending() if j["site"] == site)["kind"], "create")
		jobs.report(site, status="Live")
		self.assertRaises(frappe.ValidationError, api.withdraw, site)  # a live business is never deleted here
		other = self._ask("eta")["site"]
		self.assertEqual(api.withdraw(other), {"withdrawn": other, "site_left": False})
		self.assertFalse(frappe.db.exists("Tenant", other))
		# the server finds it gone and stops, instead of failing the whole run
		self.assertEqual(jobs.report(other, status="Setting up"), {"site": other, "gone": True})

	def test_withdrawing_after_the_site_was_made_says_the_site_is_left(self):
		site = self._ask("lambda")["site"]
		first = frappe.db.get_value("Tenant", site, "request_id")
		self.assertTrue(first)
		self.assertEqual(next(j for j in jobs.pending() if j["site"] == site)["request_id"], first)
		jobs.report(site, status="Setting up")
		self.assertRaises(frappe.ValidationError, api.withdraw, site)  # the server is at work on it
		# the site was made, then the company could not be set up
		jobs.report(site, site_made=True)
		jobs.report(site, status="Failed", note="This site already belongs to another company.")
		row = next(t for t in api.tenants()["tenants"] if t["site"] == site)
		self.assertEqual((row["site_made"], row["note"]), (True, "This site already belongs to another company."))
		self.assertEqual(api.withdraw(site), {"withdrawn": site, "site_left": True})
		# asked for again, it is a new request: the server will not take the old site for it
		again = self._ask("lambda")
		self.assertFalse(again["site_made"])
		self.assertNotEqual(frappe.db.get_value("Tenant", site, "request_id"), first)
		# stuck waiting for an address that was typed wrongly: there is a way out
		jobs.report(site, status="Waiting for address", site_made=True)
		self.assertEqual(api.withdraw(site)["site_left"], True)

	def test_only_a_platform_admin_on_a_platform_site(self):
		site = self._ask("theta")["site"]
		frappe.set_user(STAFF)
		self.assertEqual({**api.context(), "plan": None}, {**{"platform": True, "admin": False, "domain": DOMAIN}, "plan": None})
		for call in (api.tenants, lambda: self._ask("iota"), lambda: api.set_wanted(site, "Suspended"),
				lambda: api.add_owner(site, "x@y.test"), lambda: api.withdraw(site),
				lambda: api.set_subscription(site, "Tower")):
			self.assertRaises(frappe.PermissionError, call)
		self.assertFalse(frappe.has_permission("Tenant", "read"))
		self.assertRaises(frappe.PermissionError, frappe.get_list, "Tenant")

		# Even a platform admin cannot step round the console's rules with the general document
		# calls: no role is given the document at all.
		frappe.set_user(ADMIN)
		doc = frappe.get_doc("Tenant", site)
		for kind in ("read", "write", "create", "delete"):
			self.assertFalse(frappe.has_permission("Tenant", kind), kind)
			self.assertFalse(frappe.has_permission("Tenant", kind, doc=doc), kind)
		self.assertRaises(frappe.PermissionError, frappe.get_list, "Tenant")
		doc.status = "Live"
		self.assertRaises(frappe.PermissionError, doc.save)
		self.assertRaises(frappe.PermissionError, doc.delete)
		self.assertRaises(
			frappe.PermissionError,
			frappe.get_doc({"doctype": "Tenant", "business_name": "X", "site": f"mu.{DOMAIN}", "abbr": "XX", "status": "Live"}).insert,
		)
		self.assertEqual(frappe.db.get_value("Tenant", site, "status"), "Requested")
		self.assertEqual(api.tenant_query_conditions(ADMIN), "")
		self.assertEqual(api.tenant_query_conditions(STAFF), "1=0")
		self.assertTrue(api.tenant_has_permission(doc, "read", ADMIN))
		self.assertFalse(api.tenant_has_permission(doc, "read", STAFF))

		# a business's own site has no console at all, even for its administrator
		frappe.set_user("Administrator")
		for off in (0, "0", None):  # `bench set-config primeos_platform 0` stores the text "0"
			frappe.conf.primeos_platform = off
			self.assertEqual({**api.context(), "plan": None}, {**{"platform": False, "admin": False, "domain": ""}, "plan": None})
		self.assertRaises(frappe.PermissionError, api.tenants)
		self.assertRaises(frappe.ValidationError, jobs.pending)
		self.assertRaises(frappe.ValidationError, jobs.adopt, "x.y.z", "X")
		# and no list of businesses can be kept there, whoever tries and however
		self.assertEqual(api.tenant_query_conditions("Administrator"), "1=0")
		self.assertFalse(api.tenant_has_permission(doc, "read", ADMIN))
		make = frappe.get_doc({"doctype": "Tenant", "business_name": "X", "site": f"nu.{DOMAIN}", "abbr": "XX"})
		self.assertRaises(frappe.PermissionError, make.insert, ignore_permissions=True)
		self.assertRaises(frappe.PermissionError, frappe.get_doc("Tenant", site).save, ignore_permissions=True)
		self.assertRaises(frappe.PermissionError, frappe.delete_doc, "Tenant", site, force=True)

	def _live(self, address):
		site = self._ask(address)["site"]
		jobs.report(site, status="Live", note="", owners=[{"email": "owner@acme.test"}])
		return site

	def _kinds(self, site):
		return [j["kind"] for j in jobs.pending() if j["site"] == site]

	def _moves(self, site):
		"""What is asked of the server, apart from telling the site its plan."""
		return [k for k in self._kinds(site) if k != "plan"]

	def _seen(self, site):
		return next(t for t in api.tenants()["tenants"] if t["site"] == site)

	def test_a_subscription_is_only_a_note_unless_it_is_set_to_suspend(self):
		site = self._live("sigma")
		self.assertIsNone(self._seen(site)["subscription"])
		out = api.set_subscription(site, " Tower ", add_days(today(), -400), add_days(today(), -35), 0, "Paid by transfer")
		sub = out["subscription"]
		self.assertEqual((sub["plan"], sub["days_left"], sub["ended"], sub["auto_suspend"]), ("Tower", -35, True, False))
		self.assertEqual(self._kinds(site), ["plan"])  # long over, and nothing happens by itself
		self.assertEqual(self._seen(site)["wanted"], "Live")
		self.assertEqual(api.tenants()["summary"]["ended"], 1)
		# no last day: it runs until someone says otherwise
		self.assertEqual(api.set_subscription(site, "House")["subscription"]["days_left"], None)
		self.assertIsNone(api.set_subscription(site)["subscription"])

	def test_the_plan_chosen_here_is_told_to_the_businesss_own_site(self):
		site = self._live("omicron")
		self.assertEqual(self._kinds(site), [])
		self.assertRaises(frappe.ValidationError, api.set_subscription, site, "Palace")
		self.assertRaises(
			frappe.ValidationError, api.request_tenant, "Rho", "rho", owners=[{"email": "o@rho.example.com"}], plan="Palace",
		)
		api.set_subscription(site, "Street")
		job = next(j for j in jobs.pending() if j["site"] == site)
		self.assertEqual((job["kind"], job["plan"]), ("plan", "Street"))
		jobs.report(site, plan_on_site="Street")
		self.assertEqual(self._kinds(site), [])  # told once
		api.set_subscription(site)
		job = next(j for j in jobs.pending() if j["site"] == site)
		self.assertEqual((job["kind"], job["plan"]), ("plan", ""))  # no plan opens everything again
		jobs.report(site, plan_on_site="")
		# a name from before plans opened and closed things stays, and closes nothing
		frappe.db.set_value("Tenant", site, "plan", "Monthly")
		self.assertEqual(api.set_subscription(site, "Monthly")["subscription"]["plan"], "Monthly")
		self.assertEqual(self._kinds(site), [])

	def test_a_subscription_that_ends_suspends_and_renewing_brings_back(self):
		site = self._live("tau")
		api.set_subscription(site, "Tower", None, today(), 1)
		self.assertEqual(self._moves(site), [])  # its last day is a paid day
		self.assertEqual(api.tenants()["summary"]["ending"], 1)
		frappe.db.set_value("Tenant", site, "sub_until", add_days(today(), -1))
		self.assertEqual(self._moves(site), ["suspend"])
		self.assertEqual(self._moves(site), ["suspend"])  # asked for once, written down once
		jobs.report(site, status="Suspended", note="")
		said = [h["action"] for h in api.history(site)]
		self.assertEqual(said.count("Suspended by itself: the subscription ended"), 1)
		self.assertTrue(self._seen(site)["suspended_by_end"])

		# bringing it back without renewing would only suspend it again a minute later: said so
		self.assertRaises(frappe.ValidationError, api.set_wanted, site, "Live")
		out = api.set_subscription(site, "Tower", None, add_days(today(), 365), 1)
		self.assertEqual((out["wanted"], out["suspended_by_end"]), ("Live", False))
		self.assertEqual(self._moves(site), ["resume"])
		self.assertIn("Brought back: the subscription was renewed", [h["action"] for h in api.history(site)])

	def test_renewing_does_not_undo_a_suspension_a_person_made(self):
		site = self._live("upsilon")
		api.set_wanted(site, "Suspended")
		jobs.report(site, status="Suspended", note="")
		self.assertEqual(api.set_subscription(site, "Tower", None, add_days(today(), 30), 1)["wanted"], "Suspended")
		self.assertEqual(self._kinds(site), [])

	def _listed(self, site, allowed, status=200, now=None):
		"""One look at the owner's list of clients, which gives this answer about `site` and says
		yes to everybody else. Returns what was asked about `site`."""
		asked = []

		class Answer:
			status_code = status

			def __init__(self, about):
				self.about = about

			def json(self):
				return {"allowed": allowed if self.about == site else True}

		def post(url, json=None, **kw):
			if json["account"] == site:
				asked.append((url, json, kw))
			return Answer(json["account"])

		frappe.conf.primeos_access_url, frappe.conf.primeos_access_key = "https://erp.example.test/", "made-up"
		self.addCleanup(frappe.conf.pop, "primeos_access_url", None)
		self.addCleanup(frappe.conf.pop, "primeos_access_key", None)
		self.addCleanup(frappe.cache.delete_value, "primeos_client_list_looked")
		if now is None:
			frappe.cache.delete_value("primeos_client_list_looked")
		with patch.object(client_list.requests, "post", side_effect=post):
			client_list.follow(now)
		return asked

	def test_the_list_of_clients_suspends_and_brings_back(self):
		site = self._live("chi")
		(url, body, kw), = self._listed(site, True)
		self.assertEqual((url, body), ("https://erp.example.test/api/platform/access", {"account": site, "name": "Acme Homes"}))
		self.assertEqual((kw["headers"]["Authorization"], kw["allow_redirects"]), ("Bearer made-up", False))
		self.assertEqual(self._seen(site)["wanted"], "Live")

		self._listed(site, False)
		self.assertTrue(self._seen(site)["suspended_by_list"])
		self._listed(site, False)
		said = [h["action"] for h in api.history(site)]
		self.assertEqual(said.count("Suspended by itself: switched off in the list of clients"), 1)
		with patch.object(client_list, "follow"):
			self.assertEqual(self._moves(site), ["suspend"])
		jobs.report(site, status="Suspended", note="")
		# bringing it back here would only suspend it again: said where to do it
		self.assertRaises(frappe.ValidationError, api.set_wanted, site, "Live")

		self._listed(site, True)
		seen = self._seen(site)
		self.assertEqual((seen["wanted"], seen["suspended_by_list"]), ("Live", False))
		self.assertIn("Brought back: switched on in the list of clients", [h["action"] for h in api.history(site)])

	def test_the_list_of_clients_leaves_other_suspensions_alone(self):
		site = self._live("psi")
		api.set_wanted(site, "Suspended")
		jobs.report(site, status="Suspended", note="")
		self._listed(site, False)
		self._listed(site, True)
		self.assertEqual(self._seen(site)["wanted"], "Suspended")  # a person decided that
		api.set_wanted(site, "Live")
		jobs.report(site, status="Live", note="")

		# switched off by the list, and its paid time runs out meanwhile
		api.set_subscription(site, "Tower", None, today(), 1)
		self._listed(site, False)
		frappe.db.set_value("Tenant", site, "sub_until", add_days(today(), -1))
		self._listed(site, True)
		seen = self._seen(site)
		self.assertEqual((seen["wanted"], seen["suspended_by_list"], seen["suspended_by_end"]), ("Suspended", False, True))
		self.assertEqual(api.set_subscription(site, "Tower", None, add_days(today(), 30), 1)["wanted"], "Live")

	def test_a_list_of_clients_that_does_not_answer_changes_nothing(self):
		site = self._live("omega")
		self._listed(site, False, status=500)
		self._listed(site, False, status=401)
		self._listed(site, "no")
		self.assertEqual(self._seen(site)["wanted"], "Live")
		self._listed(site, False)
		self._listed(site, True, status=500)
		self.assertEqual(self._seen(site)["wanted"], "Suspended")

		# looked at once in five minutes, though the server asks every minute
		self.assertEqual(len(self._listed(site, True)), 1)
		looked = float(frappe.cache.get_value("primeos_client_list_looked"))
		self.assertEqual(self._listed(site, False, now=looked + 60), [])
		self.assertEqual(len(self._listed(site, False, now=looked + 301)), 1)

		# nothing is asked where the two settings are not both there, nor about the platform itself
		frappe.conf.pop("primeos_access_key")
		frappe.cache.delete_value("primeos_client_list_looked")
		with patch.object(client_list.requests, "post") as post:
			client_list.follow()
		post.assert_not_called()
		with patch.object(api, "this_site", return_value=site):
			self.assertEqual(self._listed(site, False), [])

	def test_a_subscription_that_makes_no_sense_is_refused(self):
		site = self._live("phi")
		for bad in (
			{"until": None, "auto_suspend": 1},
			{"until": add_days(today(), -1), "auto_suspend": 1},  # would stop a running business at once
			{"starts": today(), "until": add_days(today(), -1)},
			{"until": "soon"},
			{"plan": "x" * 81},
		):
			self.assertRaises(frappe.ValidationError, api.set_subscription, site, **bad)
		with patch.object(api, "this_site", return_value=site):
			self.assertRaises(frappe.ValidationError, api.set_subscription, site, "Tower")
			frappe.db.set_value("Tenant", site, {"sub_auto_suspend": 1, "sub_until": add_days(today(), -9)})
			self.assertEqual(jobs.end_subscriptions(), [])  # the platform never suspends itself

	def test_a_form_left_open_does_not_undo_a_renewal(self):
		site = self._live("chi")
		old = api.set_subscription(site, "Tower", None, add_days(today(), 5), 1)["subscription_stamp"]
		api.set_subscription(site, "Tower", None, add_days(today(), 370), 1, was=old)
		self.assertRaises(
			frappe.ValidationError, api.set_subscription, site, "Tower", None, add_days(today(), 5), 1, "a note", old,
		)
		self.assertEqual(self._seen(site)["subscription"]["days_left"], 370)

	def test_clearing_the_date_is_not_a_renewal_and_one_failure_holds_nobody_up(self):
		site = self._live("psi")
		api.set_subscription(site, "Tower", None, today(), 1)
		frappe.db.set_value("Tenant", site, "sub_until", add_days(today(), -1))
		self.assertEqual(self._moves(site), ["suspend"])
		jobs.report(site, status="Suspended", note="")
		self.assertEqual(api.set_subscription(site)["wanted"], "Suspended")
		self.assertEqual(api.set_wanted(site, "Live")["wanted"], "Live")  # a person may still open it
		with patch.object(jobs, "end_subscriptions", side_effect=Exception("no such column")):
			self.assertEqual(self._moves(site), ["resume"])

	def test_an_enquiry_from_the_website(self):
		from primeos.saas_platform import enquiries
		who = "visitor.test@example.com"
		frappe.db.delete("Platform Enquiry", {"email": who})
		self.addCleanup(frappe.db.delete, "Platform Enquiry", {"email": who})
		frappe.set_user("Guest")
		self.assertEqual(enquiries.enquire("Ann", who.upper(), message="<b>Hi</b>\x00", plan="Agency"), {"ok": True})
		self.assertEqual(enquiries.enquire("Bot", who, website="http://spam"), {"ok": True})
		self.assertRaises(frappe.ValidationError, enquiries.enquire, "Ann", "not an address")
		self.assertRaises(frappe.ValidationError, enquiries.enquire, "", who)
		self.assertRaises(frappe.PermissionError, enquiries.enquiries)
		frappe.set_user(STAFF)
		self.assertRaises(frappe.PermissionError, enquiries.enquiries)
		self.assertFalse(frappe.has_permission("Platform Enquiry", "read"))

		frappe.set_user(ADMIN)
		mine = [e for e in enquiries.enquiries()["enquiries"] if e.email == who]
		self.assertEqual([(e.person, e.status, e.plan) for e in mine], [("Ann", "New", "Agency")])
		self.assertNotIn("\x00", mine[0].message)
		enquiries.set_status(mine[0].name, "In talks")
		self.assertRaises(frappe.ValidationError, enquiries.set_status, mine[0].name, "Whatever")
		self.assertEqual(frappe.db.get_value("Platform Enquiry", mine[0].name, ["status", "handled_by"]), ("In talks", ADMIN))
		enquiries.remove(mine[0].name)

		# a flood is held to a few a person and so many an hour
		frappe.set_user("Guest")
		for _i in range(6):
			enquiries.enquire("Ann", who)
		self.assertEqual(frappe.db.count("Platform Enquiry", {"email": who}), enquiries.PER_EMAIL_A_DAY)
		with patch.object(enquiries, "PER_HOUR", 1):
			self.assertRaises(frappe.ValidationError, enquiries.enquire, "Bob", "other.visitor@example.com")
		frappe.set_user("Administrator")
		frappe.conf.primeos_platform = 0
		self.assertRaises(frappe.PermissionError, enquiries.enquire, "Ann", who)

	# ---- checks of each business ----
	FOUND = {
		"seconds": 9.5, "sample_data": True,
		"checks": [
			{"area": "Homes", "check": "One", "ok": True, "detail": "", "seconds": 0.1},
			{"area": "Sales", "check": "Two", "ok": False, "detail": "AGR-1, asked by someone@acme.test", "seconds": 0.2},
		],
	}

	def _next(self, hour):
		at = now_datetime().replace(hour=hour, minute=30)
		with patch.object(jobs, "now_datetime", lambda: at):
			return jobs.next_check()

	def _others_checked(self, *mine):
		"""Businesses already on this site have nothing due while this test runs."""
		for name in frappe.get_all("Tenant", filters={"name": ["not in", mine]}, pluck="name"):
			frappe.db.set_value("Tenant", name, {"checked_on": add_days(now_datetime(), 2), "check_wanted": 0})

	def test_each_running_business_is_checked_once_a_night_or_when_asked(self):
		one, two, off = self._live("one"), self._live("two"), self._ask("off")["site"]
		self._others_checked(one, two)
		self.assertIsNone(self._next(14))
		# by day only when asked, once
		checks.check_now(one)
		checks.check_now(one)
		self.assertEqual(frappe.db.count("Tenant Event", {"tenant": one, "action": "Asked for a check"}), 1)
		self.assertTrue(self._seen_check(one)["wanted"])
		got = self._next(14)
		self.assertEqual((got["site"], got["by_hand"]), (one, 1))
		self.assertIsNone(self._next(14))
		# at night one at a time, each once, whatever came of it
		frappe.db.set_value("Tenant", one, "checked_on", add_days(now_datetime(), -1))
		self.assertEqual({self._next(2)["site"], self._next(3)["site"]}, {one, two})
		self.assertIsNone(self._next(4))
		# one that is not running is not checked, and cannot be asked for
		self.assertRaises(frappe.ValidationError, checks.check_now, off)

	def _seen_check(self, site):
		return next(b for b in checks.overview() if b["site"] == site)

	def test_what_a_check_found_is_kept_and_read_by_a_platform_admin_only(self):
		site = self._live("acme")
		request = frappe.db.get_value("Tenant", site, "request_id")
		self.assertIsNone(self._seen_check(site)["last"])
		run = jobs.report_checks(site, result=self.FOUND, by_hand=1, request_id=request)["run"]
		seen = self._seen_check(site)
		self.assertEqual((seen["last"]["passed"], seen["last"]["failed"], seen["last"]["sample_data"]), (1, 1, 1))
		self.assertEqual(seen["last"]["checks"][1]["detail"], "AGR-1, asked by (email)")
		self.assertEqual(checks.read(run)["checks"], seen["last"]["checks"])
		jobs.report_checks(site, problem="It could not be asked.")
		self.assertEqual(self._seen_check(site)["last"]["problem"], "It could not be asked.")
		self.assertEqual(len(self._seen_check(site)["history"]), 2)
		self.assertTrue(jobs.report_checks(site, result=self.FOUND, request_id="another")["gone"])
		# written once: not edited afterwards
		self.assertRaises(frappe.PermissionError, frappe.get_doc("Tenant Check Run", run).save, ignore_permissions=True)
		with patch.object(jobs, "RUNS_KEPT", 1):
			jobs.report_checks(site, result=self.FOUND)
		self.assertEqual(frappe.db.count("Tenant Check Run", {"tenant": site}), 1)

		run = frappe.db.get_value("Tenant Check Run", {"tenant": site})
		calls = (checks.overview, lambda: checks.read(run), lambda: checks.check_now(site))
		generic = (
			lambda: frappe.get_list("Tenant Check Run"), lambda: frappe.get_doc("Tenant Check Run", run).check_permission("read"),
		)
		# on the platform's site: not without the role, and not even an admin through the Desk's own calls
		for user in (STAFF, "Guest"):
			frappe.set_user(user)
			for call in (*calls, *generic):
				self.assertRaises(frappe.PermissionError, call)
		frappe.set_user("Administrator")
		frappe.get_doc("User", STAFF).add_roles("System Manager")
		frappe.set_user(STAFF)
		for call in (*calls, *generic):
			self.assertRaises(frappe.PermissionError, call)
		# on a business's own site: nobody, whatever they are there, and nothing can be put there
		frappe.conf.primeos_platform = 0
		for user in (STAFF, ADMIN, "Administrator"):
			frappe.set_user(user)
			for call in calls:
				self.assertRaises(frappe.PermissionError, call)
		self.assertRaises(frappe.ValidationError, jobs.report_checks, site, result=self.FOUND)
		self.assertRaises(frappe.PermissionError, frappe.get_doc({"doctype": "Tenant Check Run", "tenant": site}).insert, ignore_permissions=True)
		for fn in (jobs.next_check, jobs.report_checks):
			self.assertNotIn(fn, frappe.whitelisted)

	def test_adopting_a_site_that_already_runs(self):
		frappe.set_user("Administrator")
		site = f"old.{DOMAIN}"
		self.assertTrue(jobs.adopt(site, "Old Business", abbr="OB", owners=["a@old.test"])["adopted"])
		self.assertFalse(jobs.adopt(site, "Old Business", abbr="OB")["adopted"])
		doc = frappe.get_doc("Tenant", site)
		self.assertEqual((doc.status, doc.owners[0].state), ("Live", "Added"))
		self.assertEqual([j for j in jobs.pending() if j["site"] == site], [])
		self.assertIn("users", jobs.site_stats())
		doc = frappe.get_doc("Tenant", site)
		self.assertEqual((doc.site_made, bool(doc.set_up_on)), (1, True))
		self.assertRaises(frappe.ValidationError, api.withdraw, site)  # it is a running business

		# The platform's own site, noted in its own list, is never suspended, given owners, or
		# worked on by the server. (Whatever this test site is called, it stands in as "here".)
		here = f"here.{DOMAIN}"
		jobs.adopt(here, "This Site", abbr="TS", owners=["a@here.test"])
		frappe.get_doc("Tenant", here).owners[0].db_set("state", "Waiting")
		self.assertEqual([j["kind"] for j in jobs.pending() if j["site"] == here], ["owners"])
		with patch.object(api, "this_site", return_value=here):
			self.assertRaises(frappe.ValidationError, api.set_wanted, here, "Suspended")
			self.assertRaises(frappe.ValidationError, api.add_owner, here, "b@here.test")
			self.assertRaises(frappe.ValidationError, api.new_link, here, "a@here.test")
			self.assertRaises(frappe.ValidationError, self._ask, "here")
			self.assertNotIn(here, [s["site"] for s in jobs.live_sites()])
			self.assertEqual([j for j in jobs.pending() if j["site"] == here], [])
			self.assertEqual(api.tenants()["this_site"], here)
