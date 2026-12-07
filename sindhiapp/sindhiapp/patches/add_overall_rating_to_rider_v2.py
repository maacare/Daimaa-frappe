"""
Migration patch to add overall_rating column to tabRider.
Stores the rider's average star rating calculated from tabOrder Feedback
joined on tabOrder.assigned_rider.

v2: new patch name forces re-execution since v1 was already recorded in __PatchLog.
Uses the same pattern as add_rider_workflow_column_1 (INFORMATION_SCHEMA + frappe.db.sql).
Run: bench migrate
"""

import frappe


def execute():
	"""Add overall_rating column to tabRider and back-fill from Order Feedback"""

	# ── 1. Check column existence via INFORMATION_SCHEMA ──
	existing_columns = frappe.db.sql(
		"SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS "
		"WHERE TABLE_NAME = 'tabRider' AND TABLE_SCHEMA = DATABASE()"
	)
	col_names = [row[0] for row in existing_columns]

	if not col_names:
		print("⏭️  tabRider table does not exist yet. Skipping.")
		return

	if "overall_rating" not in col_names:
		frappe.db.sql(
			"ALTER TABLE `tabRider` ADD COLUMN `overall_rating` DECIMAL(5,2) NOT NULL DEFAULT 0"
		)
		frappe.db.commit()
		print("✅ Added overall_rating column to tabRider")
	else:
		print("⏭️  overall_rating column already exists in tabRider")

	# ── 2. Back-fill all existing riders (non-critical: wrapped separately) ──
	try:
		frappe.db.sql("""
			UPDATE `tabRider` r
			SET r.overall_rating = COALESCE((
				SELECT ROUND(AVG(ofb.rating), 2)
				FROM   `tabOrder Feedback` ofb
				INNER JOIN `tabOrder` o ON o.name = ofb.order_id
				WHERE  o.assigned_rider = r.name
			), 0)
		""")
		frappe.db.commit()
		print("✅ overall_rating back-filled for all riders")
	except Exception as e:
		print(f"⚠️  Back-fill skipped (non-critical): {str(e)}")

