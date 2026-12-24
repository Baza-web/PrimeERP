"""The owner's list of clients, kept in Baza ERP: may this business use PRIME OS?

Used only on the platform's site, and only when its site_config has both `primeos_access_url`
and `primeos_access_key` (docs/DEPLOYMENT.md). Each business is asked about by its web address.

One that the list says no to is suspended in the same way as from the console: this only writes
down that it is wanted, and the provisioner carries it out. One suspended by the list comes back
when the list says yes again; one that a person suspended does not.

A list that does not answer changes nothing."""

import time

import frappe
import requests

from primeos.saas_platform import api

EVERY = 5 * 60  # seconds between two looks at the list; the provisioner calls once a minute
TIMEOUT = 3
_LOOKED = "primeos_client_list_looked"


def _settings():
	url = (frappe.conf.get("primeos_access_url") or "").strip().rstrip("/")
	key = (frappe.conf.get("primeos_access_key") or "").strip()
	return (url, key) if url and key else None


def connected():
	return bool(_settings())


def _ask(url, key, site, name):
	"""True or False, or an error where there is no plain answer."""
	res = requests.post(
		f"{url}/api/platform/access", json={"account": site, "name": name},
		headers={"Authorization": f"Bearer {key}"}, timeout=TIMEOUT,
		allow_redirects=False,  # never carry the key to another address
	)
	if res.status_code != 200:
		raise ValueError(f"answered {res.status_code}")
	allowed = res.json().get("allowed")
	if not isinstance(allowed, bool):
		raise ValueError("gave no answer")
	return allowed


def follow(now=None):
	"""Look at the list, at most every five minutes, and write down what it changes."""
	settings = _settings()
	if not settings:
		return []
	now = now or time.time()
	if now - float(frappe.cache.get_value(_LOOKED) or 0) < EVERY:
		return []
	frappe.cache.set_value(_LOOKED, now)
	changed = []
	for t in frappe.get_all(
		"Tenant", filters={"status": ["in", ("Live", "Suspended")], "site": ["!=", api.this_site()]},
		fields=["name", "site", "business_name"], order_by="creation",
	):
		try:
			allowed = _ask(*settings, t.site, t.business_name)
		except Exception as e:
			# most likely down for every business: not worth waiting for each of them
			frappe.logger("primeos").warning(f"The list of clients did not answer ({type(e).__name__}); nothing is changed.")
			break
		if _apply(t.name, allowed):
			changed.append(t.site)
	return changed


def _apply(name, allowed):
	frappe.db.savepoint("client_list")
	try:
		doc = frappe.get_doc("Tenant", name)
		if not allowed and doc.wanted == "Live":
			doc.wanted, doc.list_off = "Suspended", 1
			said = "Suspended by itself: switched off in the list of clients"
		elif allowed and doc.list_off:
			doc.list_off = 0
			if doc.sub_auto_suspend and api.has_ended(doc):
				# its paid time ran out meanwhile: from here on that is what holds it
				doc.sub_ended = 1
				said = "Switched on in the list of clients, but the subscription has ended"
			else:
				doc.wanted = "Live"
				said = "Brought back: switched on in the list of clients"
		else:
			return False
		doc.save(ignore_permissions=True)
		api._note(doc, said)
		return True
	except Exception:
		# changed in the console at this very moment, say: looked at again in five minutes
		frappe.db.rollback(save_point="client_list")
		return False
