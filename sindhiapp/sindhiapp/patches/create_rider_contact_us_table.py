"""
Patch: Create tabRider Contact Us table for the public rider contact form web page.

Columns:
  name         - Frappe standard PK (hash)
  creation     - submission timestamp
  full_name    - rider's name
  phone        - rider's phone number
  email        - rider's email (optional)
  message      - concern / message text

Run: bench migrate
"""

import frappe


def execute():
    try:
        exists = frappe.db.sql("""
            SELECT TABLE_NAME
            FROM INFORMATION_SCHEMA.TABLES
            WHERE TABLE_SCHEMA = DATABASE()
              AND TABLE_NAME   = 'tabRider Contact Us'
        """, as_dict=False)

        if exists:
            frappe.logger().info("[create_rider_contact_us_table] table already exists — skipping")
            return

        frappe.db.sql_ddl("""
            CREATE TABLE `tabRider Contact Us` (
                `name`         VARCHAR(140)  NOT NULL,
                `creation`     DATETIME(6)   DEFAULT NULL,
                `modified`     DATETIME(6)   DEFAULT NULL,
                `modified_by`  VARCHAR(140)  DEFAULT NULL,
                `owner`        VARCHAR(140)  DEFAULT NULL,
                `docstatus`    INT(1)        NOT NULL DEFAULT 0,
                `parent`       VARCHAR(140)  DEFAULT NULL,
                `parentfield`  VARCHAR(140)  DEFAULT NULL,
                `parenttype`   VARCHAR(140)  DEFAULT NULL,
                `idx`          INT(8)        NOT NULL DEFAULT 0,
                `full_name`    VARCHAR(140)  DEFAULT NULL,
                `phone`        VARCHAR(20)   DEFAULT NULL,
                `email`        VARCHAR(254)  DEFAULT NULL,
                `message`      TEXT          DEFAULT NULL,
                `_user_tags`   TEXT          DEFAULT NULL,
                `_comments`    TEXT          DEFAULT NULL,
                `_assign`      TEXT          DEFAULT NULL,
                `_liked_by`    TEXT          DEFAULT NULL,
                PRIMARY KEY (`name`),
                KEY `creation` (`creation`)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
        """)
        frappe.db.commit()
        frappe.logger().info("[create_rider_contact_us_table] table created successfully")

    except Exception as e:
        if "already exists" in str(e).lower():
            frappe.logger().info("[create_rider_contact_us_table] table already exists (via exception)")
        else:
            frappe.logger().error(f"[create_rider_contact_us_table] failed: {e}")
            raise
