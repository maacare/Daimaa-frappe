"""
Patch to add 'Self Pickup', 'Pay at store' and 'Wallet payment' as valid options
to the payment_mode Select field in the Order DocType.
"""

import frappe


def execute():
    # Current options: (blank), Cash On Delivery, Razorpay, PhonePe
    # Adding: Self Pickup, Pay at store, Wallet payment
    new_options = "\nCash On Delivery\nRazorpay\nPhonePe\nSelf Pickup\nPay at store\nWallet payment"

    frappe.db.sql("""
        UPDATE `tabDocField`
        SET options = %s
        WHERE parent = 'Order' AND fieldname = 'payment_mode'
    """, new_options)

    frappe.clear_cache(doctype="Order")
    frappe.db.commit()

    print("✓ Added 'Self Pickup', 'Pay at store' and 'Wallet payment' to Order payment_mode Select options")
