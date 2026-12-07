"""
Patch: Fix Rider Weekly Milestone - Set istable=0 and recreate table without parent columns
This fixes the "Unknown column 'parent'" error

Run: bench --site <site> migrate
"""

import frappe


def execute():
    """Fix Rider Weekly Milestone DocType - remove child table properties"""
    
    print("\n=== Fixing Rider Weekly Milestone (istable fix) ===\n")
    
    try:
        # Step 1: Update tabDocType to set istable=0
        print("Setting istable=0 in tabDocType...")
        frappe.db.sql("""
            UPDATE `tabDocType` 
            SET istable = 0, 
                editable_grid = 0,
                modified = NOW()
            WHERE name = 'Rider Weekly Milestone'
        """)
        frappe.db.commit()
        print("✅ Updated istable=0")
        
        # Step 2: Check if table has parent/parentfield/parenttype columns
        print("Checking table structure...")
        columns = frappe.db.sql("SHOW COLUMNS FROM `tabRider Weekly Milestone`", as_dict=True)
        column_names = [c['Field'] for c in columns]
        
        has_parent_columns = any(col in column_names for col in ['parent', 'parentfield', 'parenttype'])
        
        if has_parent_columns:
            print("Table has parent columns - recreating table...")
            
            # Backup existing data
            existing_data = frappe.db.sql("""
                SELECT name, delivery_count, incentive_amount, creation, modified, owner, modified_by
                FROM `tabRider Weekly Milestone`
            """, as_dict=True)
            
            # Drop old table
            frappe.db.sql("DROP TABLE IF EXISTS `tabRider Weekly Milestone`")
            
            # Create new table without parent columns
            frappe.db.sql("""
                CREATE TABLE `tabRider Weekly Milestone` (
                    `name` VARCHAR(140) NOT NULL,
                    `creation` DATETIME(6) DEFAULT NULL,
                    `modified` DATETIME(6) DEFAULT NULL,
                    `modified_by` VARCHAR(140) DEFAULT NULL,
                    `owner` VARCHAR(140) DEFAULT NULL,
                    `docstatus` INT(1) NOT NULL DEFAULT 0,
                    `idx` INT(8) NOT NULL DEFAULT 0,
                    `delivery_count` INT(11) NOT NULL,
                    `incentive_amount` DECIMAL(21,9) NOT NULL DEFAULT 0.000000000,
                    `_user_tags` TEXT,
                    `_comments` TEXT,
                    `_assign` TEXT,
                    `_liked_by` TEXT,
                    PRIMARY KEY (`name`),
                    UNIQUE KEY `delivery_count_unique` (`delivery_count`)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            """)
            
            # Restore data if any
            for row in existing_data:
                frappe.db.sql("""
                    INSERT INTO `tabRider Weekly Milestone` 
                    (name, delivery_count, incentive_amount, creation, modified, owner, modified_by, docstatus, idx)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, 0, 0)
                """, (row.name, row.delivery_count, row.incentive_amount, 
                      row.creation, row.modified, row.owner, row.modified_by))
            
            frappe.db.commit()
            print(f"✅ Table recreated. Restored {len(existing_data)} records.")
        else:
            print("✓ Table structure is correct (no parent columns)")
        
        # Step 3: Clear all caches
        print("Clearing caches...")
        frappe.clear_cache(doctype="Rider Weekly Milestone")
        
        # Also clear from Singles table if any stale data
        frappe.db.sql("""
            DELETE FROM `tabSingles` 
            WHERE doctype = 'Rider Weekly Milestone'
        """)
        frappe.db.commit()
        
        print("\n✅ Rider Weekly Milestone fix completed!\n")
        print("Please run: bench restart")
        
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        frappe.db.rollback()
        frappe.log_error(message=str(e), title="Rider Weekly Milestone Fix Failed")
        raise
