# -*- coding: utf-8 -*-
# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
from frappe.model.document import Document

class RiderDeductionSettings(Document):
    def before_save(self):
        if self.is_active:
            frappe.db.sql("""
                UPDATE `tabRider Deduction Settings` 
                SET is_active = 0 
                WHERE name != %s
            """, self.name)
