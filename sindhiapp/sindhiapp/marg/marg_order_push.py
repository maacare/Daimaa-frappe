"""
Frappe Order → Marg InsertOrderDetailB2C push.

Hook registration (hooks.py):
    doc_events["Order"]["after_insert"] → "sindhiapp.marg.marg_order_push.enqueue_push_to_marg"

The push is always enqueued as a background job so the customer-facing
order creation response is never blocked or delayed by the Marg call.

After a successful push, the returned Marg order reference is stored on
the Order document as marg_order_id.
"""

import frappe
from frappe.utils.background_jobs import enqueue
from sindhiapp.marg.marg_client import call_insert_order_b2c, get_marg_settings


def enqueue_push_to_marg(doc, method=None):
    """
    doc_event handler — fires on Order after_insert.
    Enqueues the actual API call so the order creation path is not blocked.
    """
    # Only push real paid/placed orders — skip drafts
    if doc.get("workflow_state") in (None, "Draft", ""):
        return

    enqueue(
        method="sindhiapp.marg.marg_order_push.push_order_to_marg",
        queue="default",
        timeout=60,
        order_name=doc.name,
        now=False,
    )


def push_order_to_marg(order_name: str):
    """
    Background job: build the Marg payload and call InsertOrderDetailB2C.
    Stores marg_order_id on success.
    """
    try:
        cfg = get_marg_settings()
    except Exception:
        frappe.log_error("Marg Settings not configured. Skipping order push.", "Marg Order Push")
        return

    try:
        order = frappe.get_doc("Order", order_name)
    except frappe.DoesNotExistError:
        frappe.log_error(f"Order {order_name} not found for Marg push.", "Marg Order Push")
        return

    # Avoid double-push
    if order.get("marg_order_id"):
        return

    # Build product code and quantity comma-separated strings (Marg API format)
    order_items = frappe.db.get_list(
        "Order Item",
        filters={"parent": order_name},
        fields=["product_id", "product_quantity"],
        order_by="idx asc",
    )

    if not order_items:
        frappe.log_error(f"Order {order_name} has no items — skipping Marg push.", "Marg Order Push")
        return

    product_codes = []
    quantities = []
    for item in order_items:
        marg_code = frappe.db.get_value("Product Master", item["product_id"], "marg_product_code")
        if marg_code:
            product_codes.append(str(marg_code))
            quantities.append(str(int(item["product_quantity"] or 1)))
        else:
            # Product not synced from Marg — log but continue with remaining items
            frappe.logger("marg").warning(
                f"Product {item['product_id']} has no marg_product_code — excluded from Marg order {order_name}"
            )

    if not product_codes:
        frappe.log_error(
            f"Order {order_name}: No products with marg_product_code found — Marg push skipped.",
            "Marg Order Push",
        )
        return

    payload = {
        "OrderID": "",
        "OrderNo": order.name,
        "Partycode": cfg.get("party_code", ""),      # from Marg Settings (B2C generic or per-customer)
        "CustomerID": order.customer_id or "",
        "MargID": cfg["marg_id"],
        "Type": "C",
        "Sid": cfg.get("salesman_id", "001"),
        "ProductCode": ",".join(product_codes) + ",",
        "Quantity": ",".join(quantities),
        "Free": "0",
        "Lat": "",
        "Lng": "",
        "Address": _build_address_string(order),
        "GpsID": "0",
        "UserType": "1",
        "Points": "0.00",
        "Discounts": "0",
        "Transport": "",
        "Delivery": "",
        "Bankname": "",
        "BankAdd1": "",
        "BankAdd2": "",
        "shipname": "",
        "shipAdd1": "",
        "shipAdd2": "",
        "shipAdd3": "",
        "paymentmode": _map_payment_mode(order.get("payment_mode", "")),
        "paymentmodeAmount": "0",  # Billing is handled in Frappe; send 0 to Marg
        "payment_remarks": "",
        "order_remarks": "Order placed via customer app",
        "CustName": order.customer_name or "",
        "CustMobile": order.customer_mobno or "",
        "DoctorName": "",
        "DoctorMobile": "",
        "CompanyCode": cfg["company_code"],
        "OrderFrom": cfg["company_code"],
    }

    result = call_insert_order_b2c(payload)

    if result.get("success"):
        # Extract Marg's order reference from response
        marg_ref = _extract_marg_order_id(result.get("response", {}))
        if marg_ref:
            frappe.db.set_value("Order", order_name, "marg_order_id", str(marg_ref))
            frappe.db.commit()
        frappe.logger("marg").info(f"Order {order_name} pushed to Marg. Marg ref: {marg_ref}")
    else:
        frappe.log_error(
            f"Marg order push failed for {order_name}: {result.get('error', 'unknown error')}",
            "Marg Order Push",
        )


def _build_address_string(order) -> str:
    parts = [
        order.get("flat_number", ""),
        order.get("lane_number", ""),
        order.get("address_line1", ""),
        order.get("city", ""),
        order.get("pincode", ""),
    ]
    return ", ".join(p for p in parts if p)


def _map_payment_mode(frappe_mode: str) -> str:
    """Map Frappe payment mode to Marg numeric code."""
    mapping = {
        "Cash": "1",
        "Online": "2",
        "Razorpay": "2",
        "UPI": "2",
        "Card": "3",
        "Wallet": "4",
        "COD": "1",
    }
    return mapping.get(frappe_mode, "1")


def _extract_marg_order_id(response: dict) -> str:
    """
    Extract Marg order reference from InsertOrderDetailB2C response.
    Per docs: OrderNo is the tracking reference ("Always return unique order Id").
    OrderId in response is 0 (auto-generated placeholder).
    Response may be wrapped: {"Details": {"Order Details": {"OrderNo": 81172, ...}}}
    """
    if not isinstance(response, dict):
        return ""

    # Unwrap Details layer if present
    target = response
    if "Details" in response and isinstance(response["Details"], dict):
        target = response["Details"]
    # Unwrap "Order Details" layer if present
    if "Order Details" in target and isinstance(target["Order Details"], dict):
        target = target["Order Details"]

    # OrderNo first (unique tracking reference per docs)
    for key in ("OrderNo", "order_no"):
        val = target.get(key)
        if val and str(val) not in ("", "0"):
            return str(val)
    # Fallback to OrderId
    for key in ("OrderId", "OrderID", "order_id"):
        val = target.get(key)
        if val and str(val) not in ("", "0"):
            return str(val)
    return ""
