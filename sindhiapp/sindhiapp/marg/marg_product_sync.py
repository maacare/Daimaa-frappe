"""
Marg → Frappe Product Master synchronisation.

Cron entry (hooks.py):
    "0 */4 * * *": ["sindhiapp.marg.marg_product_sync.sync_products_from_marg"]

Rules:
  - Match Marg product to Frappe Product Master via marg_product_code == Marg's ItemCode.
  - If no match exists → create a new Product Master (is_groomed = 0).
  - If match exists and is_groomed = 0 → update safe fields (product_name, marg_stock_qty).
  - If match exists and is_groomed = 1 → ONLY update marg_stock_qty.
  - NEVER overwrite: mrp_price, sale_price, sales_percentage, image, description.
  - out_of_stock is manual-only — this sync NEVER sets or changes it, regardless of marg_stock_qty.
  - Delta pull: store last_marg_sync datetime in Marg Settings after each run.
"""

import frappe
from frappe.utils import now_datetime
from sindhiapp.marg.marg_client import call_marg_master, get_marg_settings

# Fields Frappe team owns — never overwritten by Marg sync under any circumstances
FRAPPE_OWNED_FIELDS = {
    "mrp_price",
    "sale_price",
    "sales_percentage",
    "image",
    "description",
    "short_description",
    "product_details",
    "todays_deals",
    "hot_selling",
    "invisible",
    "parent_category",
    "sub_category",
    "child_category",
}

# Marg field → Frappe field mapping for ungroomed products
# Actual response field names (verified from live API sample):
#   code, name, stock, MRP, Rate, company, Is_Deleted, remarks, ProductCode
UNGROOMED_FIELD_MAP = {
    "name":           "product_name",       # actual Marg response field
    "company":        "brand_name",         # actual Marg response field
    "MRP":            "marg_mrp",           # stored separately; Frappe team sets mrp_price
    # Legacy/fallback keys (in case future API versions change)
    "ItemName":       "product_name",
    "BrandName":      "brand_name",
    "PackUnit":       "packing_unit_master",
    "HSNCode":        "hsn_code",
    "OpeningQty":     "marg_stock_qty",
}


def _build_frappe_product_dict(marg_item: dict, is_groomed: int) -> dict:
    """
    Build a dict of fields to set on Product Master from a Marg item record.
    Respects grooming rules.
    """
    # "stock" is the actual field name in Marg response; fallbacks for safety
    qty = marg_item.get("stock") or marg_item.get("Stock") or marg_item.get("OpeningQty") or marg_item.get("StockQty") or 0
    updates = {
        "marg_stock_qty": float(qty),
        # out_of_stock is NOT set here — it is a manual-only flag, never derived from Marg stock.
        # Always track when this product was last seen in Marg
        "marg_last_synced": now_datetime(),
    }

    if not is_groomed:
        # Safe to update display-neutral fields
        already_set = set()
        for marg_key, frappe_key in UNGROOMED_FIELD_MAP.items():
            if frappe_key in already_set:
                continue  # first match wins (actual field name takes priority)
            if marg_key in marg_item and marg_item[marg_key] is not None:
                if frappe_key not in FRAPPE_OWNED_FIELDS:
                    updates[frappe_key] = marg_item[marg_key]
                    already_set.add(frappe_key)

    return updates


def sync_products_from_marg():
    """
    Scheduled cron handler.
    Pulls all pages from MargMST2017 and upserts into Product Master.
    """
    try:
        cfg = get_marg_settings()
    except Exception:
        # Settings not configured yet — skip silently
        frappe.log_error("Marg Settings not configured. Skipping product sync.", "Marg Product Sync")
        return

    # Delta: use last_marg_sync from settings, or empty for full pull
    last_sync = cfg.get("last_marg_sync") or ""
    created = updated = skipped = 0
    index = 0

    while True:
        products = call_marg_master(datetime_str=last_sync, index=index)
        if not products:
            break  # No more pages

        for item in products:
            try:
                _upsert_product(item)
                # count inside helper would require return values — keep it simple
            except Exception as e:
                frappe.log_error(
                    f"Failed to sync Marg product {item.get('ItemCode', '?')}: {e}",
                    "Marg Product Sync"
                )

        if len(products) < 100:
            # Marg returns pages of 100; fewer means last page
            break
        index += 1

    # Update last_marg_sync timestamp
    try:
        frappe.db.set_value("Marg Settings", "Marg Settings", "last_marg_sync", str(now_datetime()))
        frappe.db.commit()
    except Exception as e:
        frappe.log_error(f"Could not update last_marg_sync: {e}", "Marg Product Sync")

    frappe.logger("marg").info(f"Marg product sync complete. Index reached: {index}")


def _upsert_product(marg_item: dict):
    """
    Insert or update a single Product Master record from a Marg item dict.

    Expected Marg fields: ItemCode, ItemName, BrandName, OpeningQty, MRP, PackUnit, HSNCode
    """
    # "code" is the actual Marg item code field in API response; fallbacks for safety
    item_code = (
        marg_item.get("code") or marg_item.get("Code")
        or marg_item.get("ItemCode") or marg_item.get("Itemcode") or marg_item.get("item_code")
    )
    if not item_code:
        return  # Cannot sync without a stable SKU

    item_code = str(item_code).strip()

    # Check if product already exists in Frappe
    existing = frappe.db.get_value(
        "Product Master",
        {"marg_product_code": item_code},
        ["name", "is_groomed"],
        as_dict=True,
    )

    updates = _build_frappe_product_dict(marg_item, is_groomed=existing.is_groomed if existing else 0)

    if existing:
        # Update existing product
        frappe.db.set_value("Product Master", existing.name, updates)
        frappe.db.commit()
    else:
        # Create new ungroomed product
        doc = frappe.new_doc("Product Master")
        doc.marg_product_code = item_code
        doc.product_name = (
            marg_item.get("name") or marg_item.get("Name")
            or marg_item.get("ItemName") or item_code
        ).strip()
        doc.brand_name = (
            marg_item.get("company") or marg_item.get("Company")
            or marg_item.get("BrandName") or ""
        )
        doc.packing_unit_master = marg_item.get("PackUnit", "")
        stock_qty = (
            marg_item.get("stock") or marg_item.get("Stock")
            or marg_item.get("OpeningQty") or 0
        )
        doc.marg_stock_qty = float(stock_qty or 0)
        # out_of_stock is NOT set here — it is a manual-only flag, never derived from Marg stock.
        doc.is_groomed = 0
        doc.marg_mrp = float(marg_item.get("MRP", 0) or 0)
        doc.marg_last_synced = now_datetime()
        # New products from Marg are hidden from app until Frappe team grooms them
        doc.is_deleted = 1  # or use a separate "is_published" flag if available
        # ignore_links=True: Marg company names won't exist as Frappe Brand records
        doc.insert(ignore_permissions=True, ignore_links=True)
        frappe.db.commit()


@frappe.whitelist()
def manual_sync_products():
    """
    Frappe whitelisted API for triggering a manual full product sync from the desk.
    Usage: bench execute sindhiapp.marg.marg_product_sync.manual_sync_products
    """
    try:
        # Force full pull by clearing the datetime
        frappe.db.set_value("Marg Settings", "Marg Settings", "last_marg_sync", "")
        frappe.db.commit()
        sync_products_from_marg()
        return {"status": "success", "message": "Marg product sync completed."}
    except Exception as e:
        frappe.log_error(str(e), "Manual Marg Sync")
        return {"status": "error", "message": str(e)}
