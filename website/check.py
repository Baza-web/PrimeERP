#!/usr/bin/env python3
"""The gate in front of the public website. Run after build.mjs, and again on the server before
anything is published. It stops what must never appear there, whoever (or whatever) wrote it.
It needs nothing but this folder; when the app is beside it, the plans are compared with the app's too."""
import hashlib
import html
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PUBLIC = HERE / "public"
SITE = "https://realtysaas.baza-boutique.com/"
bad = []


def fail(text):
	bad.append(text)


def load(path):
	try:
		return json.loads(path.read_text("utf-8"))
	except (OSError, ValueError) as e:
		fail(f"{path.name} cannot be read: {e}")
		return {}


def curly(text):
	return re.sub(r"(\w)'", r"\1’", text)


content = {f: load(HERE / "content" / f"{f}.json") for f in ("plans", "included", "journey", "faq", "updates", "money", "prices")}
for folder in ("features", "for", "guides"):
	content[folder] = {p.stem: load(p) for p in sorted((HERE / "content" / folder).glob("*.json"))}

# every page there should be, and no other
want = {"/"} | {f"/{d}/{slug}/" for d in ("features", "for", "guides") for slug in content[d]} | {f"/{d}/" for d in ("features", "for", "guides") if content[d]}
pages = {}
for p in sorted(PUBLIC.rglob("*.html")):
	where = "/" + p.relative_to(PUBLIC).as_posix()
	pages[re.sub(r"index\.html$", "", where)] = p.read_text("utf-8")
for path in sorted(want - set(pages)):
	fail(f"not built, run node build.mjs: {path}")
for path in sorted(set(pages) - want):
	fail(f"a page with no content behind it: {path}")


# ---- public/ is what the build made from the content as it is now ----
def fingerprint(files):
	"""the same sum as in build.mjs: each path and its contents, in order"""
	total = hashlib.sha256()
	for f in sorted(files, key=lambda f: f.relative_to(HERE).as_posix()):
		total.update(f"{f.relative_to(HERE).as_posix()}\n{hashlib.sha256(f.read_bytes()).hexdigest()}\n".encode())
	return total.hexdigest()


built = load(HERE / "built.json")
scripts = [p for p in (HERE / "src").glob("*.js") if p.name != "place.js"]
if built.get("from") != fingerprint([p for d in ("content", "src") for p in (HERE / d).rglob("*") if p.is_file()] + [HERE / "build.mjs"]):
	fail("the content has changed since public/ was made: run node build.mjs")
if built.get("made") != fingerprint([p for p in PUBLIC.rglob("*") if p.is_file()]):
	fail("something in public/ was changed by hand or left out: run node build.mjs")
if built.get("scripts") != fingerprint(scripts):
	fail("src/*.js has changed since it was bundled: run npm run bundle")


def text_of(page):
	page = re.sub(r"<(script|style)[\s\S]*?</\1>", " ", page)
	return html.unescape(re.sub(r"<[^>]+>", " ", page))


# ---- clients and people are not named, and nothing from inside gets out ----
NEVER = {
	r"\bprime\b(?!\s+(number|time|minister))": "names a client",
	r"\bmarina\b": "names a client's project",
	r"baza|basith": "names a business or a person",
	r"[\w.+-]+@[\w-]+\.\w": "has an email address",
	r"\bpassword\s*[:=]|api[_ -]?key|-----BEGIN|\bsk-\w{8}": "looks like a secret",
	r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b": "has a server address",
	r"\b(lorem ipsum|TODO|FIXME|undefined|NaN|\[object)": "has a leftover",
}
# "leading to the stairs" and "award the contract" are fine; "the leading system" is not
CLAIMS = r"(?:#1\b|\b(?:\d+\s?%|\d+x\b|trusted by|award[- ]winning|award for|awards?\b(?= (?:20\d\d|winner))|won an? |number one|best in|world[- ]class|(?:market|industry|world|sector)[- ]leading|(?:the|a|\w+['’]s) leading|leading (?:software|system|platform|provider|supplier|choice|property|erp|crm)|cheapest|guarantee\w*|certified|ISO \d+|testimonial|limited time|only \d+ left|was [A-Z]{3} ?\d))"


