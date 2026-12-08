"""
Patch to create Rider Pay Settings and Rider Weekly Milestone doctypes
These are required for the rider incentive system.

Run: bench migrate
"""

import frappe
import os


def execute():
    """Create Rider Pay Settings and Rider Weekly Milestone doctypes if they don't exist"""
    
    print("\n=== Setting up Rider Incentive DocTypes ===\n")
    
    try:
        # 1. Sync Rider Pay Settings DocType from JSON
        sync_rider_pay_settings()
        
        # 2. Sync Rider Weekly Milestone DocType from JSON
        sync_rider_weekly_milestone()
        
        frappe.db.commit()
        print("\n✅ Rider Incentive DocTypes setup completed!\n")
        
    except Exception as e:
        print(f"\n⚠️ Error during setup: {str(e)}")
        print("Continuing with migration...\n")


def sync_rider_pay_settings():
    """Sync Rider Pay Settings doctype"""
    
    doctype_name = "Rider Pay Settings"
    
    try:
        # Try to reload/sync the doctype from JSON
        frappe.reload_doc("sindhiapp", "doctype", "rider_pay_settings", force=True)
        print(f"✅ DocType '{doctype_name}' synced from JSON")
        
        # Initialize default values if not set
        if frappe.db.exists("DocType", doctype_name):
            # For single doctypes, check if values exist in Singles
            existing = frappe.db.sql("""
                SELECT field FROM `tabSingles` 
                WHERE doctype = %s
            """, (doctype_name,), as_list=True)
            
            existing_fields = [r[0] for r in existing] if existing else []
            
            defaults = {
                'fixed_weekly_pay': '2250',
                'base_pay_per_km': '4',
                'distance_source': 'Google Maps API'
            }
            
            for field, value in defaults.items():
                if field not in existing_fields:
                    frappe.db.sql("""
                        INSERT INTO `tabSingles` (doctype, field, value)
                        VALUES (%s, %s, %s)
                    """, (doctype_name, field, value))
            
            frappe.db.commit()
            print(f"  ✅ Default settings initialized for {doctype_name}")
            
    except Exception as e:
        print(f"⚠️ Could not sync {doctype_name}: {str(e)}")
        # Fallback: create table manually if sync fails
        create_pay_settings_manually()


def sync_rider_weekly_milestone():
    """Sync Rider Weekly Milestone doctype"""
    
    doctype_name = "Rider Weekly Milestone"
    
    try:
        # Try to reload/sync the doctype from JSON
        frappe.reload_doc("sindhiapp", "doctype", "rider_weekly_milestone", force=True)
        print(f"✅ DocType '{doctype_name}' synced from JSON")
        
        # Check if table exists and has data
        table_exists = frappe.db.sql("SHOW TABLES LIKE 'tabRider Weekly Milestone'", as_list=True)
        
        if table_exists:
            # Check if default milestones exist
            count = frappe.db.sql("SELECT COUNT(*) FROM `tabRider Weekly Milestone`")[0][0]
            
            if count == 0:
                insert_default_milestones()
                print(f"  ✅ Default milestones inserted")
            else:
                print(f"  ✓ {count} milestones already exist")
                
    except Exception as e:
        print(f"⚠️ Could not sync {doctype_name}: {str(e)}")
        # Fallback: create table manually
        create_milestone_table_manually()


def create_pay_settings_manually():
    """Fallback: Create Rider Pay Settings manually"""
    
    print("  Attempting manual creation of Rider Pay Settings...")
    
    try:
        # Check if doctype exists
        if not frappe.db.exists("DocType", "Rider Pay Settings"):
            # Insert minimal doctype record
            frappe.db.sql("""
                INSERT IGNORE INTO `tabDocType` (
                    name, module, issingle, custom, track_changes,
                    creation, modified, modified_by, owner
                ) VALUES (
                    'Rider Pay Settings', 'Sindhiapp', 1, 0, 1,
                    NOW(), NOW(), 'Administrator', 'Administrator'
                )
            """)
        
        # Insert default values in Singles
        defaults = [
            ('Rider Pay Settings', 'fixed_weekly_pay', '2250'),
            ('Rider Pay Settings', 'base_pay_per_km', '4'),
            ('Rider Pay Settings', 'distance_source', 'Google Maps API')
        ]
        
        for doctype, field, value in defaults:
            frappe.db.sql("""
                INSERT IGNORE INTO `tabSingles` (doctype, field, value)
                VALUES (%s, %s, %s)
            """, (doctype, field, value))
        
        frappe.db.commit()
        print("  ✅ Manual creation completed")
        
    except Exception as e:
        print(f"  ⚠️ Manual creation failed: {str(e)}")


def create_milestone_table_manually():
    """Fallback: Create Rider Weekly Milestone table manually"""
    
    print("  Attempting manual creation of Rider Weekly Milestone table...")
    
    try:
        # Create table if not exists
        frappe.db.sql("""
            CREATE TABLE IF NOT EXISTS `tabRider Weekly Milestone` (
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
        
        # Register doctype if not exists
        if not frappe.db.exists("DocType", "Rider Weekly Milestone"):
            frappe.db.sql("""
                INSERT IGNORE INTO `tabDocType` (
                    name, module, issingle, custom, track_changes,
                    autoname, naming_rule,
                    creation, modified, modified_by, owner
                ) VALUES (
                    'Rider Weekly Milestone', 'Sindhiapp', 0, 0, 1,
                    'MILESTONE-.####', 'Expression (old style)',
                    NOW(), NOW(), 'Administrator', 'Administrator'
                )
            """)
        
        # Insert default milestones
        insert_default_milestones()
        
        frappe.db.commit()
        print("  ✅ Manual creation completed")
        
    except Exception as e:
        print(f"  ⚠️ Manual creation failed: {str(e)}")


def insert_default_milestones():
    """Insert default weekly delivery milestones"""
    
    default_milestones = [
        (50, 250),
        (60, 330),
        (70, 420),
        (80, 520),
        (90, 720),
        (100, 1000),
    ]
    
    for delivery_count, incentive_amount in default_milestones:
        milestone_name = f"MILESTONE-{delivery_count:04d}"
        try:
            frappe.db.sql("""
                INSERT IGNORE INTO `tabRider Weekly Milestone` 
                (name, creation, modified, modified_by, owner, docstatus, idx, delivery_count, incentive_amount)
                VALUES (%s, NOW(), NOW(), 'Administrator', 'Administrator', 0, 0, %s, %s)
            """, (milestone_name, delivery_count, incentive_amount))
        except:
            pass
