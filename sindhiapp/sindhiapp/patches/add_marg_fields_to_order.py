"""
Add Marg integration fields to Order.

New fields:
  - marg_order_id       (Data)  — Marg's order reference returned by InsertOrderDetailB2C
  - marg_dispatch_status (Data) — Last dispatch status polled from LiveOrderDispatchStatus2017
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    fields_to_add = [
        {
            "fieldname": "marg_order_id",
            "label": "Marg Order ID",
            "fieldtype": "Data",
            "insert_after": "name",
            "read_only": 1,
            "description": "Marg ERP order reference. Set automatically after push.",
        },
        {
            "fieldname": "marg_dispatch_status",
            "label": "Marg Dispatch Status",
            "fieldtype": "Data",
            "insert_after": "marg_order_id",
            "read_only": 1,
            "description": "Last dispatch status received from Marg LiveOrderDispatchStatus2017.",
        },
    ]

    existing = set(
        r[0] for r in frappe.db.sql(
            "SELECT fieldname FROM `tabCustom Field` WHERE dt = 'Order'"
        )
    )

    new_fields = [f for f in fields_to_add if f["fieldname"] not in existing]

    if not new_fields:
        print("✓ All Marg fields already exist in Order")
        return

    create_custom_fields({"Order": new_fields})
    frappe.db.commit()
    added = [f["fieldname"] for f in new_fields]
    print(f"✅ Added Marg fields to Order: {added}")
