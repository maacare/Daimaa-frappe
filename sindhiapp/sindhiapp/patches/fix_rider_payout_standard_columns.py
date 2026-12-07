"""
Add missing standard Frappe columns to tabRider Payout.
Standard columns (parent, parenttype, parentfield) are required
by Frappe's ORM but may be missing from the table.
"""

import frappe


def execute():
	print("\n=== Adding missing standard columns to tabRider Payout ===\n")

	# Check if table exists
	table_exists = frappe.db.sql("""
		SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES
		WHERE TABLE_SCHEMA = DATABASE()
		AND TABLE_NAME = 'tabRider Payout'
	""", as_list=True)

	if not table_exists:
		print("❌ tabRider Payout table does not exist. Skipping patch.")
		return

	standard_columns = [
		("parent",      "VARCHAR(140) DEFAULT NULL"),
		("parenttype",  "VARCHAR(140) DEFAULT NULL"),
		("parentfield", "VARCHAR(140) DEFAULT NULL"),
	]

	for col_name, col_def in standard_columns:
		exists = frappe.db.sql(f"""
			SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
			WHERE TABLE_SCHEMA = DATABASE()
			AND TABLE_NAME = 'tabRider Payout'
			AND COLUMN_NAME = '{col_name}'
		""", as_list=True)

		if exists:
			print(f"✓ {col_name} already exists")
		else:
			frappe.db.sql(f"ALTER TABLE `tabRider Payout` ADD COLUMN `{col_name}` {col_def}")
			print(f"✅ {col_name} added")

	frappe.db.commit()
	print("\n=== Done: Rider Payout standard columns added ===\n")
