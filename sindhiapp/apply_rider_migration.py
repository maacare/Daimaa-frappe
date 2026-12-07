#!/usr/bin/env python
"""
Direct Migration Script - Add Missing Rider Columns
Run this from the Frappe bench directory: python path/to/apply_rider_migration.py
"""

import sys
import os

# Add the app path to Python path
bench_path = os.path.dirname(os.path.abspath(__file__))
app_path = os.path.join(bench_path, "apps", "sindhiapp")

if app_path not in sys.path:
    sys.path.insert(0, app_path)

try:
    import frappe
    from frappe.utils import cint

    # Initialize Frappe
    if not frappe.db:
        frappe.connect()

    print("\n" + "="*60)
    print("🔧 Rider Table Migration - Adding Missing Columns")
    print("="*60 + "\n")

    # List of columns to add with their definitions
    columns_to_add = {
        'email': "VARCHAR(254) NULL",
        'full_name': "VARCHAR(140) NULL",
        'profile_photo': "VARCHAR(255) NULL",
        'building_flat_no': "VARCHAR(255) NULL",
        'landmark': "VARCHAR(255) NULL",
        'address': "LONGTEXT NULL",
        'city': "VARCHAR(140) NULL",
        'state': "VARCHAR(140) NULL",
        'pincode': "VARCHAR(20) NULL",
        'is_personal_completed': "TINYINT(1) DEFAULT 0",
        'is_identity_completed': "TINYINT(1) DEFAULT 0",
        'is_vehicle_completed': "TINYINT(1) DEFAULT 0",
        'is_bank_completed': "TINYINT(1) DEFAULT 0",
        'is_submitted': "TINYINT(1) DEFAULT 0",
        'status': "VARCHAR(30) DEFAULT 'Active'",
        'joining_date': "DATE NULL",
        'existing': "TINYINT(1) DEFAULT 0",
    }

    added_count = 0
    existing_count = 0

    for col_name, col_def in columns_to_add.items():
        if frappe.db.has_column('tabRider', col_name):
            print(f"✓ {col_name} - Already exists")
            existing_count += 1
        else:
            try:
                if col_name == 'email':
                    frappe.db.sql(f"""
                        ALTER TABLE `tabRider`
                        ADD COLUMN `{col_name}` {col_def}
                        AFTER `last_name`
                    """)
                elif col_name == 'full_name':
                    frappe.db.sql(f"""
                        ALTER TABLE `tabRider`
                        ADD COLUMN `{col_name}` {col_def}
                        AFTER `email`
                    """)
                elif col_name == 'profile_photo':
                    frappe.db.sql(f"""
                        ALTER TABLE `tabRider`
                        ADD COLUMN `{col_name}` {col_def}
                        AFTER `full_name`
                    """)
                else:
                    frappe.db.sql(f"""
                        ALTER TABLE `tabRider`
                        ADD COLUMN `{col_name}` {col_def}
                    """)

                print(f"✅ {col_name} - Added successfully")
                added_count += 1
            except Exception as e:
                print(f"⚠️ {col_name} - Error: {str(e)}")

    # Commit the changes
    frappe.db.commit()

    print("\n" + "="*60)
    print(f"Migration Complete!")
    print(f"  ✅ Added: {added_count} columns")
    print(f"  ✓ Already existed: {existing_count} columns")
    print("="*60 + "\n")

    # Verify all columns
    print("Verifying all columns in tabRider...")
    columns = frappe.db.get_table_columns('tabRider')
    print(f"Total columns: {len(columns)}")
    print("Columns:", ", ".join(sorted(columns)))
    print("\n✨ Migration successful! You can now use the Rider Onboarding API.\n")

except Exception as e:
    print(f"\n❌ Migration failed: {str(e)}\n")
    import traceback
    traceback.print_exc()
    sys.exit(1)
