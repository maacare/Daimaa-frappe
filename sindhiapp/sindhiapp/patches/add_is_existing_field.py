"""
Patch to add is_existing field to Customer DocType
Tracks whether customer has completed profile (0=new, 1=existing)
"""
import frappe

def execute():
    """Add is_existing field to Customer doctype"""

    # Check if column already exists
    if not frappe.db.has_column("Customer", "is_existing"):
        frappe.db.sql_ddl("""
            ALTER TABLE `tabCustomer`
            ADD COLUMN `is_existing` INT DEFAULT 0 AFTER `promo_code`
        """)
        frappe.db.commit()
        print("✓ is_existing field added to Customer")
    else:
        print("✓ is_existing field already exists")
