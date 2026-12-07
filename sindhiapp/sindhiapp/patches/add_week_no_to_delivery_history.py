import frappe


def execute():
	"""
	Migration: Add week_no column to tabDelivery_History and backfill existing rows.

	Adds:
	  - week_no  INT NULL  — payout week number derived from the delivery's
	                         completed_at / created_at date using the active
	                         Payout Schedule Settings.

	Backfill: iterates every row that has no week_no yet and calls the payout
	          week calculator to assign the correct value.
	"""

	# ------------------------------------------------------------------
	# Step 1: Add the column if it does not already exist
	# ------------------------------------------------------------------
	col_exists = frappe.db.sql(
		"""
		SELECT COLUMN_NAME
		FROM INFORMATION_SCHEMA.COLUMNS
		WHERE TABLE_SCHEMA = DATABASE()
		  AND TABLE_NAME   = 'tabDelivery_History'
		  AND COLUMN_NAME  = 'week_no'
		"""
	)

	if col_exists:
		print("Column 'week_no' already exists in tabDelivery_History — skipping ALTER.")
	else:
		try:
			frappe.db.sql(
				"ALTER TABLE `tabDelivery_History` ADD COLUMN `week_no` INT NULL"
			)
			frappe.db.commit()
			print("Added column 'week_no' to tabDelivery_History.")
		except Exception as e:
			print(f"Could not add column 'week_no': {str(e)}")
			return

	# ------------------------------------------------------------------
	# Step 2: Backfill week_no for all existing rows that have a date
	# ------------------------------------------------------------------
	try:
		from sindhiapp.sindhiapp.utils.payout_week_calculator import (
			get_payout_week_for_datetime,
			_load_schedule_settings,
		)

		# Load schedule settings once — not per-row
		try:
			schedule_settings = _load_schedule_settings()
		except Exception as e:
			print(f"Payout Schedule Settings not configured — skipping backfill: {str(e)}")
			return

		rows = frappe.db.sql(
			"""
			SELECT name, COALESCE(completed_at, created_at) AS delivery_datetime
			FROM `tabDelivery_History`
			WHERE week_no IS NULL
			  AND COALESCE(completed_at, created_at) IS NOT NULL
			ORDER BY delivery_datetime ASC
			""",
			as_dict=True,
		)

		if not rows:
			print("No rows to backfill for week_no.")
			return

		print(f"Backfilling week_no for {len(rows)} delivery rows ...")

		updated = 0
		skipped = 0

		for row in rows:
			try:
				week_info = get_payout_week_for_datetime(
					row["delivery_datetime"],
					schedule_settings=schedule_settings,
				)
				frappe.db.sql(
					"UPDATE `tabDelivery_History` SET `week_no` = %s WHERE `name` = %s",
					(week_info["week_number"], row["name"]),
				)
				updated += 1
			except Exception as e:
				print(f"  Skipping {row['name']}: {str(e)}")
				skipped += 1

		frappe.db.commit()
		print(f"Backfill complete — updated: {updated}, skipped: {skipped}.")

	except Exception as e:
		print(f"Error during week_no backfill: {str(e)}")
		frappe.log_error(
			f"add_week_no_to_delivery_history patch error: {str(e)}",
			"Migration Patch",
		)
