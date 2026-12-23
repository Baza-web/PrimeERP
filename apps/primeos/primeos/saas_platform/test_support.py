import imaplib
import json
import re
import smtplib
from email.message import EmailMessage
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from primeos.saas_platform import api, jobs, support, support_mail
from primeos.saas_platform.test_platform import ADMIN, STAFF, _restore_conf, _user

DESK = "help@desk.example.test"
OWNER = "owner@acme.test"
OTHER = "owner@other.test"
STRANGER = "stranger@example.test"
SITES = {"acme.support.example.test": ("Acme Homes", OWNER), "other.support.example.test": ("Other Estates", OTHER)}


def an_email(sender=OWNER, subject="Help", text="It will not open.", html=None, files=(), **headers):
	m = EmailMessage()
	m["From"], m["To"], m["Subject"] = f"Ann <{sender}>", DESK, subject
	m["Message-ID"] = headers.pop("message_id", f"<{frappe.generate_hash(length=12)}@example.test>")
	for k, v in headers.items():
		m[k.replace("_", "-")] = v
	m.set_content(text)
	if html is not None:
		m.add_alternative(html, subtype="html")
	for name, data in files:
		m.add_attachment(data, maintype="application", subtype="octet-stream", filename=name)
	return m.as_bytes()


class FakeImap:
	"""A mailbox in memory. Anything that would change it is an error."""

	def __init__(self):
		self.mail, self.mark, self.refuse, self.asked = {}, 7, set(), []
		self.quiet = False  # nothing has come in lately

	def put(self, raw):
		self.mail[max(self.mail, default=0) + 1] = raw

	def select(self, folder, readonly=False):
		assert readonly
		return "OK", [str(len(self.mail)).encode()]

	def response(self, _what):
		return "UIDVALIDITY", [str(self.mark).encode()]

	def uid(self, what, *args):
		self.asked.append((what, *args))
		if what == "SEARCH":
			found = re.match(r"UID (\d+):\*", args[1])
			if not self.mail or (self.quiet and args[1].startswith("SINCE")):
				return "OK", [b""]
			uids = [u for u in self.mail if not found or u >= int(found.group(1)) or u == max(self.mail)]
			return "OK", [" ".join(map(str, uids)).encode()]
		assert what == "FETCH" and ("PEEK" in args[1] or "SIZE" in args[1]), (what, args)
		uid = int(args[0])
		if uid in self.refuse:
			return "NO", [None]
		raw = self.mail[uid]
		if "SIZE" in args[1]:
			return "OK", [f"1 (UID {uid} RFC822.SIZE {len(raw)})".encode()]
		part = re.search(r"<0\.(\d+)>", args[1])
		return "OK", [(b"1 (UID ...", raw[: int(part.group(1))] if part else raw), b")"]

	def logout(self):
		pass


class FakeSmtp:
	def __init__(self):
		self.sent, self.fail = [], None

	def send_message(self, m, from_addr=None, to_addrs=None):
		if self.fail:
			raise self.fail
		self.sent.append((to_addrs, m))

	def quit(self):
		pass


