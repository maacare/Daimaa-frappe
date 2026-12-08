"""
Add Marg integration fields to Product Master.

New fields:
  - marg_product_code  (Data)   — Marg ItemCode; used as the sync key
  - is_groomed         (Check)  — 1 = Frappe team has enriched the product;
                                   Marg sync will NOT overwrite display fields
  - marg_stock_qty     (Float)  — Last stock quantity received from Marg
  - marg_mrp           (Float)  — MRP as reported by Marg (informational only;
                                   Frappe team sets mrp_price independently)
  - marg_last_synced   (Datetime) — Timestamp of last successful Marg sync
  - marg_dispatch_status (Data) — Last dispatch status received from Marg
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    fields_to_add = [
        {
            "fieldname": "marg_product_code",
            "label": "Marg Product Code",
            "fieldtype": "Data",
            "insert_after": "name",
            "unique": 0,
            "in_list_view": 0,
            "description": "Marg ERP ItemCode — used as sync key. Do not edit manually.",
        },
        {
            "fieldname": "is_groomed",
            "label": "Is Groomed",
            "fieldtype": "Check",
            "default": "0",
            "insert_after": "marg_product_code",
            "description": "Check once image, description, MRP and category are filled. "
                           "Prevents Marg sync from overwriting display fields.",
        },
        {
            "fieldname": "marg_stock_qty",
            "label": "Marg Stock Qty",
            "fieldtype": "Float",
            "default": "0",
            "insert_after": "is_groomed",
            "read_only": 1,
            "description": "Last stock quantity synced from Marg. Read-only.",
        },
        {
            "fieldname": "marg_mrp",
            "label": "Marg MRP (Reference)",
            "fieldtype": "Float",
            "default": "0",
            "insert_after": "marg_stock_qty",
            "read_only": 1,
            "description": "MRP as reported by Marg. Frappe team sets mrp_price independently.",
        },
        {
            "fieldname": "marg_last_synced",
            "label": "Last Synced from Marg",
            "fieldtype": "Datetime",
            "insert_after": "marg_mrp",
            "read_only": 1,
        },
    ]

    existing = set(
        r[0] for r in frappe.db.sql(
            "SELECT fieldname FROM `tabCustom Field` WHERE dt = 'Product Master'"
        )
    )

    new_fields = [f for f in fields_to_add if f["fieldname"] not in existing]

    if not new_fields:
        print("✓ All Marg fields already exist in Product Master")
        return

    create_custom_fields({"Product Master": new_fields})
    frappe.db.commit()
    added = [f["fieldname"] for f in new_fields]
    print(f"✅ Added Marg fields to Product Master: {added}")
