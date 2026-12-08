"""
Add call_customer field to Order DocType
This field indicates whether customer needs to be called for prescription verification
- 0 = Customer has prescription, no call needed
- 1 = Customer doesn't have prescription, needs to be called
"""

import frappe

def execute():
    table_name = "tabOrder"
    column_name = "call_customer"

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
