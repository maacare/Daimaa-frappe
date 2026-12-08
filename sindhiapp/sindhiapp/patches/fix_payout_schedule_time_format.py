import frappe

def execute():
    """
    Fix time format in Payout Schedule Settings table
    Some records have invalid format like "9:00:" or "23:59:59:00"
    Should be "HH:MM:SS" format
    """
    frappe.logger().info("Fixing time format in tabPayout Schedule Settings...")
    
    try:
        # Fix payout_start_time
        frappe.db.sql("""
            UPDATE `tabPayout Schedule Settings`
            SET payout_start_time = 
                CASE 
                    WHEN payout_start_time LIKE '%::%' OR LENGTH(payout_start_time) > 8 
                    THEN SUBSTRING(payout_start_time, 1, 8)
                    WHEN payout_start_time LIKE '%:%:' 
                    THEN CONCAT(SUBSTRING(payout_start_time, 1, LENGTH(payout_start_time)-1))
                    WHEN payout_start_time LIKE '%:%' AND LENGTH(payout_start_time) = 5
                    THEN CONCAT(payout_start_time, ':00')
                    ELSE payout_start_time
                END
            WHERE payout_start_time IS NOT NULL
        """)
        
        # Fix payout_end_time
        frappe.db.sql("""
            UPDATE `tabPayout Schedule Settings`
            SET payout_end_time = 
                CASE 
                    WHEN payout_end_time LIKE '%::%' OR LENGTH(payout_end_time) > 8 
                    THEN SUBSTRING(payout_end_time, 1, 8)
                    WHEN payout_end_time LIKE '%:%:' 
                    THEN CONCAT(SUBSTRING(payout_end_time, 1, LENGTH(payout_end_time)-1))
                    WHEN payout_end_time LIKE '%:%' AND LENGTH(payout_end_time) = 5
                    THEN CONCAT(payout_end_time, ':00')
                    ELSE payout_end_time
                END
            WHERE payout_end_time IS NOT NULL
        """)
        
        frappe.db.commit()
        frappe.logger().info("Successfully fixed time formats in Payout Schedule Settings")
        
    except Exception as e:
        frappe.logger().error(f"Error fixing time formats: {str(e)}")
        frappe.db.rollback()
        raise
