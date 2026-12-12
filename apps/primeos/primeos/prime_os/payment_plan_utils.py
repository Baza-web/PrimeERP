# Copyright (c) 2026, Prime Lands PLC and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import flt

TOLERANCE = 0.01  # absorbs rounding, per DATABASE_ARCHITECTURE.md §4


def validate_installments_sum_to_100(doc):
	if not doc.installments:
		frappe.throw(_("Add at least one installment row."))

	for row in doc.installments:
		if flt(row.percent_of_price) < 0:
			frappe.throw(
				_("Row {0} ({1}): % of Price cannot be negative.").format(row.idx, row.period_label)
			)

	total = sum(flt(row.percent_of_price) for row in doc.installments)
	if abs(total - 100) > TOLERANCE:
		frappe.throw(_("Installment percentages must sum to 100% (currently {0}%).").format(flt(total, 2)))
