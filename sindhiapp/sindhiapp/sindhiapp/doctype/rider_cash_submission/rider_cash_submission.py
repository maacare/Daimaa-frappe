# Copyright (c) 2026, Maa Health & Care and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from datetime import datetime


class RiderCashSubmission(Document):
    def before_save(self):
        # Set submission time if not set
        if not self.submission_time:
            self.submission_time = datetime.now().strftime("%H:%M:%S")
    
    def after_insert(self):
        # Update the cash wallet record
        self.update_cash_wallet()
    
    def update_cash_wallet(self):
        """Update the rider's cash wallet after submission"""
        if self.cash_wallet_id:
            wallet = frappe.get_doc("Rider Cash Wallet", self.cash_wallet_id)
            wallet.submitted = (wallet.submitted or 0) + (self.amount_submitted or 0)
            wallet.pending = (wallet.cod_collected or 0) - wallet.submitted
            wallet.last_submission_date = self.submission_date
            wallet.total_submissions = (wallet.total_submissions or 0) + 1
            wallet.save(ignore_permissions=True)