def words(where, text):
	text = re.sub(r"(?<![\w.-])realtysaas\.baza-boutique\.com", "", text)
	for pattern, why in NEVER.items():
		if why == "has a leftover" and where.endswith(".js"):
			continue  # code may say undefined
		hit = re.search(pattern, text, re.I if "TODO" not in pattern else 0)
		if hit:
			fail(f"{where} {why}: …{text[max(0, hit.start() - 40):hit.end() + 20]!r}")


words("content/", json.dumps(content, ensure_ascii=False))
for p in sorted(PUBLIC.rglob("*")):
	where = "/" + p.relative_to(PUBLIC).as_posix()
	words(f"the name of {where}", re.sub(r"[-_./]", " ", where))
	if p.suffix in (".js", ".css", ".svg", ".txt", ".xml"):
		words(where, p.read_text("utf-8"))

# ---- the plans ----
included = content["included"].get("features", [])
order = content["included"].get("plans", [])
plans = content["plans"].get("plans", [])
app = HERE.parent / "apps" / "primeos" / "primeos" / "plans.json"
if app.exists():
	real = load(app)
	if [(f["key"], f["from"], f["name"], f["text"]) for f in real.get("features", [])] != [(f["key"], f["from"], f["name"], f["text"]) for f in included]:
		fail("what the plans include has changed in the app: run node build.mjs")
if [p.get("key") for p in plans] != order:
	fail(f"content/plans.json has other plans than the app: {[p.get('key') for p in plans]} and {order}")
part_from = {f["key"]: order.index(f["from"]) for f in included if f["from"] in order}
if part_from.get("studio") != len(order) - 1:
	fail("AI Studio belongs to the highest plan only")


# ---- prices: the owner's lists, and what prices.mjs made of them ----
def money(cur, n):
	if float(n).is_integer():
		n = str(int(n))
		if cur == "INR" and len(n) > 5:  # 1,49,990
			lakhs = re.sub(r"(?<=\d)(?=(?:\d\d)+$)", ",", n[:-3])
			return f"{cur} {lakhs},{n[-3:]}"
		return f"{cur} {int(n):,}"
	return f"{cur} {n:,.{3 if cur in ('KWD', 'OMR', 'BHD') else 2}f}"


OWN = ("USD", "LKR", "INR")
currencies = content["money"].get("currencies", {})
priced = content["prices"].get("prices", {})
figures, users = {}, {}
sold = [p for p in plans if p.get("price") is not None]
home = [c for row in currencies.values() for c in row.get("countries", [])]
if len(home) != len(set(home)) or not all(re.fullmatch("[A-Z]{2}", c) for c in home):
	fail("money.json: a country is there twice, or is not two capital letters")
if set(priced) != set(currencies) or content["prices"].get("rates_of") != content["money"].get("date"):
	fail("prices.json was not made from this money.json: run node prices.mjs")
try:
	for cur, row in currencies.items():
		if sold and list(priced[cur]) != [p["key"] for p in sold]:
			fail(f"prices.json has other plans for {cur}: run node prices.mjs")
		for p in sold:
			month, extra = priced[cur][p["key"]]["month"], priced[cur][p["key"]]["extra_user"]
			figures[cur, p["key"]] = {f"{p['key']} month": money(cur, month), f"{p['key']} year": money(cur, month * 10), f"{p['key']} extra": money(cur, extra)}
			for got, listed in ((month, p["price"]), (extra, p["extra_user"])):
				right = listed[cur] if cur in OWN else listed["USD"] * row["rate"]
				if abs(got - right) > (0 if cur in OWN else max(0.5, right * 0.05)):
					fail(f"prices.json: {money(cur, got)} for {p['key']}, it should be about {money(cur, right)}: run node prices.mjs")
	for p in plans:
		users[p["key"]] = p["users"]
		if not isinstance(p["users"], int):
			fail(f"{p['key']}: users must be a whole number")
except (KeyError, TypeError) as e:
	fail(f"plans.json, money.json or prices.json is incomplete: {e!r}")

script = (PUBLIC / "assets" / "place.js").read_text("utf-8") if (PUBLIC / "assets" / "place.js").exists() else ""
shipped = re.search(r"const PRICES = (\{.*\})$", script, re.M)
if (json.loads(shipped.group(1)) if shipped else None) != {cur: {k: v for p in sold for k, v in figures.get((cur, p["key"]), {}).items()} for cur in currencies if cur != "USD"}:
	fail("the prices in assets/place.js are not those in prices.json: run node build.mjs")

