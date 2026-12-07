# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document

class RiderWeeklyMilestone(Document):
    def validate(self):
        if self.delivery_count <= 0:
            frappe.throw("Delivery count must be greater than 0")
        if self.incentive_amount <= 0:
            frappe.throw("Incentive amount must be greater than 0")
