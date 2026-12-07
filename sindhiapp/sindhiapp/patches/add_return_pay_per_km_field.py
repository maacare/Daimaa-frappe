"""
Patch: add_return_pay_per_km_field
Adds 'return_pay_per_km' (Currency) column to tabRider Pay Settings.
Default value: 2.00
"""
import frappe


def execute():
    if not frappe.db.table_exists("Rider Pay Settings"):
        return

    if not frappe.db.has_column("Rider Pay Settings", "return_pay_per_km"):
        frappe.db.sql("""
            ALTER TABLE `tabRider Pay Settings`
            ADD COLUMN `return_pay_per_km` decimal(21,9) NOT NULL DEFAULT 2.000000000
        """)
        frappe.db.commit()
