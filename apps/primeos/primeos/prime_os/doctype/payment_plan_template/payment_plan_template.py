# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from primeos.prime_os.payment_plan_utils import validate_installments_sum_to_100


class PaymentPlanTemplate(Document):
	def validate(self):
		validate_installments_sum_to_100(self)
