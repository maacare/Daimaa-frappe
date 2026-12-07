"""
Migration to create Rider Earnings DocType and Table
This creates a comprehensive earnings tracking system for riders.

Run: bench migrate
This will work on demo server and production
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields


def execute():
    """Create Rider Earnings doctype and initialize the table"""
    
    doctype_name = "Rider Earnings"
    
    # Check if DocType already exists
    if frappe.db.exists("DocType", doctype_name):
        frappe.logger().info(f"✓ DocType '{doctype_name}' already exists")
        
        # Ensure table exists
        try:
            frappe.db.sql(f"SELECT COUNT(*) FROM `tab{doctype_name}`")
            frappe.logger().info(f"✓ Table 'tab{doctype_name}' already exists")
        except Exception as e:
            frappe.logger().warning(f"Table check failed: {str(e)}")
            frappe.logger().info("Attempting to create table...")
            create_table_manually(doctype_name)
    else:
        frappe.logger().info(f"Creating DocType: {doctype_name}")
        
        # The doctype will be auto-created from the JSON file
        # Force reload doctypes
        try:
            frappe.reload_doctype(doctype_name, force=True)
            frappe.db.commit()
            frappe.logger().info(f"✓ DocType '{doctype_name}' created successfully")
        except Exception as e:
            frappe.logger().warning(f"Error creating doctype: {str(e)}")
            # Try manual table creation as fallback
            create_table_manually(doctype_name)
    
    # Create initial records for existing riders
    create_initial_earnings_records()
    
    frappe.db.commit()
    frappe.logger().info("✓ Rider Earnings migration completed successfully!")


def create_table_manually(doctype_name):
    """Manually create the Rider Earnings table if needed"""
    
    table_name = f"tab{doctype_name}"
    
    # Check if table already exists
    check_query = f"""
        SELECT COUNT(*) as count
        FROM INFORMATION_SCHEMA.TABLES 
        WHERE TABLE_SCHEMA = DATABASE()
        AND TABLE_NAME = '{table_name}'
    """
    
    result = frappe.db.sql(check_query, as_dict=True)
    
    if result and result[0].get('count', 0) > 0:
        frappe.logger().info(f"✓ Table '{table_name}' already exists")
        return
    
    # Create table with all necessary columns
    create_table_sql = f"""
    CREATE TABLE IF NOT EXISTS `{table_name}` (
        `name` VARCHAR(140) NOT NULL,
        `creation` DATETIME(6) NULL,
        `modified` DATETIME(6) NULL,
        `modified_by` VARCHAR(140) NULL,
        `owner` VARCHAR(140) NULL,
        `docstatus` INT(1) NOT NULL DEFAULT 0,
        `idx` INT(8) NOT NULL DEFAULT 0,
        
        -- Rider Information
        `rider_id` VARCHAR(140) NULL,
        `name_field` VARCHAR(140) NULL,
        `period_month` VARCHAR(50) NULL,
        `period_year` VARCHAR(50) NULL,
        `last_updated` DATETIME(6) NULL,
        
        -- Earnings
        `total_earnings` DECIMAL(18,2) NULL DEFAULT 0.00,
        `fixed_amount` DECIMAL(18,2) NULL DEFAULT 0.00,
        `incentives` DECIMAL(18,2) NULL DEFAULT 0.00,
        `distance_earnings` DECIMAL(18,2) NULL DEFAULT 0.00,
        
        -- Bonuses
        `ontime_bonus` DECIMAL(18,2) NULL DEFAULT 0.00,
        `shift_bonus` DECIMAL(18,2) NULL DEFAULT 0.00,
        `rating_bonus` DECIMAL(18,2) NULL DEFAULT 0.00,
        `refer_earn` DECIMAL(18,2) NULL DEFAULT 0.00,
        
        -- Deductions
        `deductions` DECIMAL(18,2) NULL DEFAULT 0.00,
        
        -- Deliveries
        `total_deliveries` INT(11) NULL DEFAULT 0,
        `today_deliveries` INT(11) NULL DEFAULT 0,
        `this_week_deliveries` INT(11) NULL DEFAULT 0,
        
        -- Payout
        `last_payout_date` DATE NULL,
        `last_payout_amount` DECIMAL(18,2) NULL DEFAULT 0.00,
        `net_payable` DECIMAL(18,2) NULL DEFAULT 0.00,
        
        -- Standard fields
        `_user_tags` TEXT NULL,
        `_comments` TEXT NULL,
        `_assign` TEXT NULL,
        `_liked_by` TEXT NULL,
        
        PRIMARY KEY (`name`),
        KEY `idx_rider_id` (`rider_id`),
        KEY `idx_modified` (`modified`)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
    """
    
    try:
        frappe.db.sql_ddl(create_table_sql)
        frappe.db.commit()
        frappe.logger().info(f"✓ Table '{table_name}' created successfully")
    except Exception as e:
        error_msg = str(e).lower()
        if "already exists" in error_msg:
            frappe.logger().info(f"✓ Table '{table_name}' already exists")
        else:
            frappe.logger().error(f"Error creating table: {str(e)}")
            raise


def create_initial_earnings_records():
    """Create initial earnings records for all active riders from tabRider table"""
    
    try:
        # Get all riders with status = 'Active' from tabRider table
        # Using SQL query to directly fetch from tabRider as shown in the reference image
        riders_query = """
            SELECT name, full_name, status, joining_date 
            FROM `tabRider` 
            WHERE status = 'Active'
            ORDER BY name
        """
        
        riders = frappe.db.sql(riders_query, as_dict=True)
        
        if not riders:
            frappe.logger().info("No active riders found in tabRider. Skipping initial records creation.")
            return
        
        frappe.logger().info(f"Found {len(riders)} active riders in tabRider table")
        
        created_count = 0
        skipped_count = 0
        
        for rider in riders:
            # Check if earnings record already exists for this rider
            existing_query = """
                SELECT name FROM `tabRider Earnings` 
                WHERE rider_id = %s
                LIMIT 1
            """
            existing = frappe.db.sql(existing_query, (rider.name,), as_dict=True)
            
            if existing:
                skipped_count += 1
                frappe.logger().info(f"Skipping {rider.name} - earnings record already exists")
                continue
            
            try:
                # Create new earnings record for active rider
                earnings_doc = frappe.get_doc({
                    "doctype": "Rider Earnings",
                    "rider_id": rider.name,
                    "name_field": rider.full_name,
                    "period_month": frappe.utils.nowdate(),
                    "period_year": frappe.utils.nowdate(),
                    "total_earnings": 0,
                    "fixed_amount": 0,
                    "incentives": 0,
                    "ontime_bonus": 0,
                    "shift_bonus": 0,
                    "rating_bonus": 0,
                    "refer_earn": 0,
                    "deductions": 0,
                    "total_deliveries": 0,
                    "today_deliveries": 0,
                    "this_week_deliveries": 0,
                    "net_payable": 0
                })
                
                earnings_doc.insert(ignore_permissions=True)
                created_count += 1
                frappe.logger().info(f"✓ Created earnings record for rider: {rider.name} ({rider.full_name})")
                
            except Exception as e:
                frappe.logger().warning(f"Could not create earnings for rider {rider.name}: {str(e)}")
        
        frappe.logger().info(f"✓ Migration summary: {created_count} records created, {skipped_count} skipped (already exist)")
        frappe.logger().info(f"✓ Total active riders in tabRider: {len(riders)}")
        
    except Exception as e:
        frappe.logger().warning(f"Error creating initial earnings records: {str(e)}")
        # Don't fail the migration if this step fails
        pass
