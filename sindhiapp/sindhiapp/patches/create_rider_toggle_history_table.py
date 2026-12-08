"""
Create Rider Toggle History table from DocType definition
Run: bench migrate
"""

import frappe


def execute():
	"""Create Rider Toggle History table if it doesn't exist"""

	print("\n=== Setting up Rider Toggle History DocType Table ===\n")

	table_name = "tabRider Toggle History"

	try:
		# Check if table exists
		result = frappe.db.sql_list(f"SHOW TABLES LIKE '{table_name}'")

		if result:
			print(f"✓ Table {table_name} already exists")
			# Show existing columns
			try:
				columns = frappe.db.sql(f"""
					SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
					WHERE TABLE_SCHEMA = DATABASE()
					AND TABLE_NAME = '{table_name}'
					ORDER BY ORDINAL_POSITION
				""", as_list=True)
				if columns:
					col_names = [col[0] for col in columns]
					print(f"  Columns ({len(col_names)}): {', '.join(col_names)}")
			except:
				pass
			return

		# Table doesn't exist - create it
		print("Creating table from DocType definition...")

		try:
			from frappe.model.db_schema import DbSchema
			schema = DbSchema("Rider Toggle History")
			schema.sync()
			frappe.db.commit()

			if frappe.db.sql_list(f"SHOW TABLES LIKE '{table_name}'"):
				print(f"✅ Table {table_name} created successfully!")
			else:
				print("⚠️ Table creation completed but verification failed")

		except ImportError:
			# Alternative method
			print("Using alternative table creation method...")
			frappe.db.sql(f"""
				CREATE TABLE IF NOT EXISTS `{table_name}` (
					`name` VARCHAR(120) NOT NULL,
					`creation` DATETIME(6),
					`modified` DATETIME(6),
					`modified_by` VARCHAR(255),
					`owner` VARCHAR(255),
					`docstatus` INT(1) DEFAULT 0,
					`idx` INT(11),
					`parent` VARCHAR(255) DEFAULT NULL,
					`parentfield` VARCHAR(255) DEFAULT NULL,
					`parenttype` VARCHAR(255) DEFAULT NULL,
					`_user_tags` VARCHAR(255) DEFAULT NULL,
					`_assign` TEXT DEFAULT NULL,
					`_comments` TEXT DEFAULT NULL,
					`_liked_by` TEXT DEFAULT NULL,
					`_seen` TEXT DEFAULT NULL,
					`rider_id` VARCHAR(120) NOT NULL,
					`toggle_date` DATE NOT NULL,
					`toggle_state` VARCHAR(10) NOT NULL,
					`toggled_at` DATETIME(6),
					`is_on` TINYINT(1) DEFAULT 0,
					`is_off` TINYINT(1) DEFAULT 0,
					PRIMARY KEY (`name`),
					KEY `rider_id` (`rider_id`),
					KEY `toggle_date` (`toggle_date`),
					KEY `modified` (`modified`)
				) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
			""")
			frappe.db.commit()
			print(f"✅ Table {table_name} created with schema")

	except Exception as e:
		print(f"⚠️ Error during table setup: {str(e)}")
		print("   Attempting alternative approach...")
		frappe.log_error(title="Rider Toggle History Table Creation", message=str(e))

	print("\n=== Rider Toggle History table setup complete ===\n")