PRICE = r"(?:\b(?:Rs|%s)\.?\s?|[$€£₹¥])\s?\d[\d,.]*|\b\d[\d,.]*\s?(?:%s|dollars|rupees|euros)\b" % (("|".join(sorted(currencies)),) * 2)
NUMBERS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())} | {"twenty-five": 25, "sixty": 60}


def least(slug):
	"""the smallest plan that has everything the feature page describes"""
	keys = content["features"][slug].get("includes") or []
	if not keys or any(k not in part_from for k in keys):
		fail(f"content/features/{slug}.json: includes must name features from the app's plans.json: {keys}")
		return 0
	return max(part_from[k] for k in keys)


for slug in content["features"]:
	shown = re.search(r'class="in-plans" data-from="(\w+)"', pages.get(f"/features/{slug}/", ""))
	if shown and order and shown.group(1) != order[least(slug)]:
		fail(f"/features/{slug}/ says {shown.group(1)}, the plans say {order[least(slug)]}: run node build.mjs")
for slug, kind in content["for"].items():
	mine = order.index(kind["plan"]) if kind.get("plan") in order else -1
	for d in kind.get("day", []):
		if d.get("feature") not in content["features"]:
			fail(f"content/for/{slug}.json: no feature called {d.get('feature')}")
		elif least(d["feature"]) > mine:
			fail(f"content/for/{slug}.json shows {d['feature']}, which is not in {kind.get('plan')}")

# ---- the news ----
news = content["updates"].get("updates", [])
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
	if curly(u["title"]) not in html.unescape(pages.get("/", "")) and u in news[:40]:
		fail(f"not on the page yet, run node build.mjs: {u['title']!r}")

