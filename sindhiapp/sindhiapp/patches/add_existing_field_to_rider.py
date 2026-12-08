"""
Migration to add 'existing' column to Rider doctype
Run: bench migrate
"""

import frappe
from frappe.model.utils import getdate


def execute():
    """Add existing column to Rider table"""

    # Check if column already exists
    existing_column = frappe.db.get_table_columns('tabRider')

    if 'existing' not in existing_column:
        # Add the column
        frappe.db.add_column('tabRider', 'existing', 'Check', default=0)
        frappe.db.commit()
        print("✅ Added 'existing' column to tabRider")
    else:
        print("✅ 'existing' column already exists in tabRider")
