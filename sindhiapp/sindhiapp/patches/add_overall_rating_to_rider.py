"""
Migration: Add overall_rating column to Rider DocType and back-fill from Order Feedback.
Run: bench migrate
"""
import frappe


def execute():
	"""
	1. Add overall_rating (DECIMAL 5,2) column to tabRider if missing.
	2. Back-fill the value for every existing rider using AVG rating
	   from tabOrder Feedback joined on tabOrder.assigned_rider.
	"""
	try:
		# ── 1. Add column using INFORMATION_SCHEMA check (bypasses Frappe metadata cache) ──
		result = frappe.db.sql("""
			SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS
			WHERE TABLE_SCHEMA = DATABASE()
			AND TABLE_NAME   = 'tabRider'
			AND COLUMN_NAME  = 'overall_rating'
		""", as_dict=False)

		if result and len(result) > 0:
			frappe.logger().info("overall_rating column already exists in tabRider — skipping ALTER")
		else:
			frappe.db.sql_ddl("""
				ALTER TABLE `tabRider`
				ADD COLUMN `overall_rating` DECIMAL(5,2) NOT NULL DEFAULT 0
			""")
			frappe.db.commit()
			frappe.logger().info("✅ overall_rating column added to tabRider")

		# ── 2. Back-fill existing riders ──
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
		frappe.logger().info("✅ overall_rating back-filled for all riders")

	except Exception as e:
		frappe.logger().error(f"Error in add_overall_rating_to_rider patch: {str(e)}")
		raise
