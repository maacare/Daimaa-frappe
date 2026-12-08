import frappe


def get_out_of_stock_product_ids(product_ids):
    """Return the subset of product_ids whose Product Master has out_of_stock = 1."""
    product_ids = list({p for p in product_ids if p})
    if not product_ids:
        return set()
    rows = frappe.get_all(
        "Product Master",
        filters={"name": ["in", product_ids], "out_of_stock": 1},
        fields=["name"],
    )
    return {r.name for r in rows}


def get_invisible_product_ids(product_ids):
    """Return the subset of product_ids whose Product Master has invisible = 1."""
    product_ids = list({p for p in product_ids if p})
    if not product_ids:
        return set()
    rows = frappe.get_all(
        "Product Master",
        filters={"name": ["in", product_ids], "invisible": 1},
        fields=["name"],
    )
    return {r.name for r in rows}


def drop_invisible_items(items):
    """Return cart item rows without products an admin has marked invisible.

    Hide-only: the Active Cart Item rows are not deleted, so they reappear if the
    admin un-ticks Invisible later.
    """
    items = list(items or [])
    hidden = get_invisible_product_ids([i.get("product_id") for i in items])
    if not hidden:
        return items
    return [i for i in items if i.get("product_id") not in hidden]


def split_cart_items(items):
    """Split cart item rows (dicts with product_id) into (orderable, out_of_stock) lists.

    Uses the live out_of_stock flag, so callers never rely on a stale cart total.
    Invisible products are dropped from both lists.
    """
    items = drop_invisible_items(items)
    oos_ids = get_out_of_stock_product_ids([i.get("product_id") for i in items])
    orderable = [i for i in items if i.get("product_id") not in oos_ids]
    out_of_stock = [i for i in items if i.get("product_id") in oos_ids]
    return orderable, out_of_stock


# Cart fields that feed the Order totals; frozen with the items when a Razorpay order is created
SNAPSHOT_CART_FIELDS = [
    "total_gst_applied", "total_mrp", "total_saving", "total_amount_payable",
    "applied_coupon_code", "discounted__amount", "delivery_charges",
    "use_maa_coins", "maa_coins", "upload_prescription_id", "urgent_delivery",
]
SNAPSHOT_MAX_AGE_HOURS = 24


def save_cart_snapshot(razorpay_order_id, cart_id, cart, items):
    """Freeze the orderable items and cart amounts for a Razorpay order."""
    payload = {
        "cart": {f: cart.get(f) for f in SNAPSHOT_CART_FIELDS},
        "items": [dict(i) for i in items],
    }
    doc = frappe.get_doc({
        "doctype": "Razorpay Cart Snapshot",
        "razorpay_order_id": razorpay_order_id,
        "cart_id": cart_id,
        "snapshot": frappe.as_json(payload),
    })
    doc.insert(ignore_permissions=True)
    frappe.db.commit()


def load_cart_snapshot(razorpay_order_id):
    """Return {"cart": {...}, "items": [...]} for a Razorpay order, or None if absent or stale."""
    if not razorpay_order_id:
        return None
    row = frappe.db.get_value(
        "Razorpay Cart Snapshot", razorpay_order_id, ["snapshot", "creation"], as_dict=True
    )
    if not row or not row.snapshot:
        return None
    if frappe.utils.time_diff_in_hours(frappe.utils.now_datetime(), row.creation) > SNAPSHOT_MAX_AGE_HOURS:
        return None
    return frappe.parse_json(row.snapshot)


def mark_out_of_stock(items):
    """Add an out_of_stock (0/1) key to each cart item dict, in place."""
    oos_ids = get_out_of_stock_product_ids([i.get("product_id") for i in items])
    for i in items:
        i["out_of_stock"] = 1 if i.get("product_id") in oos_ids else 0
    return items


def refresh_cart_totals_if_out_of_stock(cart_name):
    """Recompute stored cart totals when the cart holds an out-of-stock item.

    A product can be flagged after the cart was last saved, leaving the stored total stale.
    Returns True if a recompute ran.
    """
    items = frappe.get_all("Active Cart Item", filters={"parent": cart_name}, fields=["product_id"])
    ids = [i.product_id for i in items]
    if not get_out_of_stock_product_ids(ids) and not get_invisible_product_ids(ids):
        return False
    from sindhiapp.api import active_cart_amounts
    active_cart_amounts(frappe.get_doc("Active Cart", cart_name), "update")
    return True
