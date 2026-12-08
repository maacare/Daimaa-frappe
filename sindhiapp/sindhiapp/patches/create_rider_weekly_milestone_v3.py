"""
Patch v3: Create Rider Weekly Milestone table directly with SQL
This creates the table and registers the DocType properly

Run: bench --site <site> migrate
"""

import frappe


def execute():
    """Create Rider Weekly Milestone table using raw SQL"""
    
    print("\n=== Creating Rider Weekly Milestone Table (v3) ===\n")
    
    try:
        # Step 1: Check if table already exists
        tables = frappe.db.sql_list("SHOW TABLES LIKE 'tabRider Weekly Milestone'")
        
        if tables:
            print("✓ Table 'tabRider Weekly Milestone' already exists")
        else:
            # Create table with raw SQL
            print("Creating table 'tabRider Weekly Milestone'...")
            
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
            
            frappe.db.commit()
            print("✅ Table 'tabRider Weekly Milestone' created successfully")
        
        # Step 2: Register DocType if not exists
        if not frappe.db.exists("DocType", "Rider Weekly Milestone"):
            print("Registering DocType 'Rider Weekly Milestone'...")
            
            # Insert into tabDocType
            frappe.db.sql("""
                INSERT INTO `tabDocType` (
                    name, module, document_type, issingle, custom,
                    autoname, naming_rule, track_changes, engine,
                    creation, modified, modified_by, owner
                ) VALUES (
                    'Rider Weekly Milestone', 'Sindhiapp', '', 0, 0,
                    'MILESTONE-.####', 'Expression (old style)', 1, 'InnoDB',
                    NOW(), NOW(), 'Administrator', 'Administrator'
                )
            """)
            
            # Insert DocType fields
            fields = [
                ('delivery_count', 'Int', 'Delivery Count', 1, 1),
                ('incentive_amount', 'Currency', 'Incentive Amount', 1, 2)
            ]
            
            for fieldname, fieldtype, label, reqd, idx in fields:
                frappe.db.sql("""
                    INSERT INTO `tabDocField` (
                        name, parent, parenttype, parentfield,
                        fieldname, fieldtype, label, reqd, idx,
                        creation, modified, modified_by, owner
                    ) VALUES (
                        %s, 'Rider Weekly Milestone', 'DocType', 'fields',
                        %s, %s, %s, %s, %s,
                        NOW(), NOW(), 'Administrator', 'Administrator'
                    )
                """, (f"Rider Weekly Milestone-{fieldname}", fieldname, fieldtype, label, reqd, idx))
            
            frappe.db.commit()
            print("✅ DocType 'Rider Weekly Milestone' registered")
        else:
            print("✓ DocType 'Rider Weekly Milestone' already registered")
        
        # Step 3: Insert default milestones if table is empty
        count = frappe.db.sql("SELECT COUNT(*) FROM `tabRider Weekly Milestone`")[0][0]
        
        if count == 0:
            print("Inserting default milestones...")
            
            milestones = [
                (50, 250),
                (60, 330),
                (70, 420),
                (80, 520),
                (90, 720),
                (100, 1000),
            ]
            
            for delivery_count, incentive_amount in milestones:
                name = f"MILESTONE-{delivery_count:04d}"
                frappe.db.sql("""
                    INSERT INTO `tabRider Weekly Milestone` 
                    (name, creation, modified, modified_by, owner, docstatus, idx, delivery_count, incentive_amount)
                    VALUES (%s, NOW(), NOW(), 'Administrator', 'Administrator', 0, 0, %s, %s)
                """, (name, delivery_count, incentive_amount))
            
            frappe.db.commit()
            print(f"✅ Inserted {len(milestones)} default milestones")
        else:
            print(f"✓ {count} milestones already exist")
        
        print("\n✅ Rider Weekly Milestone setup completed!\n")
        
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        frappe.db.rollback()
        # Don't raise - let migration continue
        frappe.log_error(message=str(e), title="Rider Weekly Milestone Patch Failed")
