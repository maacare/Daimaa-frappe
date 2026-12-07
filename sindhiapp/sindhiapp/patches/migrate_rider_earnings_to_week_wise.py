"""
Migration patch: Convert Rider Earnings from monthly to week-wise records.

Old format: RDR-{rider_id}-{YYYY}-{MM}        (one per rider per month)
New format: RDR-{rider_id}-{YYYY}-{MM}-W{N}   (one per rider per week)

This patch:
1. Reads all existing monthly records (names not matching the new -WN suffix pattern)
2. For each, finds distinct week_no values from tabDelivery_History for that rider+month
3. Creates new week-wise records (or updates if already exist)
4. Does NOT delete old records — they remain untouched for safety
"""

import frappe
import re
from datetime import datetime


def execute():
	# Find old monthly records (pattern: RDR-xxx-YYYY-MM, no -W suffix)
	old_records = frappe.db.sql("""
		SELECT name, rider_id, period_month, period_year
		FROM `tabRider Earnings`
		WHERE name REGEXP '^RDR-.+-[0-9]{4}-[0-9]{2}$'
	""", as_dict=True)

	if not old_records:
		frappe.logger().info("migrate_rider_earnings_to_week_wise: No old monthly records found.")
		return

	created = 0
	skipped = 0

	for rec in old_records:
		rider_id = rec.rider_id
		if not rider_id:
			continue

		# Parse YYYY and MM from name e.g. RDR-RIDER001-2026-05
		name_parts = rec.name.split("-")
		# Last two parts are MM and YYYY
		try:
			rec_mm = name_parts[-1]   # e.g. "05"
			rec_yyyy = name_parts[-2]  # e.g. "2026"
		except IndexError:
			continue

		# Find distinct week_no values for this rider in this month
		week_rows = frappe.db.sql("""
			SELECT DISTINCT week_no
			FROM `tabDelivery_History`
			WHERE rider_id = %s
			  AND status = 'Delivered'
			  AND week_no IS NOT NULL
			  AND week_no > 0
			  AND YEAR(COALESCE(completed_at, created_at)) = %s
			  AND MONTH(COALESCE(completed_at, created_at)) = %s
			ORDER BY week_no
		""", (rider_id, rec_yyyy, int(rec_mm)), as_dict=True)

		if not week_rows:
			skipped += 1
			continue

		rider_full_name = frappe.db.get_value("Rider", rider_id, "full_name") or ""

		for wrow in week_rows:
			wno = wrow.week_no
			new_name = f"RDR-{rider_id}-{rec_yyyy}-{rec_mm}-W{wno}"

			if frappe.db.exists("Rider Earnings", new_name):
				# Already exists — just re-save to recalculate
				try:
					doc = frappe.get_doc("Rider Earnings", new_name)
					doc.save(ignore_permissions=True)
					skipped += 1
				except Exception as e:
					frappe.log_error(str(e), f"migrate_rider_earnings: re-save {new_name}")
				continue

			try:
				doc = frappe.get_doc({
					"doctype": "Rider Earnings",
					"rider_id": rider_id,
					"name_field": rider_full_name,
					"week_no": wno,
				})
				doc.insert(ignore_permissions=True)
				created += 1
			except Exception as e:
				frappe.log_error(str(e), f"migrate_rider_earnings: create {new_name}")

	frappe.db.commit()
	frappe.logger().info(
		f"migrate_rider_earnings_to_week_wise: created={created}, skipped/updated={skipped}"
	)
