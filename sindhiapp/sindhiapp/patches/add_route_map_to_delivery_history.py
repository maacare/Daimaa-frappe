import frappe


def execute():
	"""
	Migration: Add route_map_url and pickup/drop coordinate columns to
	tabDelivery_History for storing the delivery route snapshot image URL.

	Adds:
	  - route_map_url   TEXT        Google Maps Static API URL generated at arrived_at_store
	  - pickup_lat      DECIMAL     Store latitude captured during delivery
	  - pickup_lng      DECIMAL     Store longitude captured during delivery
	  - drop_lat        DECIMAL     Customer drop latitude captured during delivery
	  - drop_lng        DECIMAL     Customer drop longitude captured during delivery
	"""

	cols = [
		("route_map_url", "TEXT NULL"),
		("pickup_lat",    "DECIMAL(10,7) NULL"),
		("pickup_lng",    "DECIMAL(10,7) NULL"),
		("drop_lat",      "DECIMAL(10,7) NULL"),
		("drop_lng",      "DECIMAL(10,7) NULL"),
	]

	for col, defn in cols:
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
