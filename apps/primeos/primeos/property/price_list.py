"""A project's price list as a file: every home with its price, to fill in and send back.

The file goes out as CSV, which Excel and Google Sheets open. It comes back the same way: only the
"Home" and "New price" columns are read, an empty price leaves the home as it is, and each change is
an ordinary save of the home, so the usual rules hold (a cut needs discount authority; a sold home's
price is closed). It is checked first and shown; nothing is kept unless every line can be."""

import csv
import io
import re

import frappe
from frappe import _
from frappe.utils import cint, flt

from primeos.prime_os.access import company_scope

COLUMNS = ("Home", "Tower", "Floor", "Type", "Size (ft²)", "Looks out on", "Status", "Price now", "Price now is", "New price")
MAX_LINES = 10000
MAX_BYTES = 3_000_000


def _company(project):
	company = frappe.db.get_value("Project", project, "company") if project else None
	if not company:
		frappe.throw(_("Choose the project first."))
	company_scope(company)
	return company


def _safe(value):
	"""A text cell a spreadsheet will not take for a formula."""
	value = str(value or "")
	return "'" + value if value[:1] in "=+-@\t\r" else value


def _natural(code):
	return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", code or "")]


@frappe.whitelist()
def projects(company=None):
	"""The projects that have homes, for the choice on the screen, and how many still have a demo price."""
	frappe.has_permission("Property Unit", "write", throw=True)
	scope = company_scope(company)
	filters = {"company": ["in", scope]} if scope is not None else {}
	rows = frappe.get_list(
		"Property Unit", filters={**filters, "project": ["is", "set"]},
		fields=["project", "count(name) as homes", "sum(price_is_demo) as demo", "sum(status_is_demo) as demo_sales"], group_by="project", limit_page_length=0,
	)
	names = dict(frappe.get_all("Project", filters={"name": ["in", [r.project for r in rows]]}, fields=["name", "project_name"], as_list=True)) if rows else {}
	return sorted(
		({"name": r.project, "project_name": names.get(r.project) or r.project, "homes": cint(r.homes), "demo": cint(r.demo), "demo_sales": cint(r.demo_sales)} for r in rows),
		key=lambda r: r["project_name"].lower(),
	)


@frappe.whitelist()
def download(project):
	"""The project's homes as CSV text. The demo prices are shown, never put in the "New price" column:
	a list sent back with one filled in would make it look like a real price."""
	frappe.has_permission("Property Unit", "write", throw=True)
	company = _company(project)
	rows = frappe.get_list(
		"Property Unit", filters={"project": project, "company": company},
		fields=["unit_code", "tower", "floor_no", "unit_type.type_name as type_name", "size_sqft", "view", "status", "status_is_demo", "list_price", "price_is_demo"],
		limit_page_length=0,
	)
	rows.sort(key=lambda r: _natural(r.unit_code))
	out = io.StringIO()
	sheet = csv.writer(out)
	sheet.writerow(COLUMNS)
	for r in rows:
		price = flt(r.list_price)
		sheet.writerow([
			_safe(r.unit_code), _safe(r.tower), _safe(r.floor_no), _safe(r.type_name), f"{flt(r.size_sqft):g}", _safe(r.view), f"{r.status} (demo)" if r.status_is_demo else r.status,
			f"{price:.2f}".rstrip("0").rstrip(".") if price else "", "Demo" if r.price_is_demo else "Real" if price else "", "",
		])
	name = frappe.db.get_value("Project", project, "project_name") or project
	return {"file_name": f"{frappe.scrub(name).replace('_', '-')}-price-list.csv", "content": "\ufeff" + out.getvalue(), "homes": len(rows)}


def _signs(currency):
	"""What may stand before a price in this currency: its code and its signs."""
	signs = {currency, frappe.db.get_value("Currency", currency, "symbol") or ""}
	if currency in ("LKR", "INR", "PKR", "NPR", "MUR"):
		signs.add("Rs")
	return {s.strip(" .").lower() for s in signs} - {""}


