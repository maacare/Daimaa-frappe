"""
Migration to create Payout Schedule Settings DocType and Table
This creates a global payout schedule configuration system.

Run: bench migrate
"""

import frappe


def execute():
    """Create Payout Schedule Settings doctype and initialize the table"""
    
    doctype_name = "Payout Schedule Settings"
    
    try:
        # Force reload the doctype to create table
        frappe.reload_doc("sindhiapp", "doctype", "payout_schedule_settings", force=True)
        
        # Check if table exists
        frappe.db.sql(f"SELECT COUNT(*) FROM `tab{doctype_name}`")
        frappe.logger().info(f"✓ Table 'tab{doctype_name}' created successfully")
        
        # Create default settings if no records exist
        if not frappe.db.exists("Payout Schedule Settings"):
            doc = frappe.get_doc({
                "doctype": "Payout Schedule Settings",
                "week_start_day": "Monday",
                "week_end_day": "Sunday",
                "payout_start_time": "00:00:00",
                "payout_end_time": "23:59:59",
                "auto_process_enabled": 0
            })
            doc.insert(ignore_permissions=True)
            frappe.db.commit()
            frappe.logger().info(f"✓ Default Payout Schedule Settings created")
        else:
            frappe.logger().info(f"✓ Payout Schedule Settings already exists")
            
    except Exception as e:
        frappe.log_error(f"Error creating Payout Schedule Settings: {str(e)}", "Payout Schedule Migration Error")
        frappe.logger().error(f"✗ Error creating Payout Schedule Settings: {str(e)}")
        
        # Try manual table creation if reload fails
        try:
            create_table_manually()
        except Exception as manual_error:
            frappe.logger().error(f"✗ Manual table creation also failed: {str(manual_error)}")


def create_table_manually():
    """Manually create the Payout Schedule Settings table"""
    
    frappe.logger().info("Attempting manual table creation...")
    
    sql = """
    CREATE TABLE IF NOT EXISTS `tabPayout Schedule Settings` (
        `name` varchar(140) NOT NULL,
        `creation` datetime(6) DEFAULT NULL,
        `modified` datetime(6) DEFAULT NULL,
        `modified_by` varchar(140) DEFAULT NULL,
        `owner` varchar(140) DEFAULT NULL,
        `docstatus` int(1) NOT NULL DEFAULT 0,
        `idx` int(8) NOT NULL DEFAULT 0,
        `week_start_day` varchar(140) DEFAULT 'Monday',
        `week_end_day` varchar(140) DEFAULT 'Sunday',
        `payout_start_time` time DEFAULT '00:00:00',
        `payout_end_time` time DEFAULT '23:59:59',
        `processing_month` varchar(140) DEFAULT NULL,
        `auto_process_enabled` int(1) NOT NULL DEFAULT 0,
        `last_processed_date` datetime(6) DEFAULT NULL,
        `next_processing_date` datetime(6) DEFAULT NULL,
        `_user_tags` text,
        `_comments` text,
        `_assign` text,
        `_liked_by` text,
        PRIMARY KEY (`name`),
        KEY `modified` (`modified`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
    """
    
    frappe.db.sql(sql)
    frappe.db.commit()
    
    frappe.logger().info("✓ Manual table creation successful")
