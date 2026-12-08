"""
Patch: Add soft-delete tracking columns to tabRider

Adds:
  - is_deleted  TINYINT(1)    default 0   (flag for soft-deleted riders)
  - deleted_at  DATETIME      NULL        (timestamp when rider self-deleted)
  - deleted_reason TEXT       NULL        (reason provided by rider)

Run: bench migrate
"""

import frappe


def execute():
    table_name = "tabRider"

    columns_to_add = [
        ("is_deleted",     "TINYINT(1) NOT NULL DEFAULT 0"),
        ("deleted_at",     "DATETIME NULL"),
        ("deleted_reason", "TEXT NULL"),
    ]

    for column_name, column_def in columns_to_add:
        try:
            exists = frappe.db.sql("""
                SELECT COLUMN_NAME
                FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = DATABASE()
                  AND TABLE_NAME   = %(table)s
                  AND COLUMN_NAME  = %(col)s
            """, {"table": table_name, "col": column_name}, as_dict=False)

            if exists:
                frappe.logger().info(f"[add_soft_delete_fields_to_rider] {column_name} already exists — skipping")
                continue

            frappe.db.sql_ddl(f"ALTER TABLE `{table_name}` ADD COLUMN `{column_name}` {column_def}")
            frappe.db.commit()
            frappe.logger().info(f"[add_soft_delete_fields_to_rider] {column_name} added successfully")

        except Exception as e:
            error_msg = str(e).lower()
            if "duplicate column" in error_msg or "already exists" in error_msg:
                frappe.logger().info(f"[add_soft_delete_fields_to_rider] {column_name} already exists (via exception)")
            else:
                frappe.logger().error(f"[add_soft_delete_fields_to_rider] Failed to add {column_name}: {e}")
                raise
