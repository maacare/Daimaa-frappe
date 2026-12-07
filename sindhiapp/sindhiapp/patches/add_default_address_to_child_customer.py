"""
Patch to add `default_address` column to tabChild Customer.
This column stores the Address doctype name (e.g. CHILD-2026-05-04-001-Billing-1)
of the child customer's current default address.
"""
import frappe


def execute():
    table_name = "tabChild Customer"
    column_name = "default_address"
    column_def = "VARCHAR(255) NULL DEFAULT NULL"

    try:
        exists = frappe.db.sql(
            """
            SELECT COLUMN_NAME
            FROM   INFORMATION_SCHEMA.COLUMNS
            WHERE  TABLE_SCHEMA = DATABASE()
            AND    TABLE_NAME   = %s
            AND    COLUMN_NAME  = %s
            """,
            (table_name, column_name),
            as_dict=False,
        )

        if exists:
            frappe.logger().info(
                f"✓ {column_name} column already exists in {table_name}"
            )
        else:
            frappe.db.sql_ddl(
                f"ALTER TABLE `{table_name}` ADD COLUMN `{column_name}` {column_def}"
            )
            frappe.db.commit()
            frappe.logger().info(
                f"✓ {column_name} column added to {table_name}"
            )

    except Exception as e:
        frappe.log_error(
            message=str(e),
            title=f"Patch Error: add {column_name} to {table_name}",
        )
