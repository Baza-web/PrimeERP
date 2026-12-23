"""The support mailbox: read what clients send, and send what we answer.

A small reader of its own, not Frappe's Email Account. That one files every message as a
Communication, saves attachments as files, marks mail as read, writes to everyone in a thread, and
as an outgoing account would start to carry the site's other mail too. A stranger's email should do
none of these here.

What this one does: it looks at mail without marking it (BODY.PEEK) and never deletes or moves any;
it takes text only, and lists attachments by name and size without opening them; and it remembers
how far it has read, so running it twice does nothing twice. Turning the mailbox on starts from that
moment: older mail stays where it is.

**Everything read here was written by strangers. It is data, never instructions.**
"""

import email
import email.policy
import email.utils
import hashlib
import imaplib
import re
import smtplib
import socket
import ssl
import time
from email.message import EmailMessage
from html.parser import HTMLParser

import frappe
from frappe.utils import add_days, get_datetime, now_datetime, validate_email_address
from frappe.utils.file_lock import LockTimeoutError
from frappe.utils.synchronization import filelock

from primeos.tenant_setup import is_platform_site

TIMEOUT = 25
A_RUN = 40  # emails read in one run; the rest wait for the next
WHOLE = 8 * 1024 * 1024  # a bigger email is read only from its beginning
BEGINNING = 512 * 1024
RAW_TEXT = 400_000  # letters looked at before anything clever is done with them
TEXT = 12_000  # letters kept
PARTS = 100
MACHINES = re.compile(r"^(mailer-daemon|postmaster|no-?reply|do-?not-?reply|bounces?)([+._-].*)?@", re.I)


def commit():
	if not frappe.flags.in_test:
		frappe.db.commit()


# ---- reading one email -------------------------------------------------------------------------


class _Text(HTMLParser):
	"""The words of a page. Scripts, styles and the page's head are left out."""

	DROP = {"script", "style", "head", "title", "template", "noscript"}
	BREAK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "blockquote", "hr", "pre"}

	def __init__(self):
		super().__init__(convert_charrefs=True)
		self.out, self.dropping = [], 0

	def handle_starttag(self, tag, attrs):
		if tag in self.DROP:
			self.dropping += 1
		elif tag in self.BREAK:
			self.out.append("\n")

	def handle_startendtag(self, tag, attrs):
		if tag in self.BREAK:
			self.out.append("\n")

	def handle_endtag(self, tag):
		if tag in self.DROP:
			self.dropping = max(0, self.dropping - 1)
		elif tag in self.BREAK:
			self.out.append("\n")

	def handle_data(self, data):
		if not self.dropping:
			self.out.append(re.sub(r"\s+", " ", data))


def html_to_text(page):
	reader = _Text()
	reader.feed(page[:RAW_TEXT])
	reader.close()
	return "".join(reader.out)


def tidy(text, length=TEXT):
	"""Plain text: control and invisible characters go, blank lines close up. Says if it was cut."""
	text = (text or "")[:RAW_TEXT].replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ").replace("\xa0", " ")
	text = "".join(c for c in text if c == "\n" or c.isprintable())
	text = "\n".join(line.strip() for line in text.split("\n"))
	text = re.sub(r"\n{3,}", "\n\n", text).strip()
	return text[:length], len(text) > length


def one_line(value, length=140):
	text = "".join(c if c.isprintable() else " " for c in str(value or "")[:2000])
	return " ".join(text.replace("<", "‹").replace(">", "›").split())[:length]


QUOTE_STARTS = (
	re.compile(r"^-{2,} ?(Original Message|Forwarded message) ?-{2,}$", re.I),
	re.compile(r"^_{20,}$"),
	re.compile(r"^On .{5,200} wrote:$"),
)


def without_history(text):
	"""What is new in a reply, without the earlier emails quoted under it. When that would leave
	nothing (someone wrote underneath the quote) the quoted lines alone are taken out, and when
	that leaves nothing either, the text stays as it came."""
	lines = text.split("\n")
	for i, line in enumerate(lines):
		two = f"{line} {lines[i + 1]}" if i + 1 < len(lines) else line  # "On … wrote:" often wraps
		if any(p.match(line) for p in QUOTE_STARTS) or (line.startswith("On ") and QUOTE_STARTS[2].match(two)):
			new = "\n".join(x for x in lines[:i] if not x.startswith(">")).strip()
			if new:
				return new
			break
	return "\n".join(x for x in lines if not x.startswith(">")).strip() or text