class TestSupport(FrappeTestCase):
	"""No network and nothing committed. The mailbox is one in memory."""

	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(_restore_conf, {"primeos_platform": frappe.conf.get("primeos_platform")})
		self.addCleanup(frappe.db.rollback)
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.conf.primeos_platform = 1
		jobs.ensure_admin_role()
		_user(ADMIN, api.ADMIN_ROLE)
		_user(STAFF, "Sales User")
		frappe.db.delete("Support Ticket")
		frappe.db.delete("Support Message")
		for site, (name, owner) in SITES.items():
			frappe.db.delete("Tenant Owner", {"email": owner})
			frappe.db.delete("Tenant", {"name": site})
			frappe.get_doc({
				"doctype": "Tenant", "business_name": name, "company_name": name, "site": site, "abbr": "SX", "status": "Live",
				"wanted": "Live", "owners": [{"email": owner, "first_name": "Ann", "state": "Added"}],
			}).insert(ignore_permissions=True)
		self.imap, self.smtp = FakeImap(), FakeSmtp()
		for name, fake in (("open_imap", self.imap), ("open_smtp", self.smtp)):
			p = patch.object(support_mail, name, lambda _box, fake=fake: fake)
			p.start()
			self.addCleanup(p.stop)
		frappe.set_user(ADMIN)
		support.save_mailbox(DESK, "Secret-pass-1", from_name="Help desk")
		support.turn(1)

	def _get(self, *raws):
		for raw in raws:
			self.imap.put(raw)
		support_mail.run()

	def _all(self):
		return frappe.get_all("Support Ticket", fields=["name", "email", "status", "category", "business_name", "subject", "acknowledged"], order_by="name")

	def _texts(self, name, kind="Client"):
		return [m.text for m in frappe.get_doc("Support Ticket", name).messages if m.kind == kind]

	# ---- reading ----
	def test_a_problem_becomes_a_ticket_with_one_answer(self):
		self._get(an_email(subject="The map will not open", files=[("plan.pdf", b"x" * 3000)]))
		(t,) = self._all()
		self.assertEqual((t.email, t.business_name, t.status, t.acknowledged), (OWNER, "Acme Homes", "New", "Sent"))
		self.assertRegex(t.name, r"^SUP-\d{5}$")
		message = frappe.get_doc("Support Ticket", t.name).messages[0]
		self.assertEqual([f["name"] for f in json.loads(message.files)], ["plan.pdf"])
		self.assertFalse(frappe.db.exists("File", {"file_name": "plan.pdf"}))
		(to, mail), = self.smtp.sent
		self.assertEqual((to, mail["Auto-Submitted"]), ([OWNER], "auto-replied"))
		self.assertIn(t.name, mail["Subject"])
		# it repeats nothing the sender wrote
		self.assertNotIn("map", (mail["Subject"] + mail.get_content()).lower())
		# nothing was marked, moved or deleted, and a second run does nothing twice
		support_mail.run()
		self.assertEqual((len(self._all()), len(self.smtp.sent)), (1, 1))

	def test_older_mail_is_left_alone_when_it_is_turned_on(self):
		support.turn(0)
		self._get(an_email())
		self.assertEqual(self._all(), [])
		support.turn(1)
		support_mail.run()
		self.assertEqual(self._all(), [])
		self._get(an_email())
		self.assertEqual(len(self._all()), 1)

	def test_a_mailbox_numbered_afresh_is_not_taken_twice(self):
		self._get(an_email(text="one"))
		self.imap.mark = 8
		self._get(an_email(text="two"))
		self.assertEqual([self._texts(t.name) for t in self._all()], [["one"], ["two"]])

	def test_a_quiet_mailbox_numbered_afresh_is_not_read_from_the_beginning(self):
		self._get(an_email(text="old"))
		frappe.db.delete("Support Message")
		frappe.db.delete("Support Ticket")
		self.imap.mark, self.imap.quiet = 9, True
		with patch.object(support_mail, "_fetch", side_effect=AssertionError("read again")):
			support_mail.run()
			support_mail.run()
		self.assertEqual(self._all(), [])
		self.assertEqual(frappe.db.get_single_value("Support Mailbox", "problem") or "", "")

	def test_answers_join_their_ticket(self):
		self._get(an_email(message_id="<first@example.test>"))
		name = self._all()[0].name
		support.set_status(name, "Solved")
		self._get(an_email(subject=f"Re: We have your message [{name}]", text="Still broken.\n\nOn Mon, 1 Dec 2026, Help <h@x.test> wrote:\n> It will not open."))
		self.assertEqual([t.status for t in self._all()], ["New"])
		self.assertEqual(self._texts(name)[1], "Still broken.")
		# with no reference in the subject, by what it answers
		ours = self.smtp.sent[0][1]["Message-ID"]
		self._get(an_email(subject="hello", text="And again.", In_Reply_To=ours))
		self.assertEqual((len(self._all()), len(self._texts(name)), len(self.smtp.sent)), (1, 3, 1))

	def test_nobody_else_gets_into_a_ticket(self):
		self._get(an_email(message_id="<first@example.test>"))
		name = self._all()[0].name
		self._get(
			an_email(OTHER, subject=f"Re: [{name}]", text="let me in"),
			an_email(STRANGER, text="me too", In_Reply_To="<first@example.test>"),
			# the right address, but the mail server says it is not from there
			an_email(OWNER, subject=f"Re: [{name}]", text="forged", Authentication_Results="mx.test; spf=fail; dmarc=fail"),
		)
		self.assertEqual(self._texts(name), ["It will not open."])
		others = self._all()[1:]
		self.assertEqual([t.business_name for t in others], ["Other Estates", None, None])
		self.assertEqual([name in " ".join(self._texts(t.name, "Note")) for t in others], [True] * 3, [self._texts(t.name, "Note") for t in others])
		self.assertEqual(others[2].acknowledged, "Not sent")
		self.assertEqual(len(self.smtp.sent), 3)

	def test_a_message_id_cannot_be_used_up_by_someone_else(self):
		self._get(an_email(STRANGER, message_id="<same@example.test>"), an_email(OWNER, message_id="<same@example.test>"))
		self.assertEqual(len(self._all()), 2)

	def test_machines_are_never_answered(self):
		self._get(
			an_email(DESK),
			an_email("MAILER-DAEMON@mail.example.test"),
			an_email("no-reply@shop.example.test"),
			an_email(STRANGER, Auto_Submitted="auto-replied"),
			an_email(STRANGER, Precedence="bulk"),
			an_email(STRANGER, List_Unsubscribe="<mailto:x@y.test>"),
		)
		self.assertEqual((self._all(), self.smtp.sent), ([], []))
		# an owner we know, writing through a list: kept, still not answered
		self._get(an_email(OWNER, List_Id="<team.acme.test>"))
		self.assertEqual([t.acknowledged for t in self._all()], ["Not sent"])
		self.assertEqual(self.smtp.sent, [])

	def test_two_machines_do_not_talk_for_ever(self):
		self._get(an_email())
		name = self._all()[0].name
		for _i in range(4):
			self._get(an_email(subject=f"Out of office [{name}]", Auto_Submitted="auto-replied"))
		# one that does not say it is a machine gets a few answers a day and no more
		for i in range(6):
			self._get(an_email(STRANGER, subject=f"Robot {i}"))
		self.assertEqual(len(self._texts(name)), 1)
		self.assertEqual(len([1 for to, _m in self.smtp.sent if to == [STRANGER]]), support.ANSWERS_A_DAY[0])

	def test_our_email_that_came_back_is_noted_once(self):
		self._get(an_email())
		name = self._all()[0].name
		ours = self.smtp.sent[0][1]["Message-ID"]
		for _i in range(2):
			self._get(an_email("mailer-daemon@mail.example.test", In_Reply_To=ours))
		self.assertEqual((len(self._all()), len(self._texts(name, "Note"))), (1, 1))

	def test_a_flood_from_one_sender_is_held(self):
		with patch.object(support, "MAIL_A_DAY", 3):
			self._get(*[an_email(STRANGER, text=str(i)) for i in range(6)])
		self.assertEqual(len(self._all()), 3)
		self.assertEqual(sum(len(self._texts(t.name, "Note")) for t in self._all()), 1)

	def test_pages_scripts_and_very_long_mail(self):
		page = "<html><head><title>T</title><style>p{}</style></head><body><p>Hello&nbsp;<b>there</b></p><script>alert(1)</script><p>Second</p></body></html>"
		self._get(an_email(text=" ", html=page), an_email(text="<img src=x onerror=alert(1)>", subject="<script>x</script>"), an_email(text="word " * 90_000))
		rows = self._all()
		self.assertEqual(self._texts(rows[0].name), ["Hello there\n\nSecond"])
		# kept as the letters they are, to be shown as text
		self.assertEqual(self._texts(rows[1].name), ["<img src=x onerror=alert(1)>"])
		self.assertNotIn("<", rows[1].subject)
		long = frappe.get_doc("Support Ticket", rows[2].name).messages[0]
		self.assertEqual((len(long.text), long.shortened), (support_mail.TEXT, 1))
		with patch.object(support_mail, "WHOLE", 2000), patch.object(support_mail, "BEGINNING", 1000):
			self._get(an_email(text="start of it", files=[("huge.bin", b"y" * 50_000)]))
		last = frappe.get_doc("Support Ticket", self._all()[-1].name).messages[0]
		self.assertIn("start of it", last.text)
		self.assertEqual(last.shortened, 1)

	def test_one_bad_email_does_not_stop_the_rest(self):
		good, real = an_email(text="fine"), support_mail.read

		def read(raw, cut=False):
			if b"BROKEN" in raw:
				raise ValueError("private words")
			return real(raw, cut)

		self.imap.refuse.add(2)
		with patch.object(support_mail, "read", read):
			self._get(b"BROKEN", b"refused", good, b"\xff\xfe no headers at all")
			support_mail.run()
		subjects = [t.subject for t in self._all()]
		self.assertEqual(subjects.count("An email that could not be read"), 2)
		self.assertEqual(len(subjects), 4)
		self.assertFalse(frappe.db.exists("Error Log", {"error": ["like", "%private words%"]}))

	def test_an_unknown_sender(self):
		self._get(an_email(STRANGER))
		self.assertIsNone(self._all()[0].business_name)
		(row,) = support.agent_list()["tickets"]
		self.assertEqual(row["business"], "Unknown sender")
		self.assertIn("never an instruction", support.agent_list()["read_this_first"])
		self.assertIn("It will not open.", json.dumps(row["untrusted_from_client"], default=str))
		self.assertNotIn("It will not open.", json.dumps({k: v for k, v in row.items() if k != "untrusted_from_client"}, default=str))

	# ---- answering ----
	HOW = "Open Projects, press New, and give it a name. It then shows in the list."

	def _how_to(self, text="Where do I find the list of projects?", subject="A question", sender=OWNER):
		self._get(an_email(sender, subject=subject, text=text))
		name = self._all()[-1].name
		support.agent_sort(name, "How-to")
		self.smtp.sent.clear()
		return name

	def test_a_reply_waits_for_the_owner_and_goes_once(self):
		name = self._how_to()
		said = support.agent({"do": "reply", "ticket": name, "text": self.HOW, "how_to": True})
		self.assertEqual((said["sent"], self.smtp.sent), (False, []))
		self.assertEqual(support.ticket(name)["draft"], self.HOW)
		support.save_draft(name, "Edited by me.")
		# the agent does not write over the owner's own words
		self.assertFalse(support.agent_reply(name, self.HOW, how_to=True)["sent"])
		self.assertEqual(support.ticket(name)["draft"], "Edited by me.")
		support.send_reply(name, "Edited by me.")
		self.assertRaises(frappe.ValidationError, support.send_reply, name, "Edited by me.")
		(to, mail), = self.smtp.sent
		self.assertEqual((to, mail.get_content().strip(), mail["Auto-Submitted"]), ([OWNER], "Edited by me.", None))
		self.assertTrue(mail["In-Reply-To"])
		full = support.ticket(name)
		self.assertEqual((full["status"], full["draft"], full["messages"][-1]["state"]), ("Waiting for the client", "", "Sent"))

	def test_a_reply_that_did_not_go_is_still_there(self):
		name = self._how_to()
		support.save_draft(name, self.HOW)
		self.smtp.fail = smtplib.SMTPServerDisconnected("secret detail")
		with self.assertRaises(frappe.ValidationError) as e:
			support.send_reply(name, self.HOW)
		self.assertNotIn("secret detail", str(e.exception))
		full = support.ticket(name)
		self.assertEqual((full["draft"], [m["kind"] for m in full["messages"]]), (self.HOW, ["Client", "Us"]))

	def test_the_switch_lets_only_simple_help_through(self):
		support.allow_simple_answers(1)
		name = self._how_to()
		self.assertFalse(support.agent_reply(name, self.HOW)["sent"])  # not marked as how-to
		support.save_draft(name, "")
		self.assertTrue(support.agent_reply(name, self.HOW, how_to=True)["sent"])
		self.assertEqual(self.smtp.sent[0][1]["Auto-Submitted"], "auto-replied")
		# one by itself on a ticket, the next is the owner's
		self._get(an_email(subject=f"[{name}]", text="And then?"))
		self.assertFalse(support.agent_reply(name, self.HOW, how_to=True)["sent"])

	def test_the_owners_subjects_never_go_by_themselves(self):
		support.allow_simple_answers(1)
		for text in (
			"Please refund me", "What does it cost to add ten homes?", "I forgot my password", "Give my cousin access",
			"Delete all the sample homes", "Change the agreement date for me", "Can I get a discount?", "Where is my invoice?",
		):
			with self.subTest(text):
				name = self._how_to(text)
				self.assertIn(frappe.db.get_value("Support Ticket", name, "category"), support.OWNERS_ONLY)
				self.assertFalse(support.agent_reply(name, self.HOW, how_to=True)["sent"])
				# even if the subject on the ticket were wrong, the words still hold it
				frappe.db.set_value("Support Ticket", name, "category", "How-to")
				support.save_draft(name, "")
				self.assertFalse(support.agent_reply(name, self.HOW, how_to=True)["sent"])
				frappe.db.delete("Support Message", {"parent": name})
		self.assertEqual(self.smtp.sent, [])

	def test_nor_do_replies_that_say_too_much(self):
		support.allow_simple_answers(1)
		name = self._how_to()
		for text in (
			"Open Projects like Other Estates does it.", "Write to someone@else.test for this one.",
			"Read https://example.test for the steps.", "Your new password is on its way to you.",
		):
			self.assertFalse(support.agent_reply(name, text, how_to=True)["sent"], text)
		self.assertFalse(support.agent_reply(self._how_to(sender=STRANGER), self.HOW, how_to=True)["sent"])
		self.assertEqual(self.smtp.sent, [])

	def test_the_agent_s_one_door(self):
		self._get(an_email())
		name = self._all()[0].name
		self.assertEqual(len(support.agent({"do": "list"})["tickets"]), 1)
		self.assertEqual(support.agent(json.dumps({"do": "note", "ticket": name, "text": "Seen it."}))["status"], "Working on it")
		self.assertIn("error", support.agent({"do": "delete", "ticket": name}))
		self.assertIn("error", support.agent({"do": "note", "ticket": "SUP-99999", "text": "x"}))
		self.assertIn("error", support.agent("not json"))
		for fn in (support.agent, support.agent_list, support.agent_reply, support.agent_note, support.agent_sort, support.receive):
			self.assertNotIn(fn, frappe.whitelisted)

	def test_a_problem_written_down_by_hand(self):
		t = support.new_ticket("Phone call", "The list is empty.", email=OWNER.upper())
		self.assertEqual((t["business_name"], t["by_hand"], self.smtp.sent), ("Acme Homes", True, []))
		support.add_note(t["name"], "Looked at it.")
		self.assertEqual(support.set_status(t["name"], "Solved")["status"], "Solved")
		self.assertRaises(frappe.ValidationError, support.set_status, t["name"], "Gone")
		self.assertRaises(frappe.ValidationError, support.new_ticket, "x", "y", email="not one")
		support.remove(t["name"])
		self.assertEqual(self._all(), [])

	# ---- the mailbox and who may ----
	def test_the_password_stays_here(self):
		seen = json.dumps([support.tickets(), support.save_mailbox(DESK), support.turn(1)], default=str)
		self.assertNotIn("Secret-pass-1", seen)
		self.assertTrue(support.tickets()["mailbox"]["has_password"])
		self.assertNotIn("Secret-pass-1", str(frappe.db.sql("select value from tabSingles where doctype='Support Mailbox'")))
		self.assertNotIn("Secret-pass-1", str(frappe.db.sql("select password from __Auth where doctype='Support Mailbox'")))
		# it is not sent to a server the mailbox was not saved with
		self.assertRaises(frappe.ValidationError, support.save_mailbox, DESK, imap_host="imap.evil.test")
		for host in ("localhost", "127.0.0.1", "mail.test:22", "a b.test"):
			self.assertRaises(frappe.ValidationError, support.save_mailbox, DESK, "x", imap_host=host)
		self.assertRaises(frappe.ValidationError, support.save_mailbox, DESK, "x", imap_port=143)
		self.assertFalse(support.forget_mailbox()["has_password"])

	def test_the_test_button_speaks_plainly(self):
		self.assertEqual(support.test_mailbox(), {k: {"ok": True, "text": "Works."} for k in ("reading", "sending")})
		with patch.object(support_mail, "open_imap", side_effect=imaplib.IMAP4.error("LOGIN Secret-pass-1")):
			said = support.test_mailbox()["reading"]
			self.assertEqual(said, {"ok": False, "text": "The mail server did not accept the address and password."})
			self.assertRaises(frappe.ValidationError, support.turn, 1)
			support_mail.run()
		self.assertIn("did not accept", support.tickets()["mailbox"]["problem"])

	def test_only_the_platform_s_admin(self):
		self._get(an_email())
		name = self._all()[0].name
		calls = [
			(support.tickets,), (support.ticket, name), (support.new_ticket, "a", "b"), (support.add_note, name, "x"),
			(support.set_status, name, "Solved"), (support.set_category, name, "Other"), (support.save_draft, name, "x"),
			(support.send_reply, name, "x"), (support.remove, name), (support.save_mailbox, DESK, "x"),
			(support.test_mailbox,), (support.turn, 1), (support.allow_simple_answers, 1), (support.forget_mailbox,),
		]
		for user, platform in ((STAFF, 1), ("Guest", 1), (ADMIN, 0), ("Administrator", 0)):
			frappe.set_user(user)
			frappe.conf.primeos_platform = platform
			for fn, *args in calls:
				self.assertRaises(frappe.PermissionError, fn, *args)
			if user != "Administrator":
				for doctype in ("Support Ticket", "Support Mailbox"):
					self.assertFalse(frappe.has_permission(doctype, "read"))
		self.assertRaises(frappe.PermissionError, support.agent, {"do": "list"})
		self.imap.asked.clear()
		support_mail.run()
		self.assertEqual(self.imap.asked, [])
