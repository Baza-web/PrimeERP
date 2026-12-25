# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class PaymentReminder(Document):
	"""A buyer was reminded of money that is due (primeos/prime_os/reminders.py writes it)."""
