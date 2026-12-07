"""
Patch to add social authentication fields to Customer DocType
This patch adds Google ID, Facebook ID, Apple ID, Auth Provider, and Profile Picture fields
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    """Add social auth fields to Customer doctype"""
    
    # Define the custom fields to add
    custom_fields = {
        "Customer": [
            {
                "fieldname": "social_auth_section",
                "label": "Social Authentication",
                "fieldtype": "Section Break",
                "insert_after": "fcm_token",
                "collapsible": 1
            },
            {
                "fieldname": "google_id",
                "label": "Google ID",
                "fieldtype": "Data",
                "insert_after": "social_auth_section",
                "read_only": 1,
                "unique": 0,
                "no_copy": 1,
                "description": "Google User ID for social login"
            },
            {
                "fieldname": "facebook_id",
                "label": "Facebook ID",
                "fieldtype": "Data",
                "insert_after": "google_id",
                "read_only": 1,
                "unique": 0,
                "no_copy": 1,
                "description": "Facebook User ID for social login"
            },
            {
                "fieldname": "apple_id",
                "label": "Apple ID",
                "fieldtype": "Data",
                "insert_after": "facebook_id",
                "read_only": 1,
                "unique": 0,
                "no_copy": 1,
                "description": "Apple User ID for social login"
            },
            {
                "fieldname": "column_break_social",
                "fieldtype": "Column Break",
                "insert_after": "apple_id"
            },
            {
                "fieldname": "auth_provider",
                "label": "Auth Provider",
                "fieldtype": "Select",
                "options": "phone\ngoogle\nfacebook\napple",
                "default": "phone",
                "insert_after": "column_break_social",
                "read_only": 1,
                "description": "Primary authentication method used"
            },
            {
                "fieldname": "profile_picture",
                "label": "Profile Picture",
                "fieldtype": "Data",
                "insert_after": "auth_provider",
                "read_only": 1,
                "description": "Profile picture URL from social provider"
            }
        ]
    }
    
    # Create the custom fields
    create_custom_fields(custom_fields)
    #test2
    # Add indexes for faster lookup (using raw SQL for performance)
    try:
        # Check if columns exist before creating indexes
        if frappe.db.has_column("Customer", "google_id"):
            frappe.db.sql_ddl("""
                CREATE INDEX IF NOT EXISTS idx_customer_google_id 
                ON `tabCustomer` (`google_id`)
            """)
        
        if frappe.db.has_column("Customer", "facebook_id"):
            frappe.db.sql_ddl("""
                CREATE INDEX IF NOT EXISTS idx_customer_facebook_id 
                ON `tabCustomer` (`facebook_id`)
            """)
        
        if frappe.db.has_column("Customer", "apple_id"):
            frappe.db.sql_ddl("""
                CREATE INDEX IF NOT EXISTS idx_customer_apple_id 
                ON `tabCustomer` (`apple_id`)
            """)
            
        frappe.db.commit()
        
    except Exception as e:
        # Log but don't fail if index creation fails
        frappe.log_error(f"Failed to create social auth indexes: {str(e)}", "Patch Error")
    
    print("✓ Social authentication fields added to Customer DocType")
