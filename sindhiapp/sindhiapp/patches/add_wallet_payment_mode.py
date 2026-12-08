"""
Patch to add 'Wallet payment' to the payment_mode Select field in the Order DocType.
"""

import frappe


def execute():
    current_options = frappe.db.sql("""
        SELECT options FROM `tabDocField`
        WHERE parent = 'Order' AND fieldname = 'payment_mode'
    """, as_list=True)

    if current_options and current_options[0][0]:
        options = current_options[0][0]
        if "Wallet payment" not in options:
            options += "\nWallet payment"
            frappe.db.sql("""
                UPDATE `tabDocField`
                SET options = %s
                WHERE parent = 'Order' AND fieldname = 'payment_mode'
            """, options)
            frappe.clear_cache(doctype="Order")
            frappe.db.commit()
            print("✓ Added 'Wallet payment' to Order payment_mode Select options")
        else:
            print("✓ 'Wallet payment' already exists in payment_mode options")
