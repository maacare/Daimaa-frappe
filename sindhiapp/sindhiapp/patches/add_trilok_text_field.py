import frappe

def execute():
    """Add new text field to Trilok doctype"""

    # Get the Trilok DocType
    trilok_doc = frappe.get_doc('DocType', 'Trilok')

    # Check if field already exists
    if not trilok_doc.get('fields', {'fieldname': 'new_text_field'}):
        # Add the new field
        trilok_doc.append('fields', {
            'fieldname': 'new_text_field',
            'label': 'New Text Field',
            'fieldtype': 'Data',
            'insert_after': 'form',  # Add right after Form field
            'reqd': 0,
            'read_only': 0
        })

        # Save the DocType
        trilok_doc.save()

        # Add column to database
        if not frappe.db.has_column('Trilok', 'new_text_field'):
            frappe.db.add_column('Trilok', 'new_text_field', 'varchar(255)')

        frappe.db.commit()
        print("✓ New text field added to Trilok doctype")
