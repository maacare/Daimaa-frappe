# -*- coding: utf-8 -*-
# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
from frappe.model.document import Document

class RiderFestivalBonusSettings(Document):
    def before_save(self):
        # If this is being set as active, deactivate others
        if self.is_active:
            frappe.db.sql("""
                UPDATE `tabRider Festival Bonus Settings` 
                SET is_active = 0 
                WHERE name != %s
            """, self.name)
