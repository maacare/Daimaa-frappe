"""
Add view_in_customer_app column to tabWorkflow Document State.

This allows admins to mark which Order workflow states should be visible
in the customer app's order tracking screen.
- 1 = Show this status in customer app (admin sets via Workflow form)
- 0 = Internal/hidden status (default)

The get_oreder_details_api returns 'allowed_order_statuses' — a list of
state names where view_in_customer_app = 1 — so the customer app knows
exactly which statuses to display in the order timeline.
"""

import frappe


def execute():
    table_name = "tabWorkflow Document State"
    column_name = "view_in_customer_app"

    check = frappe.db.sql("""
        SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = %s
        AND COLUMN_NAME = %s
    """, (table_name, column_name), as_dict=False)

    if check:
        print(f"✓ {column_name} already exists in `{table_name}`")
        return

    frappe.db.sql_ddl(f"""
        ALTER TABLE `{table_name}`
        ADD COLUMN `{column_name}` INT(1) NOT NULL DEFAULT 0
    """)
    frappe.db.commit()
    print(f"✅ Successfully added `{column_name}` to `{table_name}`")
