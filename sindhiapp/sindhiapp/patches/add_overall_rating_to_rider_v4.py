"""
Migration patch to add overall_rating column to tabRider.
v4: uses "Rider" (DocType name) — NOT "tabRider" (table name).

frappe.db.get_table_columns("Rider") → DESC `tabRider`   ✅
frappe.db.get_table_columns("tabRider") → DESC `tabtabRider` ❌ (silently returns [])

v1–v3 all used "tabRider" → add_column saw empty column list → returned
without adding anything → patch still recorded in PatchLog as "done".

Run: bench migrate
"""

import frappe


def execute():
	"""Add overall_rating column to tabRider using correct DocType name."""

	# ── 1. Check and add column ──────────────────────────────────────────────
	# "Rider" = DocType name → Frappe internally does DESC `tabRider` ✅
	existing_columns = frappe.db.get_table_columns("Rider")

	if "overall_rating" not in existing_columns:
		frappe.db.add_column("Rider", "overall_rating", "Float", default=0)
		frappe.db.commit()
		print("✅ Added overall_rating to tabRider")
	else:
		print("⏭️  overall_rating already exists in tabRider")

	# ── 2. Back-fill existing riders (non-critical) ──────────────────────────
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
