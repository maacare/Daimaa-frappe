"""
Patch: Add pending_cash_collection column to tabRider Payout

Stores a snapshot of the rider's pending cash (cash_mismatch_deduction)
at the time the payout is marked Completed, so the value is visible
in the Payout Management list even after remaining_amount is zeroed.

Run: bench --site <site> migrate
"""

import frappe


def execute():
    if not frappe.db.has_column("Rider Payout", "pending_cash_collection"):
        frappe.db.sql("""
            ALTER TABLE `tabRider Payout`
            ADD COLUMN `pending_cash_collection` DECIMAL(21,9) DEFAULT 0.000000000
        """)
        frappe.db.commit()
        print("Added pending_cash_collection column to tabRider Payout")
    else:
        print("Column pending_cash_collection already exists in tabRider Payout — skipping")
