# Copyright (c) 2022, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe
from frappe import _

def execute(filters=None):
    columns = get_columns()
    data = get_data(filters)
    return columns, data

def get_columns():
    return [
        {"label": _("Address"), "fieldname": "address", "fieldtype": "Data", "width": 350},
        {"label": _("Address Counts"), "fieldname": "address_counts", "fieldtype": "Int", "width": 150},
    ]

def get_data(filters=None):
    # Single SQL query instead of looping
    data = frappe.db.sql("""
        SELECT o.address AS address, COUNT(o.name) AS address_counts
        FROM `tabOrder` o
        WHERE o.address IS NOT NULL
        GROUP BY o.address
        ORDER BY address_counts DESC
    """, as_dict=True)

    return data
