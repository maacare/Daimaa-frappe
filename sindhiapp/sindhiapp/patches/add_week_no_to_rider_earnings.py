"""
Migration: Add week_no column to tabRider Earnings
Stores the ISO week number (from tabDelivery_History.week_no) so earnings are
queryable by week. Populated automatically in before_save via the most recent
delivery's week_no for that rider.
"""
import frappe


def execute():
    if not frappe.db.table_exists("tabRider Earnings"):
        frappe.logger().info("tabRider Earnings does not exist yet — skipping")
        return

    if not frappe.db.has_column("tabRider Earnings", "week_no"):
        frappe.db.sql("""
            ALTER TABLE `tabRider Earnings`
            ADD COLUMN `week_no` INT DEFAULT NULL
        """)
        frappe.logger().info("✓ Added week_no column to tabRider Earnings")
    else:
        frappe.logger().info("week_no column already exists in tabRider Earnings")

    # Back-fill week_no for existing records from tabDelivery_History
    # Use the most recent delivery's week_no for each rider
    frappe.db.sql("""
        UPDATE `tabRider Earnings` re
        JOIN (
            SELECT rider_id, week_no
            FROM `tabDelivery_History`
            WHERE status = 'Delivered'
              AND week_no IS NOT NULL
              AND week_no > 0
            ORDER BY COALESCE(completed_at, created_at) DESC
        ) dh ON dh.rider_id = re.rider_id
        SET re.week_no = dh.week_no
        WHERE re.week_no IS NULL
    """)
    frappe.db.commit()
    frappe.logger().info("✓ Back-filled week_no in tabRider Earnings from tabDelivery_History")
