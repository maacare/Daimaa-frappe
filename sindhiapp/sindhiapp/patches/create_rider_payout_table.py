"""
Patch: Create Rider Payout table and DocType registration

Run: bench --site <site> migrate
"""

import frappe


def execute():
    """Create Rider Payout table and register DocType"""
    
    print("\n=== Setting up Rider Payout ===\n")
    
    try:
        # Check if table exists
        tables = frappe.db.sql_list("SHOW TABLES LIKE 'tabRider Payout'")
        
        if not tables:
            print("Creating table 'tabRider Payout'...")
            
            frappe.db.sql("""
                CREATE TABLE IF NOT EXISTS `tabRider Payout` (
                    `name` VARCHAR(140) NOT NULL,
                    `creation` DATETIME(6) DEFAULT NULL,
                    `modified` DATETIME(6) DEFAULT NULL,
                    `modified_by` VARCHAR(140) DEFAULT NULL,
                    `owner` VARCHAR(140) DEFAULT NULL,
                    `docstatus` INT(1) NOT NULL DEFAULT 0,
                    `idx` INT(8) NOT NULL DEFAULT 0,
                    `rider_id` VARCHAR(140) DEFAULT NULL,
                    `rider_name` VARCHAR(140) DEFAULT NULL,
                    `city` VARCHAR(140) DEFAULT NULL,
                    `period` VARCHAR(140) DEFAULT NULL,
                    `week_start_date` DATE DEFAULT NULL,
                    `week_end_date` DATE DEFAULT NULL,
                    `base_pay` DECIMAL(21,9) DEFAULT 0.000000000,
                    `incentives` DECIMAL(21,9) DEFAULT 0.000000000,
                    `bonuses` DECIMAL(21,9) DEFAULT 0.000000000,
                    `deductions` DECIMAL(21,9) DEFAULT 0.000000000,
                    `store_manager_deduction` DECIMAL(21,9) DEFAULT 0.000000000,
                    `net_payout` DECIMAL(21,9) DEFAULT 0.000000000,
                    `total_orders` INT(11) DEFAULT 0,
                    `total_distance_km` DECIMAL(18,6) DEFAULT 0.000000,
                    `ontime_deliveries` INT(11) DEFAULT 0,
                    `average_rating` DECIMAL(18,6) DEFAULT 0.000000,
                    `status` VARCHAR(140) DEFAULT 'Pending',
                    `payment_method` VARCHAR(140) DEFAULT NULL,
                    `account_details` VARCHAR(140) DEFAULT NULL,
                    `scheduled_date` DATE DEFAULT NULL,
                    `processed_date` DATE DEFAULT NULL,
                    `remarks` TEXT DEFAULT NULL,
                    `_user_tags` TEXT DEFAULT NULL,
                    `_comments` TEXT DEFAULT NULL,
                    `_assign` TEXT DEFAULT NULL,
                    `_liked_by` TEXT DEFAULT NULL,
                    PRIMARY KEY (`name`),
                    KEY `rider_id` (`rider_id`),
                    KEY `status` (`status`),
                    KEY `city` (`city`),
                    KEY `period` (`period`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)
            
            frappe.db.commit()
            print("✅ Table created successfully")
        else:
            print("✓ Table already exists")
        
        # Reload DocType
        print("Reloading DocType...")
        frappe.reload_doc("sindhiapp", "doctype", "rider_payout", force=True)
        frappe.db.commit()
        
        # Clear cache
        frappe.clear_cache(doctype="Rider Payout")
        
        print("\n✅ Rider Payout setup completed!\n")
        
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        frappe.log_error(message=str(e), title="Rider Payout Setup Failed")
