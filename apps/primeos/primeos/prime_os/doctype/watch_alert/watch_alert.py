# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class WatchAlert(Document):
	"""Who was told about one missed record, so that nobody is told twice (prime_os/watch.py)."""
