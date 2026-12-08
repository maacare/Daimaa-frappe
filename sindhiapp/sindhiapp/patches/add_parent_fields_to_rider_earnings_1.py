# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe


def execute():
	"""
	Migration: Add parent/parentfield/parenttype columns to Rider Earnings table
	
	These columns are required by Frappe's base query framework even for regular DocTypes.
	Without them, the SELECT query fails with "Unknown column 'tabRider Earnings.parent'"
	"""
	
	try:
		# Check if table exists
		if not frappe.db.table_exists("tabRider Earnings"):
			frappe.logger().info("⚠️ Rider Earnings table does not exist yet")
			return
		
		# Add parent column if not exists
		if not frappe.db.has_column("tabRider Earnings", "parent"):
			frappe.db.sql("""
				ALTER TABLE `tabRider Earnings` 
				ADD COLUMN `parent` VARCHAR(140) NULL
			""")
			frappe.logger().info("✓ Added 'parent' column to Rider Earnings")
		else:
			frappe.logger().info("'parent' column already exists in Rider Earnings")
		
		# Add parentfield column if not exists
		if not frappe.db.has_column("tabRider Earnings", "parentfield"):
			frappe.db.sql("""
				ALTER TABLE `tabRider Earnings` 
				ADD COLUMN `parentfield` VARCHAR(140) NULL
			""")
			frappe.logger().info("✓ Added 'parentfield' column to Rider Earnings")
		else:
			frappe.logger().info("'parentfield' column already exists in Rider Earnings")
		
		# Add parenttype column if not exists
		if not frappe.db.has_column("tabRider Earnings", "parenttype"):
			frappe.db.sql("""
				ALTER TABLE `tabRider Earnings` 
				ADD COLUMN `parenttype` VARCHAR(140) NULL
			""")
			frappe.logger().info("✓ Added 'parenttype' column to Rider Earnings")
		else:
			frappe.logger().info("'parenttype' column already exists in Rider Earnings")
		
		frappe.db.commit()
		frappe.logger().info("✅ Rider Earnings parent fields migration completed successfully!")
		
	except Exception as e:
		frappe.logger().error(f"❌ Error adding parent fields to Rider Earnings: {str(e)}")
		raise
