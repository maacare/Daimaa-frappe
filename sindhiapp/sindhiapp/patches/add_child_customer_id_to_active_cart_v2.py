import frappe


def execute():
    # v2: re-run in case the original patch was logged as executed without
    # actually creating the column (e.g. skipped due to a previous failed migration).
    try:
        columns = frappe.db.sql(
            "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA = DATABASE() "
            "AND TABLE_NAME = 'tabActive Cart' "
            "AND COLUMN_NAME = 'child_customer_id'"
        )
        if not columns:
            frappe.db.sql("""
                ALTER TABLE `tabActive Cart`
                ADD COLUMN `child_customer_id` VARCHAR(255) NULL DEFAULT NULL
                COMMENT 'Populated when cart belongs to a child customer (CHILD-xxx)'
            """)
            frappe.db.commit()
            print("v2: Added column 'child_customer_id' to tabActive Cart.")
        else:
            print("v2: Column 'child_customer_id' already exists in tabActive Cart — skipping.")
    except Exception as e:
        print("v2: Error adding child_customer_id to tabActive Cart: {0}".format(str(e)))
        raise
