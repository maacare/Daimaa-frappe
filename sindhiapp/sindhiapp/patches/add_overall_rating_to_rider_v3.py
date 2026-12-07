"""
Migration patch to add overall_rating column to tabRider.
v3: uses frappe.db.get_table_columns + frappe.db.add_column
    (same method as add_existing_field_to_rider and add_rider_location_fields
     which successfully added 'existing', 'last_lat', 'last_lng' to tabRider).
Run: bench migrate
"""

import frappe


def execute():
	"""Add overall_rating column to tabRider and back-fill from Order Feedback"""

	# ── 1. Check and add column (same pattern as add_existing_field_to_rider.py) ──
	existing_columns = frappe.db.get_table_columns('tabRider')

	if 'overall_rating' not in existing_columns:
		frappe.db.add_column('tabRider', 'overall_rating', 'Float', default=0)
		frappe.db.commit()
		print("✅ Added 'overall_rating' column to tabRider")
	else:
		print("⏭️  'overall_rating' column already exists in tabRider")

	# ── 2. Back-fill existing riders (non-critical) ──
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
