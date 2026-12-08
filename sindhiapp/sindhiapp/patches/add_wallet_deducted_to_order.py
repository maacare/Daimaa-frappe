"""
Patch: Add wallet_deducted column to Order table.

Stores the actual wallet amount deducted for each order at placement time.
This is the capped/validated amount (cannot exceed balance or order total),
distinct from wallet_amount which is the raw value sent by the app.
"""

import frappe


def execute():
    db = frappe.db

    if not db.table_exists("Order"):
        frappe.logger().warning("Order table does not exist. Skipping patch.")
        return

    if not db.has_column("Order", "wallet_deducted"):
        # Place after wallet_amount if that column exists, otherwise just append
        if db.has_column("Order", "wallet_amount"):
            db.sql(
                "ALTER TABLE tabOrder ADD COLUMN wallet_deducted DECIMAL(10,2) NOT NULL DEFAULT 0 AFTER wallet_amount"
            )
        else:
            db.sql(
                "ALTER TABLE tabOrder ADD COLUMN wallet_deducted DECIMAL(10,2) NOT NULL DEFAULT 0"
            )
        frappe.logger().info("✅ Added 'wallet_deducted' column to Order")

    frappe.db.commit()
