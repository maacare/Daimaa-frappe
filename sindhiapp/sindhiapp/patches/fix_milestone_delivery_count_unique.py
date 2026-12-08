"""
Patch: Fix Rider Weekly Milestone delivery_count unique constraint.

Changes from a global unique on (delivery_count) alone to a composite
unique on (delivery_count, week_number, year) so that milestones for
different weeks can share the same delivery_count value.
"""
import frappe


def execute():
    # Drop the old global unique key if it exists
    try:
        frappe.db.sql(
            "ALTER TABLE `tabRider Weekly Milestone` DROP INDEX `delivery_count_unique`"
        )
        frappe.db.commit()
    except Exception as e:
        if "check that column/key exists" not in str(e).lower():
            raise

    # Add composite unique key (delivery_count, week_number, year)
    try:
        frappe.db.sql("""
            ALTER TABLE `tabRider Weekly Milestone`
            ADD UNIQUE KEY `milestone_week_unique`
                (`delivery_count`, `week_number`, `year`)
        """)
        frappe.db.commit()
    except Exception as e:
        if "duplicate key name" not in str(e).lower():
            raise
