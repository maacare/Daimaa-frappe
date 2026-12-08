"""
Migration: Add email column to Rider DocType
Run: bench migrate
"""

import frappe
from frappe.model.utils import rename_field


def execute():
	"""Add email column to tabRider if it doesn't exist"""

	try:
		# Check if email column already exists using INFORMATION_SCHEMA (bypasses Frappe metadata cache)
		result = frappe.db.sql("""
			SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
			WHERE TABLE_SCHEMA = DATABASE()
			AND TABLE_NAME = 'tabRider'
			AND COLUMN_NAME = 'email'
		""", as_dict=False)

		if result and len(result) > 0:
			frappe.logger().info("Email column already exists in tabRider")
			return

		# Add email column after last_name
		frappe.db.sql("""
			ALTER TABLE `tabRider`
			ADD COLUMN `email` VARCHAR(254) NULL
			AFTER `last_name`
		""")

		frappe.logger().info("✅ Successfully added email column to tabRider")
	except Exception as e:
		frappe.logger().error(f"Error adding email column: {str(e)}")
