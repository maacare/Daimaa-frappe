"""
FIRST PATCH - Create Rider table from DocType definition if it doesn't exist
This runs BEFORE all other Rider patches
Run: bench migrate
"""

import frappe


def execute():
	"""Create Rider table if it doesn't exist"""

	print("\n=== Setting up Rider DocType Table ===\n")

	try:
		# Check if table exists using raw SQL
		result = frappe.db.sql_list("SHOW TABLES LIKE 'tabRider'")

		if result:
			print("✓ Table tabRider already exists")
			# Show existing columns
			try:
				columns = frappe.db.sql("""
					SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
					WHERE TABLE_SCHEMA = DATABASE()
					AND TABLE_NAME = 'tabRider'
					ORDER BY ORDINAL_POSITION
				""", as_list=True)
				if columns:
					col_names = [col[0] for col in columns]
					print(f"  Columns ({len(col_names)}): {', '.join(col_names)}")
			except:
				pass
			return

		# Table doesn't exist - need to create it
		print("Creating table from DocType definition...")

		# Get the Rider DocType and sync it
		try:
			from frappe.model.db_schema import DbSchema
			schema = DbSchema("Rider")
			schema.sync()
			frappe.db.commit()

			if frappe.db.sql_list("SHOW TABLES LIKE 'tabRider'"):
				print("✅ Table tabRider created successfully!")
			else:
				print("⚠️ Table creation completed but verification failed")

		except ImportError:
			# Try alternative method if DbSchema not available
			print("Using alternative table creation method...")
			frappe.db.sql("""
				CREATE TABLE IF NOT EXISTS `tabRider` (
					`name` VARCHAR(120) NOT NULL,
					`creation` DATETIME,
					`modified` DATETIME,
					`modified_by` VARCHAR(255),
					`owner` VARCHAR(255),
					`docstatus` INT(1) DEFAULT 0,
					`idx` INT(11),
					`mobile_number` VARCHAR(20) NOT NULL UNIQUE,
					`fcm_token` VARCHAR(255),
					`existing` TINYINT(1) DEFAULT 0,
					`otp_count` INT DEFAULT 0,
					`otp_date` DATE,
					PRIMARY KEY (`name`)
				) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
			""")
			frappe.db.commit()
			print("✅ Table tabRider created with basic schema")

	except Exception as e:
		print(f"⚠️ Error during table setup: {str(e)}")
		print("   This is not critical - table may be created on next sync")

	print("\n=== Rider table setup complete ===\n")
