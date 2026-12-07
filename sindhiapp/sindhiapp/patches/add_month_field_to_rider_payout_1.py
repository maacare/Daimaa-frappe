import frappe

def execute():
    """
    Add 'month' field to Rider Payout DocType
    This field stores month and year (e.g., 'Apr 2026') for easier filtering
    """
    frappe.logger().info("Adding month field to tabRider Payout...")
    
    try:
        # Check if column exists
        existing_columns = frappe.db.sql("""
            SELECT COLUMN_NAME 
            FROM INFORMATION_SCHEMA.COLUMNS 
            WHERE TABLE_SCHEMA = %s 
            AND TABLE_NAME = 'tabRider Payout' 
            AND COLUMN_NAME = 'month'
        """, (frappe.conf.db_name,), as_dict=True)
        
        if existing_columns:
            frappe.logger().info("Column 'month' already exists in tabRider Payout")
            return
        
        # Add the month column
        frappe.db.sql("""
            ALTER TABLE `tabRider Payout`
            ADD COLUMN `month` VARCHAR(20) DEFAULT NULL
            AFTER `period`
        """)
        
        frappe.logger().info("Successfully added 'month' field to tabRider Payout")
        
        # Auto-populate month field from week_start_date for existing records
        frappe.db.sql("""
            UPDATE `tabRider Payout`
            SET `month` = CONCAT(
                DATE_FORMAT(week_start_date, '%b'),
                ' ',
                YEAR(week_start_date)
            )
            WHERE week_start_date IS NOT NULL 
            AND (month IS NULL OR month = '')
        """)
        
        frappe.logger().info("Auto-populated month field for existing records")
        frappe.db.commit()
        
    except Exception as e:
        frappe.logger().error(f"Error adding month field to Rider Payout: {str(e)}")
        frappe.db.rollback()
        raise
