# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe


def execute():
	"""
	Migration: Fix Rider Earnings field types
	
	Changes:
	- today_deliveries: Int → Currency (DECIMAL)
	- this_week_deliveries: Int → Currency (DECIMAL)
	- fixed_amount: Add read_only and in_list_view
	"""
	
	try:
		# Check if table exists
		if not frappe.db.table_exists("tabRider Earnings"):
			frappe.logger().info("⚠️ Rider Earnings table does not exist yet")
			return
		
		# Change today_deliveries from Int to Currency (DECIMAL)
		frappe.db.sql("""
			ALTER TABLE `tabRider Earnings` 
			MODIFY COLUMN `today_deliveries` DECIMAL(21,9) NULL DEFAULT 0
		""")
		frappe.logger().info("✓ Changed today_deliveries to Currency type")
		
		# Change this_week_deliveries from Int to Currency (DECIMAL)
		frappe.db.sql("""
			ALTER TABLE `tabRider Earnings` 
			MODIFY COLUMN `this_week_deliveries` DECIMAL(21,9) NULL DEFAULT 0
		""")
		frappe.logger().info("✓ Changed this_week_deliveries to Currency type")
		
		# Set default values for bonus and deduction fields if NULL
		frappe.db.sql("""
			UPDATE `tabRider Earnings` 
			SET 
				incentives = COALESCE(incentives, 0),
				ontime_bonus = COALESCE(ontime_bonus, 0),
				shift_bonus = COALESCE(shift_bonus, 0),
				rating_bonus = COALESCE(rating_bonus, 0),
				refer_earn = COALESCE(refer_earn, 0),
				deductions = COALESCE(deductions, 0)
			WHERE incentives IS NULL 
			   OR ontime_bonus IS NULL 
			   OR shift_bonus IS NULL 
			   OR rating_bonus IS NULL 
			   OR refer_earn IS NULL 
			   OR deductions IS NULL
		""")
		frappe.logger().info("✓ Set default 0 values for bonus and deduction fields")
		
		frappe.db.commit()
		
		# Reload the DocType to apply JSON changes
		frappe.reload_doc("sindhiapp", "doctype", "rider_earnings", force=True)
		frappe.logger().info("✓ Reloaded Rider Earnings DocType")
		
		frappe.logger().info("✅ Rider Earnings field types migration completed successfully!")
		
	except Exception as e:
		frappe.logger().error(f"❌ Error fixing Rider Earnings field types: {str(e)}")
		raise