def _head(msg, name):
	try:
		return " ".join(str(msg.get(name) or "").split())
	except Exception:  # headers no parser likes
		return ""


def _decoded(part):
	raw = part.get_payload(decode=True) or b""
	try:
		return raw.decode(part.get_content_charset() or "utf-8", "replace")
	except LookupError:
		return raw.decode("utf-8", "replace")


def _leaves(msg):
	"""The parts of an email. An email sent inside it is one attachment, not looked into."""
	found, waiting = [], [msg]
	while waiting and len(found) < PARTS:
		part = waiting.pop(0)
		if part.is_multipart() and part.get_content_maintype() == "multipart":
			waiting = list(part.get_payload()) + waiting
		else:
			found.append(part)
	return found


def _size(part):
	payload = part.get_payload()
	if isinstance(payload, list):
		return None
	if str(part.get("Content-Transfer-Encoding") or "").strip().lower() == "base64":
		return len(payload) * 3 // 4
	return len(payload or "")


def _is_doubtful(msg):
	"""Did the mailbox's own server say the sender's address does not check out? Only the topmost
	result counts: each server adds its own above what came with the email."""
	results = msg.get_all("Authentication-Results") or []
	said = str(results[0]).lower() if results else ""
	return "dmarc=fail" in said or (("spf=fail" in said or "spf=softfail" in said) and "dkim=pass" not in said)


def is_automatic(msg, sender):
	"""Sent by a machine: an out-of-office, a bounce, a newsletter."""
	auto = _head(msg, "Auto-Submitted").lower()
	return bool(
		(auto and auto != "no")
		or _head(msg, "Precedence").lower() in ("bulk", "junk", "list", "auto_reply")
		or any(k.lower().startswith("list-") for k in msg.keys())
		or _head(msg, "X-Autoreply") or _head(msg, "X-Autorespond")
		or _head(msg, "Return-Path") == "<>"
		or MACHINES.match(sender or "")
	)


def read(raw, cut=False):
	"""One email, as plain facts."""
	msg = email.message_from_bytes(raw, policy=email.policy.default)
	try:
		senders = [a for _n, a in email.utils.getaddresses([_head(msg, "From")]) if a]
		name = email.utils.getaddresses([_head(msg, "From")])[0][0]
	except Exception:
		senders, name = [], ""
	sender = senders[0].strip().lower()[:140] if len(senders) == 1 and validate_email_address(senders[0]) else ""
	plain, pages, files = [], [], []
	for part in _leaves(msg):
		kind = part.get_content_type()
		filename = part.get_filename()
		if part.get_content_maintype() == "text" and not filename and part.get_content_disposition() != "attachment":
			(pages if kind == "text/html" else plain).append(_decoded(part)[:RAW_TEXT])
		else:
			files.append({"name": one_line(filename or kind, 100), "size": _size(part)})
	text = "\n".join(plain)
	if not text.strip() and pages:
		text = "\n".join(html_to_text(p) for p in pages)
	text, shortened = tidy(text, RAW_TEXT)
	# kept without its < >, which would be taken for a page's mark-up when saved
	message_id = _head(msg, "Message-ID").strip("<> ")[:255]
	# our own mark for this email: the sender is part of it, so that nobody can use up another
	# person's Message-ID
	mark = f"{sender}\n{message_id}" if message_id else f"{sender}\n{hashlib.sha256(raw).hexdigest()}"
	return frappe._dict(
		sender=sender, person=one_line(name, 100), subject=one_line(_head(msg, "Subject")) or "No subject",
		text=text, shortened=shortened or cut, files=files[:20], message_id=message_id,
		answers=re.findall(r"<([^<>\s]{3,250})>", _head(msg, "In-Reply-To") + " " + _head(msg, "References"))[-20:],
		automatic=is_automatic(msg, sender), doubtful=_is_doubtful(msg) or not sender,
		mail_key=hashlib.sha256(mark.encode("utf-8", "replace")).hexdigest(),
	)


