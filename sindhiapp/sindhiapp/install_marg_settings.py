#!/usr/bin/env python3
"""
Manual installation script for Marg Settings DocType.

Run this from your bench directory:
    bench --site <site-name> execute sindhiapp.install_marg_settings

This bypasses the patch system and directly installs the DocType.
"""

import frappe
import os
import json


def install_marg_settings():
    """
    Manually install Marg Settings DocType from JSON file.
    """
    print("\n" + "="*60)
    print("  Marg Settings DocType Manual Installation")
    print("="*60 + "\n")
    
    try:
        # Check if already exists
        if frappe.db.exists("DocType", "Marg Settings"):
            print("✓ Marg Settings DocType already exists in database")
            
            # Verify it's properly installed
            doc = frappe.get_doc("DocType", "Marg Settings")
            print(f"  - Name: {doc.name}")
            print(f"  - Module: {doc.module}")
            print(f"  - Is Single: {doc.issingle}")
            print(f"  - Fields: {len(doc.fields)}")
            print("\n✅ Marg Settings is properly installed!")
            return
        
        print("⚙️  Installing Marg Settings DocType...")
        
        # Get the path to the JSON file
        app_path = frappe.get_app_path("sindhiapp")
        json_path = os.path.join(app_path, "sindhiapp", "doctype", "marg_settings", "marg_settings.json")
        
        print(f"  📁 JSON path: {json_path}")
        
        if not os.path.exists(json_path):
            print(f"\n❌ ERROR: JSON file not found!")
            print(f"   Expected at: {json_path}")
            print(f"\n   Please verify the file exists in your sindhiapp installation.")
            return
        
        print(f"  ✓ JSON file found")
        
        # Read the JSON file
        with open(json_path, 'r', encoding='utf-8') as f:
            doctype_dict = json.load(f)
        
        print(f"  ✓ JSON loaded ({len(doctype_dict.get('fields', []))} fields)")
        
        # Create the DocType document
        print("  ⚙️  Creating DocType document...")
        doc = frappe.get_doc(doctype_dict)
        doc.flags.ignore_permissions = True
        doc.flags.ignore_mandatory = True
        doc.flags.ignore_validate = True
        
        # Insert into database
        doc.insert()
        
        print("  ✓ DocType inserted into database")
        
        # Commit the transaction
        frappe.db.commit()
        
        print("  ✓ Transaction committed")
        
        # Verify installation
        if frappe.db.exists("DocType", "Marg Settings"):
            print("\n✅ SUCCESS: Marg Settings DocType installed successfully!")
            print("\nNext steps:")
            print("  1. Open Frappe Desk")
            print("  2. Search for 'Marg Settings'")
            print("  3. Fill in your Marg credentials")
            print("  4. Save")
        else:
            print("\n⚠️  WARNING: DocType may not have been installed correctly")
            print("   Please check Frappe logs for errors")
        
    except Exception as e:
        print(f"\n❌ ERROR: Failed to install Marg Settings")
        print(f"   Error: {str(e)}")
        print("\nFull traceback:")
        import traceback
        traceback.print_exc()
        print("\nTroubleshooting:")
        print("  1. Check file permissions on the JSON file")
        print("  2. Verify the JSON syntax is valid")
        print("  3. Check Frappe error logs")
    
    print("\n" + "="*60 + "\n")


if __name__ == "__main__":
    install_marg_settings()
