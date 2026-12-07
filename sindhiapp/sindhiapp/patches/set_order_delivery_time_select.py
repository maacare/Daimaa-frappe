"""
Patch to make Order.delivery_time a Select field.
Slot options are filled dynamically by public/js/order_delivery_slot.js, so the
static options stay empty (server-side Select validation is skipped) and the
stored value is still plain text for the mobile APIs.
"""

import frappe
from frappe.custom.doctype.property_setter.property_setter import make_property_setter


def execute():
    make_property_setter("Order", "delivery_time", "fieldtype", "Select", "Data")

    frappe.clear_cache(doctype="Order")
    frappe.db.commit()

    print("Set Order.delivery_time fieldtype to Select")
