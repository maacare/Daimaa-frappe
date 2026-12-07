"""
Patch: add per-field active flags to tabRider Pay Settings
Adds three TINYINT(1) columns (default 1 = active) so admins can
enable/disable individual pay fields per week without touching the value.

Columns added:
  fixed_pay_active         - Fixed Weekly Pay
  base_pay_forward_active  - Base Pay per KM (Forward)
  base_pay_return_active   - Base Pay per KM (Return)
"""

import frappe


def _column_exists(table, column):
    result = frappe.db.sql(
        "SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s",
        (table, column)
    )
    return result[0][0] > 0


def execute():
    table = "tabRider Pay Settings"
    columns = [
        ("fixed_pay_active",        "TINYINT(1) NOT NULL DEFAULT 1"),
        ("base_pay_forward_active", "TINYINT(1) NOT NULL DEFAULT 1"),
        ("base_pay_return_active",  "TINYINT(1) NOT NULL DEFAULT 1"),
    ]

    for col, definition in columns:
        if not _column_exists(table, col):
            frappe.db.sql(f"ALTER TABLE `{table}` ADD COLUMN `{col}` {definition}")
            frappe.logger().info(f"[add_pay_settings_field_active_flags] Added column {col}")

    frappe.db.commit()
