"""
Patch: Add Rider Assignment fields to Order doctype
Adds order assignment and OTP fields required for rider-based order assignment flow
"""

import frappe


def execute():
    """Add new fields to Order doctype for rider assignment"""

    db = frappe.db

    # ✅ Check if order table exists
    if not db.table_exists("Order"):
        frappe.logger().warning("Order table does not exist. Skipping patch.")
        return

    # ✅ Field 1: assigned_rider
    if not db.has_column("Order", "assigned_rider"):
        db.sql("ALTER TABLE tabOrder ADD COLUMN assigned_rider VARCHAR(255) NULL DEFAULT NULL AFTER workflow_state")
        frappe.logger().info("✅ Added 'assigned_rider' column to Order")

    # ✅ Field 2: delivery_otp
    if not db.has_column("Order", "delivery_otp"):
        db.sql("ALTER TABLE tabOrder ADD COLUMN delivery_otp VARCHAR(10) NULL DEFAULT NULL AFTER assigned_rider")
        frappe.logger().info("✅ Added 'delivery_otp' column to Order")

    # ✅ Field 3: rider_accepted_at
    if not db.has_column("Order", "rider_accepted_at"):
        db.sql("ALTER TABLE tabOrder ADD COLUMN rider_accepted_at DATETIME NULL DEFAULT NULL AFTER delivery_otp")
        frappe.logger().info("✅ Added 'rider_accepted_at' column to Order")

    # ✅ Field 4: delivery_completed_at
    if not db.has_column("Order", "delivery_completed_at"):
        db.sql("ALTER TABLE tabOrder ADD COLUMN delivery_completed_at DATETIME NULL DEFAULT NULL AFTER rider_accepted_at")
        frappe.logger().info("✅ Added 'delivery_completed_at' column to Order")

    # ✅ Field 5: order_alert_sent_at
    if not db.has_column("Order", "order_alert_sent_at"):
        db.sql("ALTER TABLE tabOrder ADD COLUMN order_alert_sent_at DATETIME NULL DEFAULT NULL AFTER delivery_completed_at")
        frappe.logger().info("✅ Added 'order_alert_sent_at' column to Order")

    # ✅ Field 6: order_alert_sent_to_riders
    if not db.has_column("Order", "order_alert_sent_to_riders"):
        db.sql("ALTER TABLE tabOrder ADD COLUMN order_alert_sent_to_riders LONGTEXT NULL DEFAULT NULL AFTER order_alert_sent_at")
        frappe.logger().info("✅ Added 'order_alert_sent_to_riders' column to Order")

    # ✅ Create indexes for faster queries
    try:
        db.sql("CREATE INDEX idx_order_assigned_rider ON tabOrder (assigned_rider)")
        frappe.logger().info("✅ Created index on assigned_rider")
    except Exception as e:
        frappe.logger().warning(f"Index idx_order_assigned_rider might already exist: {str(e)}")

    try:
        db.sql("CREATE INDEX idx_order_workflow_state ON tabOrder (workflow_state)")
        frappe.logger().info("✅ Created index on workflow_state")
    except Exception as e:
        frappe.logger().warning(f"Index idx_order_workflow_state might already exist: {str(e)}")

    frappe.db.commit()
    frappe.logger().info("✅✅✅ Patch 'add_rider_assignment_to_order' executed successfully!")
