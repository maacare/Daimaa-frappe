# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe


def execute():
	"""
	Migration: Add parent/parentfield/parenttype columns to Rider Payout table
	
	These columns are required by Frappe's base query framework even for regular DocTypes.
	Without them, the INSERT query fails with "Unknown column 'parent' in 'INSERT INTO'"
	"""
	
	try:
		# Check if table exists
		if not frappe.db.table_exists("tabRider Payout"):
			frappe.logger().info("⚠️ Rider Payout table does not exist yet")
			return
		
		# Add parent column if not exists
		if not frappe.db.has_column("tabRider Payout", "parent"):
			frappe.db.sql("""
				ALTER TABLE `tabRider Payout` 
				ADD COLUMN `parent` VARCHAR(140) NULL
			""")
			frappe.logger().info("✓ Added 'parent' column to Rider Payout")
		else:
			frappe.logger().info("'parent' column already exists in Rider Payout")
		
		# Add parentfield column if not exists
		if not frappe.db.has_column("tabRider Payout", "parentfield"):
			frappe.db.sql("""
				ALTER TABLE `tabRider Payout` 
				ADD COLUMN `parentfield` VARCHAR(140) NULL
			""")
			frappe.logger().info("✓ Added 'parentfield' column to Rider Payout")
		else:
			frappe.logger().info("'parentfield' column already exists in Rider Payout")
		
		# Add parenttype column if not exists
		if not frappe.db.has_column("tabRider Payout", "parenttype"):
			frappe.db.sql("""
				ALTER TABLE `tabRider Payout` 
				ADD COLUMN `parenttype` VARCHAR(140) NULL
			""")
			frappe.logger().info("✓ Added 'parenttype' column to Rider Payout")
		else:
			frappe.logger().info("'parenttype' column already exists in Rider Payout")
		
		frappe.db.commit()
		frappe.logger().info("✅ Rider Payout parent fields migration completed successfully!")
		
	except Exception as e:
		frappe.logger().error(f"❌ Error adding parent fields to Rider Payout: {str(e)}")
		raise
