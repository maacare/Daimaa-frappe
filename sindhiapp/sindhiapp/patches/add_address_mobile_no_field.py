"""
Patch to add mobile_no custom field to Address DocType
This field stores the mobile number associated with the address
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    """Add mobile_no field to Address doctype"""

    custom_fields = {
        "Address": [
            {
                "fieldname": "mobile_no",
                "label": "Mobile Number",
                "fieldtype": "Data",
                "insert_after": "pincode",
                "no_copy": 0,
                "description": "Mobile number associated with this address"
            }
        ]
    }

    create_custom_fields(custom_fields)
    frappe.db.commit()

    print("✓ Mobile Number field added to Address DocType")
