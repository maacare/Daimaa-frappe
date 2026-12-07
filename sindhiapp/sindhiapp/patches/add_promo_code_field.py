"""
Patch to add promo_code field to Customer DocType
This patch adds a unique promo code field for referral system
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    """Add promo_code field to Customer doctype"""

    # Define the custom field to add
    custom_fields = {
        "Customer": [
            {
                "fieldname": "promo_code",
                "label": "Promo Code",
                "fieldtype": "Data",
                "insert_after": "referral_code",
                "unique": 1,
                "no_copy": 1,
                "read_only": 0,
                "description": "Unique promo code for referral program"
            }
        ]
    }

    # Create the custom field
    create_custom_fields(custom_fields)

    # Add index for faster lookup
    try:
        if frappe.db.has_column("Customer", "promo_code"):
            frappe.db.sql_ddl("""
                CREATE INDEX IF NOT EXISTS idx_customer_promo_code
                ON `tabCustomer` (`promo_code`)
            """)
            frappe.db.commit()
    except Exception as e:
        frappe.log_error(f"Failed to create promo_code index: {str(e)}", "Patch Error")

    print("✓ Promo Code field added to Customer DocType")