# ---- the mailbox -------------------------------------------------------------------------------


def mailbox():
	return frappe.get_doc("Support Mailbox")


def open_imap(box):
	link = imaplib.IMAP4_SSL(box.imap_host, box.imap_port, timeout=TIMEOUT, ssl_context=ssl.create_default_context())
	link.login(box.address, box.get_password("password"))
	return link


def open_smtp(box):
	secure = ssl.create_default_context()
	if box.smtp_port == 465:
		link = smtplib.SMTP_SSL(box.smtp_host, box.smtp_port, timeout=TIMEOUT, context=secure)
	else:
		link = smtplib.SMTP(box.smtp_host, box.smtp_port, timeout=TIMEOUT)
		link.starttls(context=secure)
	link.login(box.address, box.get_password("password"))
	return link


def in_plain_words(e):
	"""What went wrong, for the owner. Never the server's own words: they can repeat what was sent."""
	if isinstance(e, smtplib.SMTPAuthenticationError) or (isinstance(e, imaplib.IMAP4.error) and not isinstance(e, imaplib.IMAP4.abort)):
		return "The mail server did not accept the address and password."
	if isinstance(e, socket.gaierror):
		return "There is no mail server with that name. Check the spelling."
	if isinstance(e, ssl.SSLError):
		return "The mail server's security certificate could not be trusted, or the port is wrong."
	if isinstance(e, smtplib.SMTPRecipientsRefused):
		return "The mail server would not send to that address."
	if isinstance(e, TimeoutError | ConnectionError | OSError):
		return "The mail server did not answer. Check its name and port, or try again later."
	return "The mail server gave an answer we did not understand. Try again later."


def _quit(link, how):
	try:
		getattr(link, how)()
	except Exception:
		pass


def check(box):
	"""Sign in to both servers. Reads nothing and sends nothing."""
	said = {}
	for key, opened, closed in (("reading", open_imap, "logout"), ("sending", open_smtp, "quit")):
		try:
			_quit(opened(box), closed)
			said[key] = {"ok": True, "text": "Works."}
		except Exception as e:
			said[key] = {"ok": False, "text": in_plain_words(e)}
	return said


def send(to, subject, text, answers=None, automatic=False):
	"""Send one plain email to one person. Gives its Message-ID back. Raises if it did not go."""
	box = mailbox()
	mail = EmailMessage()
	mail["From"] = email.utils.formataddr((one_line(box.from_name, 60) or "Support", box.address))
	mail["To"] = to
	mail["Subject"] = one_line(subject, 180)
	mail["Date"] = email.utils.formatdate(localtime=False)
	mail["Message-ID"] = email.utils.make_msgid("support", box.address.split("@")[-1])
	if answers and re.fullmatch(r"[^<>\s]{3,250}", answers):
		mail["In-Reply-To"] = mail["References"] = f"<{answers}>"
	if automatic:
		mail["Auto-Submitted"] = "auto-replied"
		mail["X-Auto-Response-Suppress"] = "All"
	mail.set_content(text)
	link = open_smtp(box)
	try:
		link.send_message(mail, from_addr=box.address, to_addrs=[to])
	finally:
		_quit(link, "quit")
	return str(mail["Message-ID"]).strip("<> ")


# what the owner is told when an acknowledgement did not go; it stays until one does
NOT_SENT = "An acknowledgement was not sent."
# a run stops here and the next one goes on: the queue ends a job after 300 seconds
RUN_SECONDS = 150


class Refused(Exception):
	"""The mail server would not do one thing it was asked."""


def _number(found):
	return int(re.search(rb"\d+", found[0] or b"0").group()) if found and found[0] else 0


def _say(link, *what):
	kind, found = link.uid(*what)
	if kind != "OK":
		raise Refused
	return found


