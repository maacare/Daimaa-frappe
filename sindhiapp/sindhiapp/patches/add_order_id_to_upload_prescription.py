"""
Add order_id column to tabUpload Prescription.
Stores the Order name when a prescription is uploaded by customer during order placement.
NULL when prescription is uploaded standalone (home page flow).
"""

import frappe


def execute():
    table_name = "tabUpload Prescription"
    column_name = "order_id"

    check = frappe.db.sql("""
        SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = %s
        AND COLUMN_NAME = %s
    """, (table_name, column_name), as_dict=False)

    if check:
        print(f"✓ {column_name} already exists in {table_name}")
        return

    frappe.db.sql_ddl(f"""
        ALTER TABLE `{table_name}`
        ADD COLUMN `{column_name}` VARCHAR(140) NULL DEFAULT NULL
    """)
    frappe.db.commit()
    print(f"✅ Successfully added {column_name} to {table_name}")
