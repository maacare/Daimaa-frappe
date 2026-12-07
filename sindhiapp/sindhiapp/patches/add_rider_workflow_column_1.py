"""
Migration patch to add rider_workflow column to tabRider.
Stores the current workflow state of the order the rider is acting on.
"""

import frappe


def execute():
	"""Add rider_workflow column to Rider table"""

	try:
		# Use direct SQL to check column existence — avoids frappe.db.table_exists quirks
		existing_columns = frappe.db.sql(
			"SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'tabRider' AND TABLE_SCHEMA = DATABASE()"
		)
		col_names = [row[0] for row in existing_columns]

		if not col_names:
			print("⏭️  tabRider table does not exist yet. Skipping.")
			return

		if "rider_workflow" not in col_names:
			frappe.db.sql("ALTER TABLE `tabRider` ADD COLUMN `rider_workflow` VARCHAR(140) DEFAULT NULL")
			frappe.db.commit()
			print("✅ Added rider_workflow column to tabRider")
		else:
			print("⏭️  rider_workflow column already exists in tabRider")

	except Exception as e:
		print(f"❌ Error adding rider_workflow column: {str(e)}")
		raise
