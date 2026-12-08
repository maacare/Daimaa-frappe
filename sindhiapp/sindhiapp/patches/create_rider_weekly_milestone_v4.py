"""
Patch v4: Create Rider Weekly Milestone table and register DocType
Fixed for older Frappe versions (without naming_rule column)

Run: bench --site <site> migrate
"""

import frappe


def execute():
    """Create Rider Weekly Milestone table and register DocType"""
    
    print("\n=== Creating Rider Weekly Milestone (v4) ===\n")
    
    try:
        # Step 1: Create table if not exists
        tables = frappe.db.sql_list("SHOW TABLES LIKE 'tabRider Weekly Milestone'")
        
        if tables:
            print("✓ Table 'tabRider Weekly Milestone' already exists")
        else:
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
            print("✅ Table created successfully")
        
        # Step 2: Register DocType if not exists
        if not frappe.db.exists("DocType", "Rider Weekly Milestone"):
            print("Registering DocType 'Rider Weekly Milestone'...")
            
            # Insert into tabDocType (without naming_rule for older Frappe)
            frappe.db.sql("""
                INSERT INTO `tabDocType` (
                    name, module, document_type, issingle, custom,
                    autoname, track_changes, engine,
                    creation, modified, modified_by, owner
                ) VALUES (
                    'Rider Weekly Milestone', 'Sindhiapp', '', 0, 0,
                    'MILESTONE-.####', 1, 'InnoDB',
                    NOW(), NOW(), 'Administrator', 'Administrator'
                )
            """)
            
            frappe.db.commit()
            print("✅ DocType registered")
        else:
            print("✓ DocType already registered")
        
        # Step 3: Register DocFields if not exists
        fields_to_add = [
            ('delivery_count', 'Int', 'Delivery Count', 1, 1, 1),
            ('incentive_amount', 'Currency', 'Incentive Amount', 1, 2, 1)
        ]
        
        for fieldname, fieldtype, label, reqd, idx, in_list_view in fields_to_add:
            field_name = f"Rider Weekly Milestone-{fieldname}"
            if not frappe.db.exists("DocField", field_name):
                frappe.db.sql("""
                    INSERT INTO `tabDocField` (
                        name, parent, parenttype, parentfield,
                        fieldname, fieldtype, label, reqd, idx, in_list_view,
                        creation, modified, modified_by, owner
                    ) VALUES (
                        %s, 'Rider Weekly Milestone', 'DocType', 'fields',
                        %s, %s, %s, %s, %s, %s,
                        NOW(), NOW(), 'Administrator', 'Administrator'
                    )
                """, (field_name, fieldname, fieldtype, label, reqd, idx, in_list_view))
                print(f"  Added field: {fieldname}")
        
        frappe.db.commit()
        
        # Step 4: Insert default milestones if table is empty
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
                try:
                    frappe.db.sql("""
                        INSERT INTO `tabRider Weekly Milestone` 
                        (name, creation, modified, modified_by, owner, docstatus, idx, delivery_count, incentive_amount)
                        VALUES (%s, NOW(), NOW(), 'Administrator', 'Administrator', 0, 0, %s, %s)
                    """, (name, delivery_count, incentive_amount))
                except:
                    pass
            
            frappe.db.commit()
            print(f"✅ Inserted {len(milestones)} default milestones")
        else:
            print(f"✓ {count} milestones already exist")
        
        # Step 5: Register the Page
        if not frappe.db.exists("Page", "incentive-management"):
            print("Registering Page 'incentive-management'...")
            frappe.db.sql("""
                INSERT INTO `tabPage` (
                    name, page_name, module, title, standard, icon,
                    creation, modified, modified_by, owner
                ) VALUES (
                    'incentive-management', 'incentive-management', 'Sindhiapp', 
                    'Incentive & Variable Management', 'Yes', 'fa fa-money',
                    NOW(), NOW(), 'Administrator', 'Administrator'
                )
            """)
            frappe.db.commit()
            print("✅ Page registered")
        else:
            # Fix module if it was set incorrectly to 'Rider'
            frappe.db.sql("""
                UPDATE `tabPage` SET module='Sindhiapp' 
                WHERE name='incentive-management' AND module='Rider'
            """)
            frappe.db.commit()
            print("✓ Page already exists (module verified)")
        
        print("\n✅ Rider Weekly Milestone setup completed!\n")
        
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        frappe.db.rollback()
        frappe.log_error(message=str(e), title="Rider Weekly Milestone Patch v4 Failed")
