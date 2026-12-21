# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

from frappe.model.document import Document

from primeos.prime_os.payment_plan_utils import validate_installments_sum_to_100

from primeos.prime_os.access import set_derived_company


class PaymentPlanTemplate(Document):
	def validate(self):
		set_derived_company(self, "project", "Project", allow_blank=True)
		validate_installments_sum_to_100(self)
