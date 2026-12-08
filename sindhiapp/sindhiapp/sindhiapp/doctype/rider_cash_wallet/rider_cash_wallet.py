# Copyright (c) 2026, Maa Health & Care and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class RiderCashWallet(Document):
    def before_save(self):
        # Calculate pending amount
        self.pending = (self.cod_collected or 0) - (self.submitted or 0)
