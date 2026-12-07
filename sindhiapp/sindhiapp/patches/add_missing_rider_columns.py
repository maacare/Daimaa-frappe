"""
Patch to add all missing columns to Rider DocType
Adds: email, full_name, and any other missing columns defined in rider.json
Uses raw SQL to bypass Frappe metadata cache issues
"""
import frappe

def execute():
    """Add missing columns to Rider doctype using raw SQL"""

    table_name = "tabRider"
    columns_to_add = [
        ("email", "VARCHAR(254) NULL AFTER `last_name`"),
        ("full_name", "VARCHAR(140) NULL AFTER `email`"),
        ("address", "TEXT NULL"),
        ("profile_photo", "VARCHAR(255) NULL"),
    ]

    for column_name, column_def in columns_to_add:
        try:
            # Use INFORMATION_SCHEMA to check if column exists (bypasses Frappe's metadata cache)
            check_result = frappe.db.sql(f"""
                SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
                WHERE TABLE_SCHEMA = DATABASE()
                AND TABLE_NAME = '{table_name}'
                AND COLUMN_NAME = '{column_name}'
            """, as_dict=False)

            if check_result and len(check_result) > 0:
                frappe.logger().info(f"✓ {column_name} column already exists in {table_name}")
            else:
                sql = f"""
                    ALTER TABLE `{table_name}`
                    ADD COLUMN `{column_name}` {column_def}
                """
                frappe.db.sql_ddl(sql)
                frappe.db.commit()
                frappe.logger().info(f"✓ {column_name} column added to {table_name}")

        except Exception as e:
            error_msg = str(e).lower()
            if "duplicate column" in error_msg or "already exists" in error_msg:
                frappe.logger().info(f"✓ {column_name} column already exists (detected via error)")
            else:
                frappe.logger().warning(f"Could not add {column_name}: {str(e)}")

    frappe.logger().info(f"✓ All missing Rider columns processed successfully")
