"""
Patch: add_is_complete_to_cash_wallet
Adds is_complete INT(1) column to tabRider Cash Wallet.
When is_complete=1 the wallet is locked and no new cash submissions can be
recorded for that rider/week until an admin unlocks it (is_complete=0).
Defaults to 0 (unlocked) for all existing records.
"""

import frappe


def execute():
    if not frappe.db.has_column("Rider Cash Wallet", "is_complete"):
        frappe.db.sql(
            "ALTER TABLE `tabRider Cash Wallet` ADD COLUMN `is_complete` INT(1) NOT NULL DEFAULT 0"
        )
        frappe.db.commit()
        frappe.logger().info("Patch add_is_complete_to_cash_wallet: column added successfully.")
    else:
        frappe.logger().info("Patch add_is_complete_to_cash_wallet: column already exists, skipping.")
