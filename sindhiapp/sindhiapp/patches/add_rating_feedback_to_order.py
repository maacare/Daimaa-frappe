"""
Patch to add 'Rating And Feedback' section to the Order DocType.
This allows admins to view customer ratings and feedback directly on the Order form.
Only displays for delivered orders with 2 fields: Rating and Feedback.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    # Delete existing custom fields if they exist (to remove conflicts from previous patch run)
    for fieldname in ["rating_and_feedback_section", "customer_rating", "customer_review"]:
        existing_field = frappe.db.exists("Custom Field", {"fieldname": fieldname, "dt": "Order"})
        if existing_field:
            frappe.delete_doc("Custom Field", existing_field, force=1)
            frappe.logger().info(f"Deleted conflicted custom field: {fieldname}")

    # Clear cache before creating new fields
    frappe.clear_cache(doctype="Order")
    frappe.db.commit()

    # Now create the new clean fields
    create_custom_fields({
        "Order": [
            {
                "fieldname": "rating_and_feedback_section",
                "fieldtype": "Section Break",
                "label": "Rating And Feedback",
                "insert_after": "delivery_type",
                "depends_on": "eval:doc.workflow_state == 'Delivered'",
            },
            {
                "fieldname": "customer_rating",
                "fieldtype": "Rating",
                "label": "Rating",
                "insert_after": "rating_and_feedback_section",
                "read_only": 1,
                "in_list_view": 0,
                "depends_on": "eval:doc.workflow_state == 'Delivered'",
            },
            {
                "fieldname": "customer_review",
                "fieldtype": "Text Editor",
                "label": "Feedback",
                "insert_after": "customer_rating",
                "read_only": 1,
                "in_list_view": 0,
                "depends_on": "eval:doc.workflow_state == 'Delivered'",
            },
        ]
    })

    frappe.clear_cache(doctype="Order")
    frappe.db.commit()

    frappe.logger().info("Successfully added 'Rating And Feedback' section to Order DocType")
    print("✅ Added 'Rating And Feedback' section to Order DocType")