def _price(text, signs=()):
	"""A price as people type it: "LKR 59,000,000", "59000000.00". None where it is empty. One in
	another currency, or with a comma that does not part thousands ("59,5"), is not guessed at."""
	text = str(text or "").strip()
	if not text:
		return None
	sign = re.match(r"[^\d,.'\s-]{1,5}\.?(?=\s*\d)", text)
	if sign and sign.group().strip(" .").lower() not in signs:
		raise ValueError(text)
	plain = re.sub(r"[\s\u00a0']", "", text[sign.end():] if sign else text)
	if "," in plain and not re.fullmatch(r"\d{1,3}(,\d{2,3})*,\d{3}(\.\d*)?", plain):
		raise ValueError(text)
	plain = plain.replace(",", "")
	if not re.fullmatch(r"\d{1,15}(\.\d{1,2})?", plain) or flt(plain) <= 0:
		raise ValueError(text)
	return flt(plain)


def _lines(content):
	content = str(content or "").lstrip("\ufeff")
	if len(content.encode()) > MAX_BYTES:
		frappe.throw(_("This file is too large for a price list."))
	head = content.split("\n", 1)[0]
	rows = list(csv.reader(io.StringIO(content), delimiter=max(",;\t", key=head.count)))
	titles = [str(t).strip().lower() for t in rows[0]] if rows else []
	home = next((i for i, t in enumerate(titles) if t in ("home", "unit", "home code", "unit code")), None)
	price = next((i for i, t in enumerate(titles) if t == "new price"), None)
	if price is None:
		price = next((i for i, t in enumerate(titles) if t in ("price", "list price")), None)
	if home is None or price is None:
		frappe.throw(_("The first line must name the columns, with “Home” and “New price” among them. Download the list to start from."))
	if len(rows) > MAX_LINES:
		frappe.throw(_("This file has more than {0} lines.").format(MAX_LINES))
	for n, row in enumerate(rows[1:], start=2):
		if any(str(c).strip() for c in row):
			yield n, (row[home].strip().lstrip("'") if len(row) > home else ""), (row[price] if len(row) > price else "")


@frappe.whitelist(methods=["POST"])
def upload(project, content, apply=0):
	"""Check a filled-in list, and with `apply` keep it. All of it is kept, or none."""
	frappe.has_permission("Property Unit", "write", throw=True)
	company = _company(project)
	homes = {r.unit_code.lower(): r for r in frappe.get_list(
		"Property Unit", filters={"project": project, "company": company},
		fields=["name", "unit_code", "status", "list_price", "price_is_demo"], limit_page_length=0,
	)}
	currency = frappe.db.get_value("Company", company, "default_currency")
	signs = _signs(currency)
	problems, changes, same, empty, seen = [], [], 0, 0, set()
	for n, code, text in _lines(content):
		row = homes.get(code.lower())
		if not row:
			problems.append(_("Line {0}: there is no home {1} in this project.").format(n, code or "—"))
			continue
		if code.lower() in seen:
			problems.append(_("Line {0}: {1} is in the list twice.").format(n, row.unit_code))
			continue
		seen.add(code.lower())
		try:
			price = _price(text, signs)
		except ValueError:
			problems.append(_("Line {0}: “{1}” is not a price in {2}. Write it like 59,000,000 or 59000000.50.").format(n, str(text).strip()[:40], currency))
			continue
		if price is None:
			empty += 1
		elif price == flt(row.list_price) and not row.price_is_demo:
			same += 1
		else:
			changes.append((n, row, price))

	# each is saved the ordinary way, to find out whether it may be; kept only if all may and it was asked
	frappe.db.savepoint("price_list")
	heard = len(frappe.local.message_log or [])
	told = len(getattr(frappe.local, "_webhook_queue", None) or [])
	for n, row, price in changes if len(problems) < 50 else []:
		try:
			doc = frappe.get_doc("Property Unit", row.name)
			doc.list_price = price
			doc.flags.real_price = True
			doc.save()
		except (frappe.ValidationError, frappe.PermissionError) as error:
			problems.append(_("Line {0}: {1}: {2}").format(n, row.unit_code, frappe.utils.strip_html(str(error))))
			if len(problems) >= 50:
				break
	frappe.local.message_log = (frappe.local.message_log or [])[:heard]
	kept = bool(cint(apply)) and not problems and bool(changes)
	if not kept:
		frappe.db.rollback(save_point="price_list")
		# nor is anybody outside told of a price that was only tried
		if getattr(frappe.local, "_webhook_queue", None):
			del frappe.local._webhook_queue[told:]
	return {
		"changes": len(changes), "same": same, "empty": empty, "not_listed": len(homes) - len(seen), "problems": problems[:50], "kept": kept,
		"examples": [{"home": r.unit_code, "from": flt(r.list_price) or None, "demo": bool(r.price_is_demo), "to": p} for _n, r, p in changes[:5]],
	}
