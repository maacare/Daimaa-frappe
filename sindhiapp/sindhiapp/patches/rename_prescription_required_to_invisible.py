"""
Rename Product Master.prescription_required -> invisible.

The checkbox labelled "Invisible" in Frappe desk was stored under the misleading
fieldname `prescription_required`. The real prescription flag is `p_r` and is untouched.

Idempotent: safe to run more than once.
"""

import frappe


def execute():
    doctype = "Product Master"
    old, new = "prescription_required", "invisible"

    has_old = frappe.db.has_column(doctype, old)
    has_new = frappe.db.has_column(doctype, new)

    if has_new and not has_old:
        return  # already migrated

    if has_new and has_old:
        # Both exist (e.g. `invisible` was added manually). Keep data in `invisible`.
        frappe.db.sql(f"UPDATE `tab{doctype}` SET `{new}` = `{old}` WHERE `{old}` = 1")
        return

    if not has_old:
        return  # nothing to migrate

    # 1) Point the field definition (standard DocField or Custom Field) at the new name
    for dt in ("DocField", "Custom Field"):
        filters = {"parent": doctype} if dt == "DocField" else {"dt": doctype}
        name = frappe.db.get_value(dt, {**filters, "fieldname": old}, "name")
        if name:
            frappe.db.set_value(dt, name, "fieldname", new, update_modified=False)

    # Property Setters / insert_after references to the old name
    frappe.db.sql(
        "UPDATE `tabProperty Setter` SET field_name=%s WHERE doc_type=%s AND field_name=%s",
        (new, doctype, old),
    )
    frappe.db.sql(
        "UPDATE `tabCustom Field` SET insert_after=%s WHERE dt=%s AND insert_after=%s",
        (new, doctype, old),
    )

    # 2) Rename the DB column (keeps all data)
    frappe.db.rename_column(doctype, old, new) if hasattr(frappe.db, "rename_column") else frappe.db.sql(
        f"ALTER TABLE `tab{doctype}` RENAME COLUMN `{old}` TO `{new}`"
    )

    frappe.clear_cache(doctype=doctype)
