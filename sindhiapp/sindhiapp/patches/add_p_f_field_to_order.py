"""
Add p_f field to Order DocType
p_f = 1 means prescription flow — show call_customer in order details response
p_f = 0 means no prescription flow — hide call_customer from response
Added via raw SQL to bypass Frappe metadata cache.
"""

import frappe

def execute():
    table_name = "tabOrder"
    column_name = "p_f"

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
        ADD COLUMN `{column_name}` INT(1) NOT NULL DEFAULT 0
    """)
    frappe.db.commit()
    print(f"✅ Successfully added {column_name} to {table_name}")
