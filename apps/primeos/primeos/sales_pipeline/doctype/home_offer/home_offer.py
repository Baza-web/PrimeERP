# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class HomeOffer(Document):
	"""A home offered to one buyer on a page of their own (property/offer.py), the only place that writes it."""
