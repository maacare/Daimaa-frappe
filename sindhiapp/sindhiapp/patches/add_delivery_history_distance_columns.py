import frappe


def execute():
	"""
	Migration: Add actual distance and time columns to tabDelivery_History.

	Adds:
	  - actual_forward_distance  DECIMAL(10,3)  km store → customer
	  - actual_backward_distance DECIMAL(10,3)  km customer → store
	  - actual_forward_time      INT            minutes for forward trip
	  - actual_backward_time     INT            minutes for return trip
	"""

	cols = [
		("actual_forward_distance",  "DECIMAL(10,3) NOT NULL DEFAULT 0"),
		("actual_backward_distance", "DECIMAL(10,3) NOT NULL DEFAULT 0"),
		("actual_forward_time",      "INT NOT NULL DEFAULT 0"),
		("actual_backward_time",     "INT NOT NULL DEFAULT 0"),
	]

	for col, defn in cols:
		# Check if column already exists before trying to add
		existing = frappe.db.sql(
			"SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
			"WHERE TABLE_SCHEMA = DATABASE() "
			"AND TABLE_NAME = 'tabDelivery_History' "
			"AND COLUMN_NAME = %s",
			col
		)
		if existing:
			print(f"Column '{col}' already exists in tabDelivery_History, skipping.")
			continue

		try:
			frappe.db.sql(f"ALTER TABLE `tabDelivery_History` ADD COLUMN `{col}` {defn}")
			frappe.db.commit()
			print(f"Added column '{col}' to tabDelivery_History.")
		except Exception as e:
			print(f"Could not add column '{col}': {str(e)}")
