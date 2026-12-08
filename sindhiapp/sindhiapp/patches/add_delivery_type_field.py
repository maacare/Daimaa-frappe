"""
Patch to add 'delivery_type' field to the Order DocType.
This field stores the delivery type selected by the user (e.g. Normal Delivery, Self Pickup).
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    create_custom_fields({
        "Order": [
            {
                "fieldname": "delivery_type_section",
                "fieldtype": "Section Break",
                "label": "Delivery Type",
                "insert_after": "delivery_time",
            },
            {
                "fieldname": "delivery_type",
                "fieldtype": "Data",
                "label": "Delivery Type",
                "insert_after": "delivery_type_section",
                "in_list_view": 0,
                "read_only": 1,
            },
        ]
    })

    frappe.clear_cache(doctype="Order")
    frappe.db.commit()

    print("Added 'delivery_type' field to Order DocType")
