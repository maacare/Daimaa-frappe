# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe
from frappe import _

@frappe.whitelist()
def get_rider_toggle_history(rider_id=None, limit=20, offset=0):
	"""
	Custom API to fetch Rider Toggle History from the correct table.
	Uses tabrider_toggle_history (lowercase) where data is actually stored.
	"""

	# Check permissions
	frappe.has_permission('Rider Toggle History', 'read', throw=True)

	filters = []
	if rider_id:
		filters.append(f"rider_id = '{frappe.db.escape(rider_id)}'")

	where_clause = " WHERE " + " AND ".join(filters) if filters else ""

	# Query from the correct table
	query = f"""
		SELECT
			name,
			rider_id,
			toggle_date,
			toggle_state,
			toggled_at,
			is_on,
			is_off,
			creation,
			modified,
			docstatus
		FROM `tabrider_toggle_history`
		{where_clause}
		ORDER BY toggled_at DESC
		LIMIT {frappe.db.escape(offset)}, {frappe.db.escape(limit)}
	"""

	records = frappe.db.sql(query, as_dict=True)

	return {
		'message': records,
		'total': frappe.db.sql(
			f"SELECT COUNT(*) as cnt FROM `tabrider_toggle_history` {where_clause}",
			as_dict=True
		)[0]['cnt']
	}