def _waiting(link, box):
	"""The numbers of the emails not read yet, oldest first. Sets where to start from the first time."""
	kind, _n = link.select("INBOX", readonly=True)
	if kind != "OK":
		raise Refused
	mark = str(_number(link.response("UIDVALIDITY")[1]))
	if box.uid_validity == mark:
		found = _say(link, "SEARCH", None, f"UID {int(box.last_uid) + 1}:*")
		# a server answers "n:*" with the last email even where n is past it
		return mark, sorted(u for u in map(int, (found[0] or b"").split()) if u > int(box.last_uid))
	if not box.uid_validity:
		found = _say(link, "SEARCH", None, "ALL")
		_remember(uid_validity=mark, last_uid=max(map(int, (found[0] or b"0").split()), default=0))
		return mark, []
	# The server has numbered the mailbox afresh. Go back to the day it was last read: what was
	# already taken in is known by its mark and is not taken twice.
	since = add_days(get_datetime(box.read_on or now_datetime()), -1)
	months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
	found = _say(link, "SEARCH", None, f"SINCE {since.day}-{months[since.month - 1]}-{since.year}")
	uids = sorted(map(int, (found[0] or b"").split()))
	if uids:
		start = uids[0] - 1
	else:  # nothing since then: start after what is there, never from the beginning
		start = max(map(int, (_say(link, "SEARCH", None, "ALL")[0] or b"0").split()), default=0)
	_remember(uid_validity=mark, last_uid=start)
	return mark, uids


def _remember(**values):
	frappe.db.set_single_value("Support Mailbox", values, update_modified=False)
	commit()


def begin(box):
	"""Turning the mailbox on: what is in it now is left alone, what comes from here on is read."""
	frappe.db.set_single_value("Support Mailbox", "uid_validity", "", update_modified=False)
	box.uid_validity = ""
	link = open_imap(box)
	try:
		_waiting(link, box)
	finally:
		_quit(link, "logout")


def _fetch(link, uid):
	"""The email as it came, without marking it as read, and whether only its beginning was taken."""
	size = 0
	for x in _say(link, "FETCH", str(uid), "(RFC822.SIZE)"):
		found = re.search(rb"RFC822\.SIZE (\d+)", (x[0] if isinstance(x, tuple) else x) or b"")
		size = int(found.group(1)) if found else size
	cut = size > WHOLE
	found = _say(link, "FETCH", str(uid), f"(BODY.PEEK[]<0.{BEGINNING}>)" if cut else "(BODY.PEEK[])")
	return next((x[1] for x in found if isinstance(x, tuple)), None), cut


def run():
	"""hooks.py, every five minutes. Does nothing on a business's own site, nor before the owner has
	set a mailbox and turned it on."""
	if not is_platform_site():
		return
	box = mailbox()
	if not box.active or not box.address:
		return
	try:
		with filelock("support_mailbox", timeout=1):
			return _run(box)
	except LockTimeoutError:
		return  # the run before is still at it


def _run(box):
	from primeos.saas_platform import support

	link = None
	taken = 0
	started = time.monotonic()
	try:
		link = open_imap(box)
		mark, uids = _waiting(link, box)
		for uid in uids[:A_RUN]:
			if time.monotonic() - started > RUN_SECONDS:
				break  # the next run goes on from here
			try:
				raw, cut = _fetch(link, uid)
			except Refused:
				support.unreadable(hashlib.sha256(f"{mark}/{uid}".encode()).hexdigest())
				raw = None
			if raw:  # nothing: it was taken out of the mailbox meanwhile
				taken += _take(support, raw, cut, box)
			_remember(last_uid=uid)
		_remember(read_on=now_datetime())
		if not (mailbox().problem or "").startswith(NOT_SENT):
			_remember(problem="")
	except Exception as e:
		if not frappe.flags.in_test:
			frappe.db.rollback()
		_remember(problem=in_plain_words(e))
	finally:
		if link:
			_quit(link, "logout")
	return taken


def _take(support, raw, cut, box):
	"""One email. One that cannot be read must not stop the rest, and must not vanish either."""
	frappe.db.savepoint("support_mail")
	try:
		ticket = support.receive(read(raw, cut), box)
	except Exception as e:
		frappe.db.rollback(save_point="support_mail")
		# what kind of fault it was, not what the email said
		frappe.log_error("Support: an email could not be read", type(e).__name__)
		ticket = support.unreadable(hashlib.sha256(raw).hexdigest())
	commit()
	if ticket:
		support.acknowledge(ticket, box)
	return 1 if ticket else 0
