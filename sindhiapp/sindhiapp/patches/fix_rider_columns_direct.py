"""
Direct SQL fix for missing Rider columns
Uses raw SQL INFORMATION_SCHEMA to avoid has_column() failures
Run: bench migrate
"""

import frappe


def execute():
	"""Add missing columns to tabRider using raw SQL"""

	print("\n=== Fixing Rider Table Columns ===")

	# List of columns to add with their definitions
	columns_to_add = {
		'email': "VARCHAR(254) NULL AFTER `last_name`",
		'full_name': "VARCHAR(140) NULL AFTER `email`",
		'profile_photo': "VARCHAR(255) NULL AFTER `full_name`",
		'building_flat_no': "VARCHAR(255) NULL",
		'landmark': "VARCHAR(255) NULL",
		'address': "LONGTEXT NULL",
		'city': "VARCHAR(140) NULL",
		'state': "VARCHAR(140) NULL",
		'pincode': "VARCHAR(20) NULL",
		'is_personal_completed': "TINYINT(1) DEFAULT 0",
		'is_identity_completed': "TINYINT(1) DEFAULT 0",
		'is_vehicle_completed': "TINYINT(1) DEFAULT 0",
		'is_bank_completed': "TINYINT(1) DEFAULT 0",
		'is_submitted': "TINYINT(1) DEFAULT 0",
		'status': "VARCHAR(30) DEFAULT 'Active'",
		'joining_date': "DATE NULL",
		'existing': "TINYINT(1) DEFAULT 0",
	}

	added_count = 0
	existing_count = 0
	error_count = 0

	# First check if table exists using raw SQL
	try:
		result = frappe.db.sql_list("SHOW TABLES LIKE 'tabRider'")
		if not result:
			print("⚠️ Error: tabRider table does not exist in database")
			print("   Please create the Rider DocType first via Frappe Desk or sync")
			return
		print("✓ Table tabRider found in database")
	except Exception as e:
		print(f"⚠️ Could not verify table exists: {str(e)}")
		return

	# Now check and add each column using INFORMATION_SCHEMA
	for col_name, col_def in columns_to_add.items():
		try:
			# Use INFORMATION_SCHEMA to check if column exists (bypasses Frappe's metadata cache)
			check_result = frappe.db.sql(f"""
				SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
				WHERE TABLE_SCHEMA = DATABASE()
				AND TABLE_NAME = 'tabRider'
				AND COLUMN_NAME = '{col_name}'
			""", as_dict=False)

			if check_result and len(check_result) > 0:
				print(f"✓ {col_name} - Already exists")
				existing_count += 1
			else:
				# Column doesn't exist, add it
				frappe.db.sql(f"ALTER TABLE `tabRider` ADD COLUMN `{col_name}` {col_def}")
				print(f"✅ {col_name} - Added successfully")
				added_count += 1

		except Exception as e:
			error_msg = str(e).lower()

			# Check if error indicates column already exists
			if "duplicate column" in error_msg or "already exists" in error_msg:
				print(f"✓ {col_name} - Already exists (detected via error)")
				existing_count += 1
			else:
				print(f"⚠️ {col_name} - Error: {str(e)}")
				error_count += 1

	# Commit changes
	try:
		frappe.db.commit()
		print("\n=== Migration Complete! ===")
		print(f"  ✅ Added: {added_count} columns")
		print(f"  ✓ Already existed: {existing_count} columns")
		if error_count > 0:
			print(f"  ⚠️ Errors: {error_count} columns")
		print()
	except Exception as e:
		print(f"⚠️ Could not commit changes: {str(e)}")
