"""
Migration to create Rider and Rider OTP Logs doctypes
Run: bench migrate
"""

import frappe
from frappe.desk.form.assign_to import add_assignment


def execute():
    """Create Rider and Rider OTP Logs doctypes if they don't exist"""

    # List of doctypes to create
    doctypes_to_create = [
        {
            "name": "Rider",
            "label": "Rider",
            "doctype": "DocType"
        },
        {
            "name": "Rider OTP Logs",
            "label": "Rider OTP Logs",
            "doctype": "DocType"
        }
    ]

    for doctype_info in doctypes_to_create:
        # Check if doctype already exists
        if frappe.db.exists("DocType", doctype_info["name"]):
            print(f"DocType {doctype_info['name']} already exists. Skipping...")
        else:
            print(f"Creating DocType: {doctype_info['name']}")
            # Frappe will auto-create from JSON files in the doctype folder
            frappe.db.commit()

    print("Migration completed successfully!")
