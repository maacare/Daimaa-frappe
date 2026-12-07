"""
Add is_subscription field to Product Master DocType
This field indicates whether the product is available for subscription
- 0 = Not a subscription product
- 1 = Subscription product
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    if frappe.db.has_column("Product Master", "is_subscription"):
        print("✓ is_subscription already exists in tabProduct Master")
        return

    create_custom_fields({
        "Product Master": [
            {
                "fieldname": "is_subscription",
                "label": "Is Subscription",
                "fieldtype": "Check",
                "default": "0",
                "insert_after": "prescription_required"
            }
        ]
    })
    frappe.db.commit()
    print("✅ Successfully added is_subscription to Product Master")
