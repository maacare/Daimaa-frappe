import frappe


def execute():
    if not frappe.db.has_column("Active Cart", "child_customer_id"):
        frappe.db.sql("""
            ALTER TABLE `tabActive Cart`
            ADD COLUMN `child_customer_id` VARCHAR(255) NULL DEFAULT NULL
            COMMENT 'Populated when cart belongs to a child customer (CHILD-xxx)'
        """)
        frappe.db.commit()
        print("Added column 'child_customer_id' to tabActive Cart.")
    else:
        print("Column 'child_customer_id' already exists in tabActive Cart — skipping.")
