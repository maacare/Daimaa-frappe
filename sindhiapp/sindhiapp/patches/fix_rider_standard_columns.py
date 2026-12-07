"""
Add missing standard Frappe columns to tabRider.
Standard columns (parent, parenttype, parentfield, idx) are required
by Frappe's list view and db_query but were missing from the table.
"""

import frappe


def execute():
	print("\n=== Adding missing standard columns to tabRider ===\n")

	standard_columns = [
		("parent",      "VARCHAR(255) DEFAULT NULL"),
		("parenttype",  "VARCHAR(255) DEFAULT NULL"),
		("parentfield", "VARCHAR(255) DEFAULT NULL"),
		("idx",         "INT(11) DEFAULT 0"),
	]

	for col_name, col_def in standard_columns:
		exists = frappe.db.sql(f"""
			SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
			WHERE TABLE_SCHEMA = DATABASE()
			AND TABLE_NAME = 'tabRider'
			AND COLUMN_NAME = '{col_name}'
		""", as_list=True)

		if exists:
			print(f"✓ {col_name} already exists")
		else:
			frappe.db.sql(f"ALTER TABLE `tabRider` ADD COLUMN `{col_name}` {col_def}")
			print(f"✅ {col_name} added")

	frappe.db.commit()
	print("\n=== Done ===\n")
