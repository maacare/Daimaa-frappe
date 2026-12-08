"""
Migration: Add week_number, year, week_start_date columns to all rate card / incentive
settings tables so that each record can be tagged to a specific payout-week.

Tables touched:
  tabRider Pay Settings
  tabRider Weekly Milestone
  tabRider Ontime Bonus Settings
  tabRider Rating Bonus Settings
  tabRider Shift Bonus
  tabRider Referral Bonus Settings
  tabRider Festival Bonus Settings
  tabRider Deduction Rule
  tabRider Deduction Settings

After adding columns, existing records (week_number = 0) are back-filled with the
current payout-week so they are usable immediately as the "current" week.
"""

import frappe


TABLES = [
    "tabRider Pay Settings",
    "tabRider Weekly Milestone",
    "tabRider Ontime Bonus Settings",
    "tabRider Rating Bonus Settings",
    "tabRider Shift Bonus",
    "tabRider Referral Bonus Settings",
    "tabRider Festival Bonus Settings",
    "tabRider Deduction Rule",
    "tabRider Deduction Settings",
]


def _column_exists(table, column):
    result = frappe.db.sql(
        "SELECT COUNT(*) FROM INFORMATION_SCHEMA.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() "
        "AND TABLE_NAME = %s AND COLUMN_NAME = %s",
        (table, column)
    )
    return result[0][0] > 0


def execute():
    for table in TABLES:
        # week_number
        if not _column_exists(table, "week_number"):
            frappe.db.sql(f"ALTER TABLE `{table}` ADD COLUMN `week_number` INT NOT NULL DEFAULT 0")

        # year
        if not _column_exists(table, "year"):
            frappe.db.sql(f"ALTER TABLE `{table}` ADD COLUMN `year` INT NOT NULL DEFAULT 0")

        # week_start_date
        if not _column_exists(table, "week_start_date"):
            frappe.db.sql(f"ALTER TABLE `{table}` ADD COLUMN `week_start_date` DATE DEFAULT NULL")

    frappe.db.commit()

    # Back-fill existing records with current payout week info
    try:
        from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week
        week_info = get_current_payout_week()
        week_number = week_info.get("week_number", 0)
        year = week_info.get("year", 0)
        week_start_date = week_info.get("week_start_date")

        for table in TABLES:
            frappe.db.sql(
                f"UPDATE `{table}` SET week_number = %s, year = %s, week_start_date = %s "
                f"WHERE week_number = 0",
                (week_number, year, str(week_start_date) if week_start_date else None)
            )

        frappe.db.commit()
    except Exception as e:
        # Back-fill is best-effort; do not fail the migration
        frappe.log_error(message=str(e), title="Week Fields Backfill Warning")
