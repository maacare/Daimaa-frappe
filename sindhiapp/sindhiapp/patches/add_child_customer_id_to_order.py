import frappe


def execute():
    if not frappe.db.has_column("Order", "child_customer_id"):
        frappe.db.sql("""
            ALTER TABLE `tabOrder`
            ADD COLUMN `child_customer_id` VARCHAR(255) NULL DEFAULT NULL
            COMMENT 'Populated when order is placed by a child customer (CHILD-xxx)'
        """)
        frappe.db.commit()
