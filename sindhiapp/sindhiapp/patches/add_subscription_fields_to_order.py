"""
Add subscription tracking fields to Order doctype.

Fields added:
  - subscription_id       : which Subscription Order spawned this order
  - subscription_label    : display string, e.g. "6 Months · Every Weekly"
  - subscription_delivery_id : which Subscription Delivery child row this order fulfils
  - subscription_cancelled   : flag set when the parent subscription was cancelled
                               AFTER this order was already accepted — signals admin to review

NOTE: Uses a two-step approach:
  Step 1 — ALTER TABLE directly (ensures API columns exist, bypasses doctype validation).
  Step 2 — create_custom_fields with ignore_validate=True (form-view visibility only).
  This avoids UniqueFieldnameError that can fire if the Order doctype has a pre-existing
  duplicate fieldname (e.g. workflow_state) in its custom-field list.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

FIELDS_CONFIG = [
    {
        "fieldname": "subscription_id",
        "label": "Subscription ID",
        "fieldtype": "Data",
        "insert_after": "delivery_type",
        "read_only": 1,
        "description": "Subscription Order that generated this order (auto-filled by cron)",
    },
    {
        "fieldname": "subscription_label",
        "label": "Subscription Label",
        "fieldtype": "Data",
        "insert_after": "subscription_id",
        "read_only": 1,
        "description": "Human-readable label, e.g. '6 Months · Every Weekly'",
    },
    {
        "fieldname": "subscription_delivery_id",
        "label": "Subscription Delivery ID",
        "fieldtype": "Data",
        "insert_after": "subscription_label",
        "read_only": 1,
        "description": "Subscription Delivery child row that this order fulfils",
    },
    {
        "fieldname": "subscription_cancelled",
        "label": "Subscription Cancelled (Review)",
        "fieldtype": "Check",
        "insert_after": "subscription_delivery_id",
        "default": "0",
        "description": "Set to 1 when the parent subscription was cancelled after this order was accepted.",
    },
]


def execute():
    # ------------------------------------------------------------------
    # Step 1: Ensure DB columns exist via ALTER TABLE.
    # This is what the API actually needs — done first, unconditionally.
    # ------------------------------------------------------------------
    added_columns = []
    for f in FIELDS_CONFIG:
        if not frappe.db.has_column("Order", f["fieldname"]):
            if f["fieldtype"] == "Check":
                frappe.db.sql(
                    "ALTER TABLE `tabOrder` ADD COLUMN `{}` int(1) NOT NULL DEFAULT 0".format(
                        f["fieldname"]
                    )
                )
            else:
                frappe.db.sql(
                    "ALTER TABLE `tabOrder` ADD COLUMN `{}` varchar(255) DEFAULT NULL".format(
                        f["fieldname"]
                    )
                )
            added_columns.append(f["fieldname"])

    frappe.db.commit()

    if added_columns:
        print("✅ DB columns added to tabOrder: {}".format(", ".join(added_columns)))
    else:
        print("✓ All DB columns already exist on tabOrder")

    # ------------------------------------------------------------------
    # Step 2: Create Custom Field records for form-view visibility.
    # Uses ignore_validate=True to skip validate_fields_for_doctype —
    # which would raise UniqueFieldnameError if the Order doctype already
    # has a duplicate standard field (e.g. workflow_state).
    # ------------------------------------------------------------------
    missing_cf = [
        f for f in FIELDS_CONFIG
        if not frappe.db.exists("Custom Field", "Order-{}".format(f["fieldname"]))
    ]

    if missing_cf:
        try:
            create_custom_fields({"Order": missing_cf}, ignore_validate=True)
            frappe.db.commit()
            print("✅ Custom Field records created for: {}".format(
                ", ".join(f["fieldname"] for f in missing_cf)
            ))
        except Exception as e:
            # DB columns are already added — API will work fine.
            # Custom Field records can be added manually via Frappe desk if needed.
            frappe.log_error(
                "add_subscription_fields_to_order: create_custom_fields failed: {}. "
                "DB columns were added successfully — API endpoints will work. "
                "Add the Custom Fields manually via Frappe Desk if form-view display is needed.".format(str(e)),
                "Subscription Patch Warning"
            )
            print("⚠️  Custom Field creation failed (see error log). DB columns are present — API is functional.")
    else:
        print("✓ Custom Field records already exist")
