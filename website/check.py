#!/usr/bin/env python3
"""The gate in front of the public website. Run after build.mjs, and again on the server before
anything is published. It stops what must never appear there, whoever (or whatever) wrote it."""
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
bad = []


def fail(text):
	bad.append(text)


content = {}
for f in ("plans", "floors", "faq", "updates"):
	try:
		content[f] = json.loads((HERE / "content" / f"{f}.json").read_text("utf-8"))
	except (OSError, ValueError) as e:
		fail(f"content/{f}.json cannot be read: {e}")
page_file = HERE / "public" / "index.html"
page = page_file.read_text("utf-8") if page_file.exists() else ""
if len(page) < 8000 or not page.rstrip().endswith("</html>"):
	fail("public/index.html is missing or cut short: run node build.mjs")
shown = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style)[\s\S]*?</\1>", " ", page)))
words = " ".join([page, *(json.dumps(c, ensure_ascii=False) for c in content.values())])

# clients and people are not named, and nothing from inside gets out
for pattern, why in {
	r"\bprime\b(?!\s+(number|time|minister))": "names a client",
	r"\bmarina\b": "names a client's project",
	r"\bbaza\s+(realty|holding|group)|basith": "names a business or a person",
	r"[\w.+-]+@[\w-]+\.\w": "has an email address",
	r"\bpassword\s*[:=]|api[_ -]?key|-----BEGIN|\bsk-\w{8}": "looks like a secret",
	r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b": "has a server address",
	r"\b(lorem ipsum|TODO|FIXME|undefined|NaN|\[object)": "has a leftover",
}.items():
	hit = re.search(pattern, words, re.I if "TODO" not in pattern else 0)
	if hit:
		fail(f"{why}: …{words[max(0, hit.start() - 40):hit.end() + 20]!r}")

# prices only from plans.json, praise and numbers from nowhere
prices = {str(p.get("price")) for p in content.get("plans", {}).get("plans", []) if p.get("price")}
for m in re.finditer(r"(?:\b(?:Rs|LKR|USD|INR|AED|EUR|GBP)\.?\s?|[$€£₹])\s?\d[\d,.]*", shown):
	if not any(m.group().strip() in p for p in prices):
		fail(f"a price that is not in plans.json: {m.group()!r}")
for m in re.finditer(r"\b(\d+\s?%|\d+x\b|trusted by|award|#1|number one|best in|leading|guarantee\w*|certified|ISO \d+|testimonial)", shown, re.I):
	fail(f"a claim nobody can check: {m.group()!r}")

news = content.get("updates", {}).get("updates", [])
if not news:
	fail("there are no updates")
last = "9999"
for u in news:
	if set(u) != {"date", "title", "text"} or not re.fullmatch(r"\d{4}-\d\d-\d\d", str(u.get("date"))):
		fail(f"an update needs a date, a title and a text: {u}")
		continue
	if u["date"] > last:
		fail(f"updates go newest first: {u['title']!r}")
	last = u["date"]
	if not 4 <= len(u["title"]) <= 70 or not 20 <= len(u["text"]) <= 240:
		fail(f"too short or too long: {u['title']!r}")
	if re.sub(r"(\w)'", r"\1’", u["title"]) not in html.unescape(page) and u in news[:40]:
		fail(f"not on the page yet, run node build.mjs: {u['title']!r}")

# everything the page asks for is there, and comes from us
for ref in re.findall(r'(?:src|href)="([^"#]+)"', page):
	if ref.startswith("https://realtysaas.baza-boutique.com/"):
		continue
	if re.match(r"\w+:|//", ref):
		fail(f"something from elsewhere: {ref}")
	elif not (HERE / "public" / ref.split("?")[0]).is_file():
		fail(f"missing file: {ref}")
if re.search(r"<script(?![^>]*\bsrc=)|\son\w+=", page):
	fail("a script inside the page")

if bad:
	print("NOT FIT TO PUBLISH")
	for b in bad:
		print(" -", b)
	sys.exit(1)
print("fit to publish")
