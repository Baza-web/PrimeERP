# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

"""The big screen in the sales gallery, led from the salesperson's phone (DECISIONS D58).

A computer or a television opens the Studio and asks for a code (`open_screen`). The salesperson scans it or
types it on their own phone (`join`), and from then on the screen shows what the phone's Studio shows
(`show` from the phone, `look` from the screen).

Only what is meant for the buyer's eyes travels: which home, which picture, which way the camera looks. The
fields are named in FIELDS and LIVE below and everything else is dropped here, so the client sheet, the
notes, a budget or a price cannot reach the screen by this way. Both sides are signed in, and the screen reads
the project itself with its own person's rights: a code opens nothing its reader may not open already.

Nothing is stored in the database. A pair lives in the cache for a working day."""

import re
import secrets

import frappe
from frappe import _
from frappe.utils import cstr, flt, get_url, now_datetime

from primeos.property import studio
from primeos.property.buyer_link import _square

KEY = "primeos:big_screen"
LIFE = 12 * 60 * 60
# a screen or a phone that has said nothing for this long is not there
SILENT = 15
# after this long without a word from the phone, a colleague may take the screen over
LEFT = 5 * 60
LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
MOST_LIT = 1000

STAGES = ("opening", "building")
TABS = ("home", "outlook", "views", "film", "photos", "tour", "plan", "sun", "model")
WORD = re.compile(r"^[A-Z]{3}$")


def _text(most):
	return lambda v: v.strip()[:most] if isinstance(v, str) and v.strip() else None


def _whole(v):
	return max(-99, min(999, int(v))) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _names(most):
	return lambda v: [x[:140] for x in v[:most] if isinstance(x, str)] if isinstance(v, list) else None


def _one_of(choices):
	return lambda v: v if isinstance(v, str) and v in choices else None


FIELDS = {
	"project": _text(140), "stage": _one_of(STAGES), "view": _text(140), "tower": lambda v: v.strip()[:140] if isinstance(v, str) else None, "floor": _whole,
	"home": _text(140), "tab": _one_of(TABS), "photo": _whole, "wide": _whole, "cutaway": _whole, "plan": _whole, "drawn": bool, "tour": _text(140),
	"chapter": _whole, "film": _text(140), "hour": lambda v: min(24.0, max(0.0, flt(v))) if isinstance(v, (int, float)) else None,
	# the homes that fit what the buyer asked for, lit on the building: never what they asked, or their budget
	"lit": _names(MOST_LIT), "liked": _names(6), "side_by_side": bool, "welcome": _text(60),
	"prices": bool, "again": _whole, "currency": lambda v: v if isinstance(v, str) and WORD.match(v) else None, "area": _one_of(("ft", "m")),
}
# where the camera of the open picture looks: numbers, and one short word for the walkthrough
LIVE = ("evening", "turned", "sight", "night", "dive", "pan", "read", "walk", "orbit", "look", "sunday", "sunhour")


def clean(state):
	"""What of the phone's state may go to the screen."""
	if not isinstance(state, dict):
		frappe.throw(_("The big screen could not read this."))
	out = {}
	for field, read in FIELDS.items():
		value = read(state[field]) if state.get(field) is not None else None
		if value is not None:
			out[field] = value
	live = state.get("live")
	out["live"] = {
		k: live[k] if isinstance(live[k], (int, float)) else live[k][:60] for k in LIVE if isinstance(live.get(k), (int, float, str))
	} if isinstance(live, dict) else {}
	return out


# ---- the pair ------------------------------------------------------------------------------------

def _get(code, part="pair"):
	return frappe.cache.get_value(f"{KEY}:{code}:{part}", expires=True)


def _put(code, part, value):
	frappe.cache.set_value(f"{KEY}:{code}:{part}", value, expires_in_sec=LIFE)


def _code(value):
	code = re.sub(r"[^A-Z0-9]", "", cstr(value).upper())
	return code if len(code) == 6 else None


def _new_code():
	return "".join(secrets.choice(LETTERS) for _i in range(6))


def _pair(code):
	code = _code(code)
	pair = _get(code) if code else None
	return (code, pair) if pair else (None, None)


def _now():
	return now_datetime().timestamp()


def _ago(code, part):
	return _now() - flt(_get(code, part) or 0)


@frappe.whitelist(methods=["POST"])
def open_screen():
	"""This browser is to be the big screen: a code for the phone, and the same as a square to scan."""
	studio._require_inventory_access()
	code = _new_code()
	while _get(code):
		code = _new_code()
	_put(code, "pair", {"screen": frappe.session.user, "phone": None})
	_put(code, "seen", _now())
	return {"code": code, "svg": _square(get_url(f"/prime-os/studio?screen={code}"))}


@frappe.whitelist()
def look(code, n=None):
	"""What the screen is to show; the state itself only when it has changed since `n`."""
	code, pair = _pair(code)
	if not pair or pair["screen"] != frappe.session.user:
		return {"gone": True}
	_put(code, "seen", _now())
	state = _get(code, "state") if pair["phone"] else None
	out = {"by": frappe.utils.get_fullname(pair["phone"]) if pair["phone"] else "", "n": state["n"] if state else 0}
	if state and cstr(n) != cstr(state["n"]):
		out["state"] = state["state"]
	return out


@frappe.whitelist(methods=["POST"])
def join(code):
	"""The salesperson's phone takes the screen with this code."""
	studio._require_inventory_access()
	code, pair = _pair(code)
	if not pair:
		frappe.throw(_("No screen has this code. Look at the code on the big screen and try again."))
	me = frappe.session.user
	if pair["phone"] and pair["phone"] != me and _ago(code, "led") < LEFT:
		frappe.throw(_("{0} is using this screen.").format(frappe.utils.get_fullname(pair["phone"])))
	if pair["phone"] != me:
		# what the last person showed is not the next one's to begin with
		frappe.cache.delete_value(f"{KEY}:{code}:state")
	_put(code, "pair", {**pair, "phone": me})
	_put(code, "led", _now())
	return {"code": code, "here": _ago(code, "seen") < SILENT}


@frappe.whitelist(methods=["POST"])
def show(code, state=None):
	"""The phone shows something on the screen, or only says that it is still there."""
	code, pair = _pair(code)
	if not pair or pair["phone"] != frappe.session.user:
		return {"gone": True}
	_put(code, "led", _now())
	given = frappe.parse_json(state) if isinstance(state, str) and state else state
	if given:
		cleaned = clean(given)
		if cleaned.get("project"):
			studio._studio_project(cleaned["project"])
		# a mark of its own for every change: by the clock, two in the same instant would pass for one
		_put(code, "state", {"n": frappe.generate_hash(length=12), "state": cleaned})
	return {"here": _ago(code, "seen") < SILENT}


@frappe.whitelist(methods=["POST"])
def leave(code):
	"""The phone lets the screen go: it waits, with the same code, for the next buyer."""
	code, pair = _pair(code)
	if pair and pair["phone"] == frappe.session.user:
		_put(code, "pair", {**pair, "phone": None})
		frappe.cache.delete_value(f"{KEY}:{code}:state")
	return {"ok": True}


@frappe.whitelist(methods=["POST"])
def close(code):
	"""The screen is a screen no more."""
	code, pair = _pair(code)
	if pair and pair["screen"] == frappe.session.user:
		for part in ("pair", "state", "seen", "led"):
			frappe.cache.delete_value(f"{KEY}:{code}:{part}")
	return {"ok": True}
