"""
Create 'Marg Settings' Single DocType.

This patch installs the Marg Settings DocType.
"""

import frappe
import os
import json


def execute():
    """
    Install Marg Settings DocType by reading the JSON file directly.
    """
    try:
        # Check if already exists
        if frappe.db.exists("DocType", "Marg Settings"):
            print("✓ Marg Settings DocType already exists")
            return
        
        # Get the path to the JSON file
        app_path = frappe.get_app_path("sindhiapp")
        json_path = os.path.join(app_path, "sindhiapp", "doctype", "marg_settings", "marg_settings.json")
        
        if not os.path.exists(json_path):
            print(f"⚠️  JSON file not found at: {json_path}")
            print("⚠️  Marg Settings will be auto-loaded during 'Updating DocTypes' phase")
            return
        
        # Read the JSON file
        with open(json_path, 'r') as f:
            doctype_dict = json.load(f)
        
        # Create the DocType document
        doc = frappe.get_doc(doctype_dict)
        doc.flags.ignore_permissions = True
        doc.flags.ignore_mandatory = True
        doc.insert()
        
        frappe.db.commit()
        print("✅ Marg Settings DocType installed successfully")
        
    except Exception as e:
        print(f"⚠️  Marg Settings installation warning: {e}")
        print("⚠️  DocType will be auto-loaded during 'Updating DocTypes' phase")
        import traceback
        traceback.print_exc()
