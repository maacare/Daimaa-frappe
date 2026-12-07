"""
Patch v2 to create Rider Pay Settings and Rider Weekly Milestone tables
This patch runs fresh because the previous one was marked executed but failed.

Run: bench migrate
"""

import frappe


def execute():
    """Create Rider Pay Settings and Rider Weekly Milestone tables directly via SQL"""
    
    print("\n=== [v2] Setting up Rider Incentive Tables ===\n")
    
    try:
        # 1. Create Rider Pay Settings (Single DocType)
        setup_rider_pay_settings()
        
        # 2. Create Rider Weekly Milestone table
        setup_rider_weekly_milestone()
        
        frappe.db.commit()
        print("\n✅ [v2] Rider Incentive Tables setup completed!\n")
        
    except Exception as e:
        print(f"\n❌ Error: {str(e)}\n")
        frappe.db.rollback()
        raise


def setup_rider_pay_settings():
    """Setup Rider Pay Settings - Single DocType (data stored in tabSingles)"""
    
    doctype_name = "Rider Pay Settings"
    print(f"[1/2] Setting up {doctype_name}...")
    
    # Step 1: Ensure DocType record exists in tabDocType
    doctype_exists = frappe.db.sql(
        "SELECT name FROM `tabDocType` WHERE name = %s", 
        (doctype_name,), as_list=True
    )
    
    if not doctype_exists:
        print(f"  → Creating DocType record...")
        frappe.db.sql("""
            INSERT INTO `tabDocType` (
                name, module, issingle, custom, track_changes,
                creation, modified, modified_by, owner
            ) VALUES (
                %s, 'Sindhiapp', 1, 0, 1,
                NOW(), NOW(), 'Administrator', 'Administrator'
            )
        """, (doctype_name,))
        print(f"  ✅ DocType record created")
    else:
        print(f"  ✓ DocType record exists")
    
    # Step 2: Create DocField records for the fields
    fields = [
        ('fixed_weekly_pay', 'Currency', 'Fixed Weekly Pay', 1),
        ('base_pay_per_km', 'Currency', 'Base Pay per KM', 2),
        ('distance_source', 'Select', 'Distance Source', 3),
    ]
    
    for fieldname, fieldtype, label, idx in fields:
        field_exists = frappe.db.sql("""
            SELECT name FROM `tabDocField` 
            WHERE parent = %s AND fieldname = %s
        """, (doctype_name, fieldname), as_list=True)
        
        if not field_exists:
            frappe.db.sql("""
                INSERT INTO `tabDocField` (
                    name, parent, parenttype, parentfield, fieldname, 
                    fieldtype, label, idx, creation, modified, modified_by, owner
                ) VALUES (
                    %s, %s, 'DocType', 'fields', %s,
                    %s, %s, %s, NOW(), NOW(), 'Administrator', 'Administrator'
                )
            """, (f"{doctype_name}-{fieldname}", doctype_name, fieldname, fieldtype, label, idx))
    
    # Step 3: Insert default values in tabSingles
    defaults = {
        'fixed_weekly_pay': '2250',
        'base_pay_per_km': '4',
        'distance_source': 'Google Maps API'
    }
    
    for field, value in defaults.items():
        existing = frappe.db.sql(
            "SELECT value FROM `tabSingles` WHERE doctype = %s AND field = %s",
            (doctype_name, field), as_list=True
        )
        
        if not existing:
            frappe.db.sql("""
                INSERT INTO `tabSingles` (doctype, field, value)
                VALUES (%s, %s, %s)
            """, (doctype_name, field, value))
            print(f"  ✅ Set {field} = {value}")
        else:
            print(f"  ✓ {field} = {existing[0][0]}")
    
    print(f"  ✅ {doctype_name} setup complete\n")


def setup_rider_weekly_milestone():
    """Setup Rider Weekly Milestone table"""
    
    doctype_name = "Rider Weekly Milestone"
    table_name = "tabRider Weekly Milestone"
    print(f"[2/2] Setting up {doctype_name}...")
    
    # Step 1: Create the table if not exists
    table_exists = frappe.db.sql(f"SHOW TABLES LIKE '{table_name}'", as_list=True)
    
    if not table_exists:
        print(f"  → Creating table `{table_name}`...")
        frappe.db.sql(f"""
            CREATE TABLE IF NOT EXISTS `{table_name}` (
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
        print(f"  ✅ Table created")
    else:
        print(f"  ✓ Table already exists")
    
    # Step 2: Ensure DocType record exists
    doctype_exists = frappe.db.sql(
        "SELECT name FROM `tabDocType` WHERE name = %s", 
        (doctype_name,), as_list=True
    )
    
    if not doctype_exists:
        print(f"  → Creating DocType record...")
        frappe.db.sql("""
            INSERT INTO `tabDocType` (
                name, module, issingle, custom, track_changes,
                autoname, naming_rule,
                creation, modified, modified_by, owner
            ) VALUES (
                %s, 'Sindhiapp', 0, 0, 1,
                'MILESTONE-.####', 'Expression (old style)',
                NOW(), NOW(), 'Administrator', 'Administrator'
            )
        """, (doctype_name,))
        print(f"  ✅ DocType record created")
    else:
        print(f"  ✓ DocType record exists")
    
    # Step 3: Create DocField records
    fields = [
        ('delivery_count', 'Int', 'Delivery Count', 1),
        ('incentive_amount', 'Currency', 'Incentive Amount', 2),
    ]
    
    for fieldname, fieldtype, label, idx in fields:
        field_exists = frappe.db.sql("""
            SELECT name FROM `tabDocField` 
            WHERE parent = %s AND fieldname = %s
        """, (doctype_name, fieldname), as_list=True)
        
        if not field_exists:
            frappe.db.sql("""
                INSERT INTO `tabDocField` (
                    name, parent, parenttype, parentfield, fieldname, 
                    fieldtype, label, idx, in_list_view, reqd,
                    creation, modified, modified_by, owner
                ) VALUES (
                    %s, %s, 'DocType', 'fields', %s,
                    %s, %s, %s, 1, 1,
                    NOW(), NOW(), 'Administrator', 'Administrator'
                )
            """, (f"{doctype_name}-{fieldname}", doctype_name, fieldname, fieldtype, label, idx))
    
    # Step 4: Insert default milestones
    count = frappe.db.sql(f"SELECT COUNT(*) FROM `{table_name}`")[0][0]
    
    if count == 0:
        print(f"  → Inserting default milestones...")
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
            frappe.db.sql("""
                INSERT IGNORE INTO `tabRider Weekly Milestone` 
                (name, creation, modified, modified_by, owner, docstatus, idx, delivery_count, incentive_amount)
                VALUES (%s, NOW(), NOW(), 'Administrator', 'Administrator', 0, 0, %s, %s)
            """, (milestone_name, delivery_count, incentive_amount))
        
        print(f"  ✅ Inserted {len(default_milestones)} milestones")
    else:
        print(f"  ✓ {count} milestones already exist")
    
    print(f"  ✅ {doctype_name} setup complete\n")