# ---- each page ----
ids = {path: set(re.findall(r'\sid="([^"]+)"', page)) for path, page in pages.items()}
linked = {"/"}
titles, abouts = {}, {}
for path, page in pages.items():
	shown = text_of(page)
	words(path, page)
	if len(page) < 4000 or not page.rstrip().endswith("</html>"):
		fail(f"{path} is cut short")
	title = html.unescape("".join(re.findall(r"<title>([^<]*)</title>", page)))
	about = html.unescape("".join(re.findall(r'<meta name="description" content="([^"]*)"', page)))
	if not 15 <= len(title) <= 66:
		fail(f"{path}: the title has {len(title)} letters, keep it from 15 to 66: {title!r}")
	if not 70 <= len(about) <= 165:
		fail(f"{path}: the description has {len(about)} letters, keep it from 70 to 165")
	for kind, seen, value in (("title", titles, title), ("description", abouts, about)):
		if value in seen:
			fail(f"{path} has the same {kind} as {seen[value]}")
		seen[value] = path
	if f'<link rel="canonical" href="{SITE}{path[1:]}">' not in page:
		fail(f"{path}: the canonical link is missing or wrong")
	if len(re.findall(r"<h1[ >]", page)) != 1:
		fail(f"{path} needs one h1")
	if 'action="/enquiry"' not in page:
		fail(f"{path} has no enquiry form")
	for img in re.findall(r"<img[^>]*>", page):
		if " alt=" not in img:
			fail(f"{path}: a picture without a description: {img[:80]}")
	twice = [i for i in ids[path] if len(re.findall(rf'\sid="{re.escape(i)}"', page)) > 1]
	if twice:
		fail(f"{path}: the same id twice: {twice}")

	# prices stand only where place.js can change them, in dollars, and each is its own plan's
	whose = [content["for"][path.split("/")[2]].get("plan")] if re.fullmatch(r"/for/[^/]+/", path) else [order[least(path.split("/")[2])]] if re.fullmatch(r"/features/[^/]+/", path) and order else order if path == "/" else []
	for key, text in re.findall(r'<span data-price="([^"]*)">([^<]*)</span>', page):
		plan = key.split(" ")[0]
		if figures.get(("USD", plan), {}).get(key) != text:
			fail(f"{path}: {text!r} is not the price of {key!r}")
		if plan not in whose:
			fail(f"{path}: the price of {plan} on a page about {whose}")
	if sold and whose and not all(f'data-price="{plan} month"' in page for plan in whose):
		fail(f"{path}: a plan without its price")
	facts = re.findall(r'<script type="application/ld\+json">([\s\S]*?)</script>', page)
	# what is read out or shown elsewhere counts as well: descriptions, alt text, labels, structured data
	unseen = [html.unescape(v) for v in re.findall(r'\s(?:content|alt|title|aria-label|placeholder)="([^"]*)"', page)] + facts
	for part in [text_of(re.sub(r'<span data-price="[^"]*">[^<]*</span>', " ", page)), *unseen]:
		for m in re.finditer(PRICE, part):
			fail(f"{path}: a price outside the price list: {m.group()!r}")
		for m in re.finditer(CLAIMS, part, re.I):
			fail(f"{path}: a claim nobody can check: {m.group()!r}")
	told = [m.lower() for part in [shown, *unseen] for m in re.findall(r"([\w-]+) people included", part)]
	told = [int(n) if n.isdigit() else NUMBERS.get(n) for n in told if n.isdigit() or n in NUMBERS]
	if any(n not in [users.get(plan) for plan in whose] for n in told) or (path == "/" and told != [users[p["key"]] for p in sold]):
		fail(f"{path}: the number of people included is not the plan's: {told}")

	# everything the page asks for is there, and comes from us
	refs = re.findall(r'(?:src|href)="([^"]+)"', page) + [s.split()[0] for v in re.findall(r'srcset="([^"]+)"', page) for s in v.split(",")]
	for ref in refs:
		if ref.startswith(SITE):
			ref = "/" + ref[len(SITE):]
		if ref.startswith("#"):
			if ref[1:] not in ids[path]:
				fail(f"{path}: a link to nowhere on the page: {ref}")
			continue
		if not ref.startswith("/") or ref.startswith("//"):
			fail(f"{path}: something from elsewhere, or a link without its first slash: {ref}")
			continue
		to, _, spot = ref.partition("#")
		to = to.split("?")[0]
		if to.endswith("/"):
			if to not in pages:
				fail(f"{path}: a dead link: {ref}")
			elif spot and spot not in ids[to]:
				fail(f"{path}: a link to nowhere: {ref}")
			if to != path:
				linked.add(to)
		elif not (PUBLIC / to[1:]).is_file():
			fail(f"{path}: missing file: {ref}")

	# facts for search engines: well formed, and with no stars nobody gave
	for block in facts:
		try:
			for thing in json.loads(block)["@graph"]:
				for offer in thing.get("offers", []):
					plan = offer["name"].split(",")[0]
					if offer["priceCurrency"] != "USD" or f"{offer['priceCurrency']} {int(offer['price']):,}" != figures.get(("USD", plan), {}).get(f"{plan} month"):
						fail(f"{path}: the structured data has another price for {plan}")
		except (ValueError, KeyError, TypeError) as e:
			fail(f"{path}: the structured data cannot be read: {e}")
		if re.search(r'"(aggregateRating|ratingValue|reviews?|reviewCount)"', block, re.I):
			fail(f"{path}: ratings or reviews in the structured data")
	if re.search(r'<script(?![^>]*\bsrc=)(?! type="application/ld\+json">)|\son\w+=', page):
		fail(f"{path}: a script inside the page")
for path in sorted(set(pages) - linked):
	fail(f"nothing links to {path}")

# ---- for search engines ----
sitemap = (PUBLIC / "sitemap.xml").read_text("utf-8") if (PUBLIC / "sitemap.xml").exists() else ""
listed = {u.replace(SITE, "/", 1) for u in re.findall(r"<loc>([^<]+)</loc>", sitemap)}
if listed != set(pages):
	fail(f"sitemap.xml does not match the pages: {sorted(listed ^ set(pages))}")
robots = (PUBLIC / "robots.txt").read_text("utf-8") if (PUBLIC / "robots.txt").exists() else ""
if f"Sitemap: {SITE}sitemap.xml" not in robots or re.search(r"^Disallow:\s*/\s*$", robots, re.M):
	fail("robots.txt must name the sitemap and let search engines in")

if bad:
	print("NOT FIT TO PUBLISH")
	for b in bad:
		print(" -", b)
	sys.exit(1)
print(f"fit to publish: {len(pages)} pages")
