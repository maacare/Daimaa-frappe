"""
Patch: add_week_no_to_rider_cash_wallet
Adds week_no INT column to tabRider Cash Wallet and back-fills it from each
record's creation date using the Payout Schedule Settings.
"""

import frappe


def execute():
	# Add column if it doesn't exist
	if not frappe.db.has_column("Rider Cash Wallet", "week_no"):
		frappe.db.sql(
			"ALTER TABLE `tabRider Cash Wallet` ADD COLUMN `week_no` INT NOT NULL DEFAULT 0"
		)
		frappe.db.commit()

	# Back-fill week_no from creation date
	try:
		from sindhiapp.sindhiapp.utils.payout_week_calculator import (
			get_payout_week_for_datetime,
			_load_schedule_settings,
		)

		try:
			schedule_settings = _load_schedule_settings()
		except Exception:
			schedule_settings = None

		wallets = frappe.db.sql(
			"SELECT name, creation FROM `tabRider Cash Wallet` WHERE week_no = 0 OR week_no IS NULL",
			as_dict=True,
		)

		for w in wallets:
			try:
				winfo = get_payout_week_for_datetime(w.creation, schedule_settings)
				frappe.db.sql(
					"UPDATE `tabRider Cash Wallet` SET week_no = %s WHERE name = %s",
					(winfo["week_number"], w.name),
				)
			except Exception:
				pass

		frappe.db.commit()

	except Exception as e:
		frappe.log_error(str(e), "add_week_no_to_rider_cash_wallet backfill")
