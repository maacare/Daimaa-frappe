"""
Migration patch to add contact, name, and location tracking fields to Rider doctype
- full_name: Rider full name (combined first + last name)
- email: Rider email address
- phone: Rider phone number / mobile number
- last_lat: Last known latitude
- last_lng: Last known longitude
- last_location_updated_at: Timestamp of last location update
"""

import frappe


def execute():
	"""Add contact, name, and location tracking fields to Rider table"""

	try:
		# CHECK IF TABLE EXISTS FIRST
		if not frappe.db.table_exists("tabRider"):
			print("⏭️  Rider table does not exist yet. Skipping - will be created during doctype update")
			return

		# Get the columns that exist in the Rider table
		existing_columns = frappe.db.get_table_columns("tabRider")

		# Fields to add
		fields_to_add = {
			"full_name": "varchar(255)",
			"email": "varchar(255)",
			"phone": "varchar(20)",
			"last_lat": "decimal(18, 8)",
			"last_lng": "decimal(18, 8)",
			"last_location_updated_at": "datetime"
		}

		# Add missing columns
		columns_added = []
		for field_name, field_type in fields_to_add.items():
			if field_name not in existing_columns:
				frappe.db.add_column("Rider", field_name, field_type)
				print(f"✅ Added column: {field_name}")
			else:
				print(f"⏭️  Column already exists: {field_name}")

		# Commit changes
		frappe.db.commit()
		print("✅ Migration completed successfully!")

	except Exception as e:
		print(f"❌ Error during migration: {str(e)}")
		frappe.db.rollback()
		raise

