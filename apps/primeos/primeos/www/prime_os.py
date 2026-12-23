"""The PRIME OS page (/prime-os and everything under it).

It hands the app this session's CSRF token. Frappe only checks the token on a session that has
one, and one is made here: without this page asking for it, a session started from the app's own
sign-in never had a token, and a request that changes something was accepted without one.
"""

import frappe
from frappe.sessions import get_csrf_token

from primeos.property.buyer_link import preview

# one person's token must never be kept and served to another
no_cache = 1


def get_context(context):
	# made once for a session and kept with it (Frappe saves the session when it makes one);
	# a guest's is not kept, and a guest's requests are not checked
	context.boot = {"csrf_token": get_csrf_token()}
	# the title and picture a chat shows for a link sent to a buyer
	context.update(preview(frappe.request.path if frappe.request else ""))
	return context
