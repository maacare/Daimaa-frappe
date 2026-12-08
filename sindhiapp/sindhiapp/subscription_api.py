"""
Subscription API — sindhiapp.subscription_api

All endpoints follow the Frappe convention:
  - @frappe.whitelist() for customer-facing endpoints
  - Responses wrapped by Frappe in {"message": <return value>}
  - Error envelope: {"status": "failed"|"error", "message": "..."}
  - Success envelope: {"status": "success", "data": {...}}

MVP endpoints (Phase 1):
  1. create_subscription
  2. list_subscriptions
  3. get_subscription
  4. cancel_subscription
  8. (extend get_oreder_details_api in api.py — see api.py changes)

Edit (all fields) — also MVP per user requirement:
  7. update_subscription

Phase 2 stubs (fully implemented, not yet wired to UI):
  5. pause_subscription
  6. resume_subscription

Internal helpers (not whitelisted):
  - auto_sync_subscription_deliveries   (cron, daily 08:00)
  - sync_subscription_delivery_on_order_update  (called from custom_doc_events)
"""

import frappe
import pytz
from datetime import datetime, timedelta


# ---------------------------------------------------------------------------
# Constants — must match client-side cadence table in SUBSCRIPTION_API_SPEC.md
# ---------------------------------------------------------------------------

FREQUENCY_DAYS = {
    "weekly": 7,
    "biweekly": 15,
    "monthly": 30,
}

DELIVERIES_PER_MONTH = {
    "weekly": 4,
    "biweekly": 2,
    "monthly": 1,
}

VALID_DURATIONS = [3, 6, 12]
VALID_FREQUENCIES = ["weekly", "biweekly", "monthly"]

FREQ_LABEL = {
    "weekly": "Every Weekly",
    "biweekly": "Every 15 Days",
    "monthly": "Monthly",
}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _resolve_child_customer(customer_id):
    """
    If customer_id is a CHILD-xxx ID, resolve to parent CUST-xxx.
    Returns tuple: (resolved_parent_customer_id, original_child_customer_id or None)
    
    Examples:
    - Input: "CUST-0001" → Output: ("CUST-0001", None)
    - Input: "CHILD-2026-06-05-001" → Output: ("CUST-0001", "CHILD-2026-06-05-001")
    """
    if not customer_id:
        return (customer_id, None)
    
    # Check if this is a child customer ID
    if str(customer_id).upper().startswith('CHILD-'):
        # Resolve to parent
        parent_id = frappe.db.get_value('Child Customer', customer_id, 'parent_customer_id')
        if parent_id:
            return (parent_id, customer_id)
        else:
            # Child customer not found, return as-is (will fail validation later)
            return (customer_id, None)
    
    # Regular customer ID
    return (customer_id, None)


def _is_subscription_accessible(sub_doc, parent_customer_id, child_customer_id=None):
    """
    Ownership guard for subscription APIs.
    - Parent callers (CUST-xxx): can access all subscriptions under that parent.
    - Child callers (CHILD-xxx): can access only subscriptions created for that child.
    """
    if sub_doc.customer_id != parent_customer_id:
        return False

    if child_customer_id:
        return (getattr(sub_doc, "child_customer_id", "") or "") == child_customer_id

    return True


def _today_kolkata():
    """Return today's date in Asia/Kolkata timezone."""
    tz = pytz.timezone("Asia/Kolkata")
    return datetime.now(tz).date()


def _parse_date(value):
    """Parse ISO YYYY-MM-DD string to a date object (pass-through if already date)."""
    if isinstance(value, str):
        return datetime.strptime(value, "%Y-%m-%d").date()
    return value


def _generate_deliveries(sub_doc, start_date, quantity, frequency, duration_months, amount_per_delivery):
    """
    Append Subscription Delivery child rows to sub_doc.
    Returns the total number of deliveries generated.
    """
    freq_days = FREQUENCY_DAYS[frequency]
    per_month = DELIVERIES_PER_MONTH[frequency]
    total = per_month * duration_months
    current = start_date
    for _ in range(total):
        row = sub_doc.append("deliveries", {})
        row.delivery_date = current
        row.status = "upcoming"
        row.amount = amount_per_delivery
        row.item_count = quantity
        row.order_id = ""
        current = current + timedelta(days=freq_days)
    return total


def _update_next_delivery_date(sub_doc):
    """
    Set sub_doc.next_delivery_date to the earliest upcoming delivery
    that has NOT yet been synced to tabOrder (order_id is blank).
    If all deliveries are processed/cancelled, sets it to None.
    """
    upcoming = [
        d for d in sub_doc.deliveries
        if d.status == "upcoming" and not d.order_id
    ]
    if upcoming:
        upcoming.sort(key=lambda x: x.delivery_date)
        sub_doc.next_delivery_date = upcoming[0].delivery_date
    else:
        sub_doc.next_delivery_date = None


def _validate_address_ownership(address_id, customer_id, child_customer_id=None):
    """
    Return True if address_id belongs to customer_id (or child_customer_id).
    Supports both CUST-* (parent) and CHILD-* customer IDs.
    Address ownership is stored in the Dynamic Link table (link_doctype=Customer).
    Falls back to name-based check (address names contain customer_id by convention).
    """
    # For child customers, check both parent and child ownership
    customers_to_check = [customer_id]
    if child_customer_id:
        customers_to_check.append(child_customer_id)

    for cust_id in customers_to_check:
        # Primary check: Dynamic Link table (how addresses are linked to customers)
        if frappe.db.exists("Dynamic Link", {
            "link_doctype": "Customer",
            "link_name": cust_id,
            "parent": address_id,
            "parenttype": "Address"
        }):
            return True

        # Fallback: address name contains customer_id (naming convention: CUST-xxx-Billing)
        if cust_id in str(address_id):
            return True

    return False


def _build_address_block(sub_doc):
    """Build the address sub-object for the API response."""
    try:
        addr = frappe.get_doc("Address", sub_doc.address_id)
        formatted = sub_doc.address_formatted or (
            ", ".join(filter(None, [
                addr.address_title, addr.city, addr.state, addr.pincode
            ]))
        )
        return {
            "address_id": sub_doc.address_id,
            "formatted_address": formatted,
            "city": addr.city or "",
            "state": addr.state or "",
            "postal_code": addr.pincode or "",
        }
    except Exception:
        return {
            "address_id": sub_doc.address_id or "",
            "formatted_address": sub_doc.address_formatted or "",
            "city": "",
            "state": "",
            "postal_code": "",
        }


def _build_subscription_response(sub_doc, include_deliveries=True):
    """
    Serialise a Subscription Order doc into the API contract shape defined in
    SUBSCRIPTION_API_SPEC.md §Data Contracts.
    """
    deliveries = []
    if include_deliveries:
        for d in sub_doc.deliveries:
            deliveries.append({
                "id": d.name,
                "subscription_id": sub_doc.name,
                "order_id": d.order_id or None,
                "delivery_date": str(d.delivery_date) if d.delivery_date else None,
                "status": d.status,
                "amount": d.amount or 0,
                "item_count": d.item_count or 0,
            })

    return {
        "id": sub_doc.name,
        "customer_id": sub_doc.customer_id,
        "child_customer_id": getattr(sub_doc, 'child_customer_id', None) or None,
        "product_id": sub_doc.product_id,
        "product_name": sub_doc.product_name or "",
        "product_image": sub_doc.product_image or "",
        "product_brand": sub_doc.product_brand or "",
        "product_packing": sub_doc.product_packing or "",
        "product_unit": sub_doc.product_unit or "",
        "product_sale_price": sub_doc.product_sale_price or 0,
        "product_mrp": sub_doc.product_mrp or 0,
        "quantity": sub_doc.quantity,
        "frequency": sub_doc.frequency,
        "duration_months": sub_doc.duration_months,
        "total_deliveries": sub_doc.total_deliveries,
        "start_date": str(sub_doc.start_date) if sub_doc.start_date else None,
        "next_delivery_date": str(sub_doc.next_delivery_date) if sub_doc.next_delivery_date else None,
        "amount_per_delivery": sub_doc.amount_per_delivery or 0,
        "total_amount": sub_doc.total_amount or 0,
        "address": _build_address_block(sub_doc),
        "status": sub_doc.status,
        "created_at": str(sub_doc.creation) if sub_doc.creation else None,
        "cancelled_at": str(sub_doc.cancelled_at) if sub_doc.cancelled_at else None,
        "deliveries": deliveries,
    }


# ---------------------------------------------------------------------------
# 1. CREATE SUBSCRIPTION
# ---------------------------------------------------------------------------

@frappe.whitelist()
def create_subscription(customer_id, product_id, quantity, frequency,
                        duration_months, start_date, address_id):
    """
    POST /api/method/sindhiapp.subscription_api.create_subscription

    Creates a new Subscription Order and generates the full delivery schedule.
    Returns the complete Subscription object.
    
    Supports both parent customers (CUST-xxx) and child customers (CHILD-xxx).
    When a child customer creates a subscription, the parent customer ID is stored
    in customer_id and the child ID is stored in child_customer_id.
    """
    try:
        # --- Resolve child customer to parent ---
        resolved_customer_id, child_customer_id = _resolve_child_customer(customer_id)
        
        # Update customer_id to use resolved parent
        customer_id = resolved_customer_id
        
        quantity = int(quantity)
        duration_months = int(duration_months)
        start_date_obj = _parse_date(start_date)

        # --- Business rule validations ---
        if start_date_obj < _today_kolkata():
            return {"status": "failed", "message": "Start date must be today or in the future"}

        if duration_months not in VALID_DURATIONS:
            return {"status": "failed",
                    "message": f"Duration must be one of: {VALID_DURATIONS} months"}

        if frequency not in VALID_FREQUENCIES:
            return {"status": "failed",
                    "message": f"Frequency must be one of: {VALID_FREQUENCIES}"}

        if not (1 <= quantity <= 99):
            return {"status": "failed", "message": "Quantity must be between 1 and 99"}

        # --- Product validation ---
        product = frappe.db.get_value(
            "Product Master",
            product_id,
            ["name", "product_name", "image", "brand_name",
             "packing_unit_master", "unit_master",
             "sale_price", "mrp_price",
             "is_subscription", "out_of_stock"],
            as_dict=True
        )
        if not product:
            return {"status": "failed", "message": "Product not found"}

        if not int(product.get("is_subscription") or 0):
            return {"status": "failed",
                    "message": "This product is not available for subscription"}

        if int(product.get("out_of_stock") or 0):
            return {"status": "failed", "message": "Product is currently out of stock"}

        # --- Address ownership (check both parent and child) ---
        if not _validate_address_ownership(address_id, customer_id, child_customer_id):
            return {"status": "failed",
                    "message": "Address does not belong to this customer"}

        # --- No duplicate active subscription for same product+customer scope ---
        # Parent subscription and each child subscription are tracked separately.
        duplicate_exists = False
        if child_customer_id:
            duplicate_exists = bool(frappe.db.exists(
                "Subscription Order",
                {
                    "customer_id": customer_id,
                    "child_customer_id": child_customer_id,
                    "product_id": product_id,
                    "status": ["in", ["active", "paused"]],
                },
            ))
        else:
            duplicate_exists = bool(frappe.db.sql(
                """
                SELECT name
                FROM `tabSubscription Order`
                WHERE customer_id = %s
                  AND product_id = %s
                  AND status IN ('active', 'paused')
                  AND IFNULL(child_customer_id, '') = ''
                LIMIT 1
                """,
                (customer_id, product_id),
                as_dict=False,
            ))

        if duplicate_exists:
            return {"status": "failed",
                    "message": "An active subscription already exists for this product. "
                               "Please edit or cancel the existing one first."}

        # --- Compute amounts ---
        per_month = DELIVERIES_PER_MONTH[frequency]
        total_deliveries = per_month * duration_months
        amount_per_delivery = round(float(product.get("sale_price") or 0) * quantity, 2)
        total_amount = round(amount_per_delivery * total_deliveries, 2)

        # --- Snapshot address ---
        addr_doc = frappe.get_doc("Address", address_id)
        formatted_address = ", ".join(filter(None, [
            addr_doc.address_title, addr_doc.city, addr_doc.state, addr_doc.pincode
        ]))

        # --- Create Subscription Order ---
        sub_doc = frappe.new_doc("Subscription Order")
        sub_doc.customer_id = customer_id  # Parent customer ID
        sub_doc.child_customer_id = child_customer_id or ""  # Child customer ID if applicable
        sub_doc.product_id = product_id
        sub_doc.product_name = product.get("product_name") or ""
        sub_doc.product_image = product.get("image") or ""
        sub_doc.product_brand = product.get("brand_name") or ""
        sub_doc.product_packing = product.get("packing_unit_master") or ""
        sub_doc.product_unit = product.get("unit_master") or ""
        sub_doc.product_sale_price = float(product.get("sale_price") or 0)
        sub_doc.product_mrp = float(product.get("mrp_price") or 0)
        sub_doc.quantity = quantity
        sub_doc.frequency = frequency
        sub_doc.duration_months = duration_months
        sub_doc.total_deliveries = total_deliveries
        sub_doc.start_date = start_date_obj
        sub_doc.next_delivery_date = start_date_obj
        sub_doc.amount_per_delivery = amount_per_delivery
        sub_doc.total_amount = total_amount
        sub_doc.address_id = address_id
        sub_doc.address_formatted = formatted_address
        sub_doc.status = "active"
        sub_doc.payment_mode = "Cash on Delivery"

        # --- Generate delivery schedule ---
        _generate_deliveries(
            sub_doc, start_date_obj, quantity, frequency,
            duration_months, amount_per_delivery
        )

        sub_doc.insert(ignore_permissions=True)
        frappe.db.commit()

        # Immediately sync the first delivery to tabOrder.
        # The cron only processes deliveries whose delivery_date == today+4,
        # so delivery #1 (start_date = today/tomorrow) would be skipped forever.
        first_delivery = sub_doc.deliveries[0] if sub_doc.deliveries else None
        if first_delivery and not first_delivery.order_id:
            first_order_name = _create_order_from_subscription(sub_doc, first_delivery)
            if first_order_name:
                first_delivery.order_id = first_order_name
                _update_next_delivery_date(sub_doc)
                sub_doc.save(ignore_permissions=True)
                frappe.db.commit()
            else:
                frappe.log_error(
                    f"create_subscription - first delivery order creation returned None "
                    f"for sub {sub_doc.name}. Check Frappe error log for details.",
                    "Subscription First Order Failed"
                )

        frappe.logger().info(
            f"create_subscription - Created {sub_doc.name} for customer "
            f"{customer_id}, product {product_id}, {total_deliveries} deliveries"
        )

        return {
            "status": "success",
            "data": _build_subscription_response(sub_doc, include_deliveries=True)
        }

    except Exception:
        frappe.log_error(frappe.get_traceback(), "create_subscription Error")
        return {"status": "error", "message": "Failed to create subscription. Please try again."}


# ---------------------------------------------------------------------------
# 2. LIST SUBSCRIPTIONS
# ---------------------------------------------------------------------------

@frappe.whitelist()
def list_subscriptions(customer_id, status=None, start=0, page_length=50):
    """
    GET /api/method/sindhiapp.subscription_api.list_subscriptions

    Returns paginated list of subscriptions for a customer.
    Deliveries array is intentionally empty — call get_subscription for full detail.
    Supports optional ?status=active|paused|cancelled filter.
    
    Supports both parent customers (CUST-xxx) and child customers (CHILD-xxx).
    Child callers only receive subscriptions created for that child.
    """
    try:
        # --- Resolve child customer to parent ---
        resolved_customer_id, child_customer_id = _resolve_child_customer(customer_id)
        
        start = int(start)
        page_length = int(page_length)

        filters = {"customer_id": resolved_customer_id}
        if child_customer_id:
            filters["child_customer_id"] = child_customer_id
        if status:
            filters["status"] = status

        total_count = frappe.db.count("Subscription Order", filters)
        subs = frappe.get_all(
            "Subscription Order",
            filters=filters,
            fields=[
                "name", "customer_id", "child_customer_id", "product_id", "product_name",
                "product_image", "product_brand", "product_packing", "product_unit",
                "product_sale_price", "product_mrp",
                "quantity", "frequency", "duration_months", "total_deliveries",
                "start_date", "next_delivery_date", "amount_per_delivery", "total_amount",
                "address_id", "address_formatted", "status", "creation", "cancelled_at"
            ],
            order_by="creation desc",
            start=start,
            page_length=page_length
        )

        # Batch-fetch relation from tabChild Customer for all child subscriptions in
        # this page — avoids an N+1 query while keeping unrelated code untouched.
        child_ids = list({s.get('child_customer_id') for s in subs if s.get('child_customer_id')})
        child_relation_map = {}
        if child_ids:
            rows = frappe.get_all(
                "Child Customer",
                filters={"name": ["in", child_ids]},
                fields=["name", "relation"],
            )
            child_relation_map = {r.name: r.relation or "" for r in rows}

        result = []
        for s in subs:
            child_id = s.get('child_customer_id') or None
            result.append({
                "id": s.name,
                "customer_id": s.customer_id,
                "child_customer_id": child_id,
                "child_relation": child_relation_map.get(child_id, "") if child_id else None,
                "product_id": s.product_id,
                "product_name": s.product_name or "",
                "product_image": s.product_image or "",
                "product_brand": s.product_brand or "",
                "product_packing": s.product_packing or "",
                "product_unit": s.product_unit or "",
                "product_sale_price": s.product_sale_price or 0,
                "product_mrp": s.product_mrp or 0,
                "quantity": s.quantity,
                "frequency": s.frequency,
                "duration_months": s.duration_months,
                "total_deliveries": s.total_deliveries,
                "start_date": str(s.start_date) if s.start_date else None,
                "next_delivery_date": str(s.next_delivery_date) if s.next_delivery_date else None,
                "amount_per_delivery": s.amount_per_delivery or 0,
                "total_amount": s.total_amount or 0,
                "address": {
                    "address_id": s.address_id or "",
                    "formatted_address": s.address_formatted or "",
                },
                "status": s.status,
                "created_at": str(s.creation) if s.creation else None,
                "cancelled_at": str(s.cancelled_at) if s.cancelled_at else None,
                "deliveries": [],   # empty — load on-demand via get_subscription
            })

        return {
            "status": "success",
            "data": {
                "subscriptions": result,
                "total_count": total_count
            }
        }

    except Exception:
        frappe.log_error(frappe.get_traceback(), "list_subscriptions Error")
        return {"status": "error", "message": "Failed to load subscriptions. Please try again."}


# ---------------------------------------------------------------------------
# 3. GET SUBSCRIPTION DETAILS
# ---------------------------------------------------------------------------

@frappe.whitelist()
def get_subscription(subscription_id, customer_id):
    """
    GET /api/method/sindhiapp.subscription_api.get_subscription

    Returns the full Subscription object including all delivery rows.
    Powers the month-by-month timeline on SubscriptionDetails screen.
    
    Supports both parent customers (CUST-xxx) and child customers (CHILD-xxx).
    """
    try:
        # --- Resolve child customer to parent ---
        resolved_customer_id, child_customer_id = _resolve_child_customer(customer_id)
        
        if not frappe.db.exists("Subscription Order", subscription_id):
            return {"status": "not_found", "message": "Subscription not found"}

        sub_doc = frappe.get_doc("Subscription Order", subscription_id)

        # Check ownership (child callers can only access their own subscription rows)
        if not _is_subscription_accessible(sub_doc, resolved_customer_id, child_customer_id):
            return {"status": "not_found", "message": "Subscription not found"}

        return {
            "status": "success",
            "data": _build_subscription_response(sub_doc, include_deliveries=True)
        }

    except Exception:
        frappe.log_error(frappe.get_traceback(), "get_subscription Error")
        return {"status": "error", "message": "Failed to load subscription. Please try again."}


# ---------------------------------------------------------------------------
# 4. CANCEL SUBSCRIPTION
# ---------------------------------------------------------------------------

@frappe.whitelist()
def cancel_subscription(subscription_id, customer_id, reason=None):
    """
    POST /api/method/sindhiapp.subscription_api.cancel_subscription

    Cancels a subscription and all future upcoming deliveries.
    - Order already placed (Order Placed / Payment Pending) → auto-cancelled
    - Order already accepted or beyond → subscription_cancelled flag set for admin review
    - Delivered orders → untouched
    
    Supports both parent customers (CUST-xxx) and child customers (CHILD-xxx).
    """
    try:
        # --- Resolve child customer to parent ---
        resolved_customer_id, child_customer_id = _resolve_child_customer(customer_id)
        
        if not frappe.db.exists("Subscription Order", subscription_id):
            return {"status": "not_found", "message": "Subscription not found"}

        sub_doc = frappe.get_doc("Subscription Order", subscription_id)

        # Check ownership (child callers can only access their own subscription rows)
        if not _is_subscription_accessible(sub_doc, resolved_customer_id, child_customer_id):
            return {"status": "not_found", "message": "Subscription not found"}

        if sub_doc.status == "cancelled":
            return {"status": "failed", "message": "Subscription is already cancelled"}

        now = datetime.utcnow()

        # Cancel each upcoming delivery and handle any already-synced orders
        for d in sub_doc.deliveries:
            if d.status == "upcoming":
                if d.order_id:
                    _handle_order_on_subscription_cancel(d.order_id, subscription_id)
                d.status = "cancelled"

        sub_doc.status = "cancelled"
        sub_doc.cancel_reason = reason or ""
        sub_doc.cancelled_at = now
        sub_doc.save(ignore_permissions=True)
        frappe.db.commit()

        frappe.logger().info(
            f"cancel_subscription - Cancelled {subscription_id} for customer {customer_id}"
        )

        return {
            "status": "success",
            "data": {
                "id": sub_doc.name,
                "status": "cancelled",
                "cancelled_at": now.isoformat() + "Z"
            }
        }

    except Exception:
        frappe.log_error(frappe.get_traceback(), "cancel_subscription Error")
        return {"status": "error", "message": "Failed to cancel subscription. Please try again."}


def _handle_order_on_subscription_cancel(order_id, subscription_id):
    """
    When a subscription is cancelled:
    - If the linked Order has not yet been accepted → auto-cancel it (COD, no payment taken)
    - If the Order is already accepted / in-process → set subscription_cancelled flag for admin
    """
    try:
        order_state = frappe.db.get_value("Order", order_id, "workflow_state")
        if not order_state:
            return

        if order_state in ("Order Placed", "Payment Pending"):
            frappe.db.set_value("Order", order_id, "workflow_state", "Cancelled")
            frappe.logger().info(
                f"_handle_order_on_subscription_cancel - Auto-cancelled Order {order_id} "
                f"(was {order_state}) because subscription {subscription_id} was cancelled"
            )
        else:
            # Order is accepted or further along — flag for admin review
            frappe.db.set_value("Order", order_id, "subscription_cancelled", 1)
            frappe.logger().info(
                f"_handle_order_on_subscription_cancel - Flagged Order {order_id} "
                f"(state: {order_state}) for admin review — parent subscription {subscription_id} cancelled"
            )
    except Exception as e:
        frappe.log_error(
            f"_handle_order_on_subscription_cancel failed for order {order_id}: {str(e)}",
            "Subscription Cancel Order Handling"
        )


# ---------------------------------------------------------------------------
# 7. UPDATE SUBSCRIPTION  (Edit — all fields)
# ---------------------------------------------------------------------------

@frappe.whitelist()
def update_subscription(subscription_id, customer_id,
                        quantity=None, frequency=None,
                        duration_months=None, start_date=None,
                        address_id=None):
    """
    POST /api/method/sindhiapp.subscription_api.update_subscription

    Edits any combination of fields on an active/paused subscription.
    - All upcoming (not yet delivered) deliveries are replaced with a fresh schedule.
    - Already-delivered deliveries are preserved.
    - Upcoming orders that were already synced to tabOrder and not yet accepted are cancelled.
    
    Supports both parent customers (CUST-xxx) and child customers (CHILD-xxx).
    """
    try:
        # --- Resolve child customer to parent ---
        resolved_customer_id, child_customer_id = _resolve_child_customer(customer_id)
        
        if not frappe.db.exists("Subscription Order", subscription_id):
            return {"status": "not_found", "message": "Subscription not found"}

        sub_doc = frappe.get_doc("Subscription Order", subscription_id)

        # Check ownership (child callers can only access their own subscription rows)
        if not _is_subscription_accessible(sub_doc, resolved_customer_id, child_customer_id):
            return {"status": "not_found", "message": "Subscription not found"}

        if sub_doc.status == "cancelled":
            return {"status": "failed", "message": "Cannot edit a cancelled subscription"}

        # Merge with existing values
        new_quantity = int(quantity) if quantity is not None else sub_doc.quantity
        new_frequency = frequency if frequency is not None else sub_doc.frequency
        new_duration_months = int(duration_months) if duration_months is not None else sub_doc.duration_months
        new_address_id = address_id if address_id is not None else sub_doc.address_id

        if start_date:
            new_start_date = _parse_date(start_date)
        else:
            new_start_date = sub_doc.start_date

        # --- Validations ---
        if new_start_date < _today_kolkata():
            return {"status": "failed", "message": "Start date must be today or in the future"}

        if new_duration_months not in VALID_DURATIONS:
            return {"status": "failed",
                    "message": f"Duration must be one of: {VALID_DURATIONS} months"}

        if new_frequency not in VALID_FREQUENCIES:
            return {"status": "failed",
                    "message": f"Frequency must be one of: {VALID_FREQUENCIES}"}

        if not (1 <= new_quantity <= 99):
            return {"status": "failed", "message": "Quantity must be between 1 and 99"}

        if new_address_id != sub_doc.address_id:
            # Get child_customer_id from subscription doc
            sub_child_customer_id = getattr(sub_doc, 'child_customer_id', None) or ""
            if not _validate_address_ownership(new_address_id, resolved_customer_id, sub_child_customer_id):
                return {"status": "failed",
                        "message": "Address does not belong to this customer"}

        # Cancel already-synced upcoming orders that haven't been accepted yet
        for d in sub_doc.deliveries:
            if d.status == "upcoming" and d.order_id:
                try:
                    order_state = frappe.db.get_value("Order", d.order_id, "workflow_state")
                    if order_state in ("Order Placed", "Payment Pending"):
                        frappe.db.set_value("Order", d.order_id, "workflow_state", "Cancelled")
                        frappe.logger().info(
                            f"update_subscription - Auto-cancelled Order {d.order_id} "
                            f"due to subscription edit on {subscription_id}"
                        )
                except Exception as e:
                    frappe.log_error(
                        f"update_subscription - Order cancel failed for {d.order_id}: {str(e)}",
                        "update_subscription"
                    )

        # Drop all upcoming deliveries; keep delivered ones
        sub_doc.deliveries = [d for d in sub_doc.deliveries if d.status == "delivered"]

        # Compute new amounts
        new_amount_per_delivery = round(
            float(sub_doc.product_sale_price or 0) * new_quantity, 2
        )
        per_month = DELIVERIES_PER_MONTH[new_frequency]
        new_total_deliveries = per_month * new_duration_months
        new_total_amount = round(new_amount_per_delivery * new_total_deliveries, 2)

        # Snapshot updated address
        addr_doc = frappe.get_doc("Address", new_address_id)
        new_formatted = ", ".join(filter(None, [
            addr_doc.address_title, addr_doc.city, addr_doc.state, addr_doc.pincode
        ]))

        # Apply updates
        sub_doc.quantity = new_quantity
        sub_doc.frequency = new_frequency
        sub_doc.duration_months = new_duration_months
        sub_doc.start_date = new_start_date
        sub_doc.next_delivery_date = new_start_date
        sub_doc.amount_per_delivery = new_amount_per_delivery
        sub_doc.total_deliveries = new_total_deliveries
        sub_doc.total_amount = new_total_amount
        sub_doc.address_id = new_address_id
        sub_doc.address_formatted = new_formatted
        sub_doc.status = "active"

        # Regenerate delivery schedule from new start_date
        _generate_deliveries(
            sub_doc, new_start_date, new_quantity, new_frequency,
            new_duration_months, new_amount_per_delivery
        )

        sub_doc.save(ignore_permissions=True)
        frappe.db.commit()

        frappe.logger().info(
            f"update_subscription - Updated {subscription_id} for customer {customer_id}"
        )

        return {
            "status": "success",
            "data": _build_subscription_response(sub_doc, include_deliveries=True)
        }

    except Exception:
        frappe.log_error(frappe.get_traceback(), "update_subscription Error")
        return {"status": "error", "message": "Failed to update subscription. Please try again."}


# ---------------------------------------------------------------------------
# 5. PAUSE SUBSCRIPTION  (Phase 2)
# ---------------------------------------------------------------------------

@frappe.whitelist()
def pause_subscription(subscription_id, customer_id, resume_on=None):
    """
    POST /api/method/sindhiapp.subscription_api.pause_subscription

    Pauses an active subscription.
    Upcoming deliveries during the pause window are NOT cancelled — they remain
    as 'upcoming' and the cron will skip them while status == 'paused'.
    If resume_on is provided, it is stored for reference (auto-resume via daily cron).
    
    Supports both parent customers (CUST-xxx) and child customers (CHILD-xxx).
    """
    try:
        # --- Resolve child customer to parent ---
        resolved_customer_id, child_customer_id = _resolve_child_customer(customer_id)
        
        if not frappe.db.exists("Subscription Order", subscription_id):
            return {"status": "not_found", "message": "Subscription not found"}

        sub_doc = frappe.get_doc("Subscription Order", subscription_id)

        # Check ownership (child callers can only access their own subscription rows)
        if not _is_subscription_accessible(sub_doc, resolved_customer_id, child_customer_id):
            return {"status": "not_found", "message": "Subscription not found"}

        if sub_doc.status != "active":
            return {"status": "failed",
                    "message": "Only active subscriptions can be paused"}

        sub_doc.status = "paused"
        if resume_on:
            sub_doc.resume_on = _parse_date(resume_on)

        sub_doc.save(ignore_permissions=True)
        frappe.db.commit()

        return {
            "status": "success",
            "data": _build_subscription_response(sub_doc, include_deliveries=False)
        }

    except Exception:
        frappe.log_error(frappe.get_traceback(), "pause_subscription Error")
        return {"status": "error", "message": "Failed to pause subscription. Please try again."}


# ---------------------------------------------------------------------------
# 6. RESUME SUBSCRIPTION  (Phase 2)
# ---------------------------------------------------------------------------

@frappe.whitelist()
def resume_subscription(subscription_id, customer_id):
    """
    POST /api/method/sindhiapp.subscription_api.resume_subscription

    Resumes a paused subscription. Clears resume_on date.
    
    Supports both parent customers (CUST-xxx) and child customers (CHILD-xxx).
    """
    try:
        # --- Resolve child customer to parent ---
        resolved_customer_id, child_customer_id = _resolve_child_customer(customer_id)
        
        if not frappe.db.exists("Subscription Order", subscription_id):
            return {"status": "not_found", "message": "Subscription not found"}

        sub_doc = frappe.get_doc("Subscription Order", subscription_id)

        # Check ownership (child callers can only access their own subscription rows)
        if not _is_subscription_accessible(sub_doc, resolved_customer_id, child_customer_id):
            return {"status": "not_found", "message": "Subscription not found"}

        if sub_doc.status != "paused":
            return {"status": "failed",
                    "message": "Only paused subscriptions can be resumed"}

        sub_doc.status = "active"
        sub_doc.resume_on = None
        sub_doc.save(ignore_permissions=True)
        frappe.db.commit()

        return {
            "status": "success",
            "data": _build_subscription_response(sub_doc, include_deliveries=False)
        }

    except Exception:
        frappe.log_error(frappe.get_traceback(), "resume_subscription Error")
        return {"status": "error", "message": "Failed to resume subscription. Please try again."}


# ---------------------------------------------------------------------------
# CRON JOB — auto-create Orders 4 days before delivery date
# ---------------------------------------------------------------------------

def auto_sync_subscription_deliveries():
    """
    Scheduled: daily at 08:00 AM (Asia/Kolkata).
    Registered in hooks.py → scheduler_events.cron["0 8 * * *"].

    For every active subscription, finds delivery rows whose delivery_date
    is exactly 4 days from today and where order_id is still blank, then
    creates an Order document and links it back.

    Also handles auto-resume: if a paused subscription has resume_on <= today,
    flip it back to active so the cron can process its upcoming deliveries.
    """
    try:
        today = _today_kolkata()
        target_date = today + timedelta(days=4)

        frappe.logger().info(
            f"auto_sync_subscription_deliveries - Running for target date {target_date}"
        )

        # Auto-resume paused subscriptions whose resume_on date has arrived
        _auto_resume_subscriptions(today)

        # Find all active subscriptions (paused ones are intentionally skipped)
        active_subs = frappe.get_all(
            "Subscription Order",
            filters={"status": "active"},
            fields=["name"]
        )

        created_count = 0
        for row in active_subs:
            try:
                sub_doc = frappe.get_doc("Subscription Order", row.name)
                changed = False
                for d in sub_doc.deliveries:
                    if (d.status == "upcoming"
                            and today <= _parse_date(d.delivery_date) <= target_date
                            and not d.order_id):
                        order_name = _create_order_from_subscription(sub_doc, d)
                        if order_name:
                            d.order_id = order_name
                            changed = True
                            created_count += 1

                if changed:
                    _update_next_delivery_date(sub_doc)
                    sub_doc.save(ignore_permissions=True)

            except Exception as sub_err:
                frappe.log_error(
                    f"auto_sync_subscription_deliveries - Error processing sub {row.name}: {str(sub_err)}",
                    "Subscription Sync Error"
                )

        frappe.db.commit()
        frappe.logger().info(
            f"auto_sync_subscription_deliveries - Done. Created {created_count} orders for {target_date}"
        )

    except Exception:
        frappe.log_error(
            frappe.get_traceback(),
            "auto_sync_subscription_deliveries Fatal Error"
        )


def _auto_resume_subscriptions(today):
    """Flip paused subscriptions back to active if their resume_on date has arrived."""
    to_resume = frappe.get_all(
        "Subscription Order",
        filters={"status": "paused", "resume_on": ["<=", today]},
        fields=["name"]
    )
    for row in to_resume:
        frappe.db.set_value("Subscription Order", row.name, {
            "status": "active",
            "resume_on": None
        })
        frappe.logger().info(
            f"_auto_resume_subscriptions - Auto-resumed subscription {row.name}"
        )
    if to_resume:
        frappe.db.commit()


def _create_order_from_subscription(sub_doc, delivery_row):
    """
    Create a single Order document from a Subscription Order delivery slot.
    Mirrors the COD path in custom_api.create_order().
    Returns the new Order name on success, None on failure.
    
    Handles child customers: If subscription has child_customer_id set, populates
    both customer_id (parent) and child_customer_id (child) on the Order, and
    uses child's name/mobile for order details.
    """
    try:
        addr = frappe.get_doc("Address", sub_doc.address_id)
        product = frappe.get_doc("Product Master", sub_doc.product_id)

        sub_label = (
            f"{sub_doc.duration_months} Months · "
            f"{FREQ_LABEL.get(sub_doc.frequency, sub_doc.frequency)}"
        )

        # delivery_index = (number of delivered deliveries so far) + 1
        delivered_count = sum(1 for d in sub_doc.deliveries if d.status == "delivered")
        delivery_index = delivered_count + 1

        # --- Resolve customer name and mobile ---
        # If this is a child customer subscription, use child's details
        child_customer_id = getattr(sub_doc, 'child_customer_id', None) or ""
        
        if child_customer_id and str(child_customer_id).upper().startswith('CHILD-'):
            # Get child customer details
            child_doc = frappe.db.get_value(
                'Child Customer', child_customer_id,
                ['first_name', 'last_name', 'phone_number'],
                as_dict=True
            )
            if child_doc:
                customer_name = ((child_doc.get('first_name') or '') + ' ' + (child_doc.get('last_name') or '')).strip()
                customer_mobile = child_doc.get('phone_number') or ""
            else:
                # Fallback to parent if child not found
                customer_name = (
                    frappe.db.get_value("Customer", sub_doc.customer_id, "full_name")
                    or ""
                )
                customer_mobile = (
                    frappe.db.get_value("Customer", sub_doc.customer_id, "mobile_number")
                    or ""
                )
        else:
            # Use parent customer details
            customer_name = (
                frappe.db.get_value("Customer", sub_doc.customer_id, "full_name")
                or ""
            )
            customer_mobile = (
                frappe.db.get_value("Customer", sub_doc.customer_id, "mobile_number")
                or ""
            )

        new_order = frappe.new_doc("Order")
        new_order.customer_id = sub_doc.customer_id  # Always use parent CUST-xxx
        new_order.customer_name = customer_name
        new_order.customer_mobno = customer_mobile
        new_order.order_date = str(delivery_row.delivery_date)
        new_order.address = sub_doc.address_id
        new_order.types = addr.address_type or ""
        new_order.address_title = addr.address_title or ""
        new_order.address_line1 = addr.address_title or ""
        new_order.address_line2 = getattr(addr, "address_line2", "") or ""
        new_order.flat_number = getattr(addr, "flat_number", "") or ""
        new_order.lane_number = getattr(addr, "lane_number", "") or ""
        new_order.city = addr.city or ""
        new_order.pincode = addr.pincode or ""
        new_order.state = addr.state or ""
        new_order.payment_mode = "Cash On Delivery"
        new_order.total_mrp = round(float(product.mrp_price or 0) * sub_doc.quantity)
        new_order.total_saving = 0
        new_order.discounted_amount = 0
        new_order.delivery_charges = 0
        new_order.total_gst_applied = 0
        new_order.total_amount_payable = round(sub_doc.amount_per_delivery or 0)
        new_order.delivery_date = str(delivery_row.delivery_date)
        new_order.delivery_time = "10:00 AM To 05:00 PM"
        new_order.delivery_type = "Standard"
        new_order.order_type = "Normal"

        # Add the product as an order item
        new_child = frappe.new_doc("Order Item")
        new_child.update({
            "product_id": sub_doc.product_id,
            "product_quantity": sub_doc.quantity,
            "product_name": sub_doc.product_name or "",
            "product_mrp": product.mrp_price or 0,
            "product_sale_price": sub_doc.product_sale_price or 0,
            "product_image": sub_doc.product_image or "",
            "unit_master": getattr(product, "unit_master", "") or "",
            "packing_unit_master": getattr(product, "packing_unit_master", "") or "",
            "loose_medicine": 0,
        })
        new_order.append("item", new_child)

        new_order.insert(ignore_permissions=True)
        frappe.db.commit()

        # COD → immediately set to Order Placed (same as create_order flow)
        try:
            frappe.db.set_value("Order", new_order.name, "workflow_state", "Order Placed")
        except Exception as wf_err:
            frappe.log_error(
                f"_create_order_from_subscription - workflow_state set failed for "
                f"{new_order.name}: {wf_err}",
                "Subscription Order workflow_state Error"
            )

        # Stamp subscription tracking fields (requires migration patch to have run)
        try:
            frappe.db.set_value("Order", new_order.name, {
                "subscription_id": sub_doc.name,
                "subscription_label": sub_label,
                "subscription_delivery_id": delivery_row.name,
            })
        except Exception as stamp_err:
            frappe.log_error(
                f"_create_order_from_subscription - subscription column stamp failed for "
                f"{new_order.name} (run bench migrate to add columns): {stamp_err}",
                "Subscription Order Stamp Error"
            )
            # Do NOT return None — order was created successfully, only linking columns failed

        # Stamp child_customer_id if this is a child customer subscription
        if child_customer_id:
            try:
                frappe.db.set_value("Order", new_order.name, "child_customer_id", child_customer_id)
                frappe.db.commit()
            except Exception as child_err:
                frappe.log_error(
                    f"_create_order_from_subscription - child_customer_id stamp failed for "
                    f"{new_order.name}: {child_err}",
                    "Subscription Order Child Customer Error"
                )

        frappe.logger().info(
            f"_create_order_from_subscription - Created Order {new_order.name} "
            f"for sub {sub_doc.name} delivery {delivery_row.name} "
            f"(delivery #{delivery_index})"
            f"{' [child: ' + child_customer_id + ']' if child_customer_id else ''}"
        )
        return new_order.name

    except Exception:
        frappe.log_error(
            frappe.get_traceback(),
            f"_create_order_from_subscription Error — sub {sub_doc.name}"
        )
        return None


# ---------------------------------------------------------------------------
# ORDER EVENT HOOK — called from custom_doc_events.order_event_stage()
# ---------------------------------------------------------------------------

def sync_subscription_delivery_on_order_update(order_doc, new_state):
    """
    Called by custom_doc_events.order_event_stage() on every Order on_update.
    No-op if the order is not linked to a subscription.

    Delivered  → marks the matching Subscription Delivery row as 'delivered'
    Cancelled  → marks the matching Subscription Delivery row as 'cancelled'
    """
    # Fast exit — most orders have no subscription
    subscription_id = frappe.db.get_value("Order", order_doc.name, "subscription_id")
    if not subscription_id:
        return

    delivery_id = frappe.db.get_value("Order", order_doc.name, "subscription_delivery_id")
    if not delivery_id:
        return

    if new_state not in ("Delivered", "Cancelled"):
        return

    try:
        sub_doc = frappe.get_doc("Subscription Order", subscription_id)
        for d in sub_doc.deliveries:
            if d.name == delivery_id:
                if new_state == "Delivered":
                    d.status = "delivered"
                elif new_state == "Cancelled":
                    d.status = "cancelled"
                break

        _update_next_delivery_date(sub_doc)
        sub_doc.save(ignore_permissions=True)
        # Caller (order_event_stage) will commit

        frappe.logger().info(
            f"sync_subscription_delivery_on_order_update - "
            f"Delivery {delivery_id} marked '{new_state.lower()}' "
            f"(Order {order_doc.name}, Sub {subscription_id})"
        )

    except Exception:
        frappe.log_error(
            frappe.get_traceback(),
            f"sync_subscription_delivery_on_order_update Error — "
            f"Order {order_doc.name}"
        )


# ---------------------------------------------------------------------------
# HELPER — get_subscription_block_for_order (used by api.py get_oreder_details_api)
# ---------------------------------------------------------------------------

def get_subscription_block_for_order(order_name):
    """
    Returns the subscription metadata block for an order, or None if the
    order was not generated by a subscription.

    Used by api.get_oreder_details_api to append the 'subscription' key to
    the Order Details response (API #8 in the spec).
    """
    try:
        row = frappe.db.get_value(
            "Order",
            order_name,
            ["subscription_id", "subscription_label", "subscription_delivery_id"],
            as_dict=True
        )
        if not row or not row.get("subscription_id"):
            return None

        sub_id = row["subscription_id"]
        delivery_id = row["subscription_delivery_id"]

        sub = frappe.db.get_value(
            "Subscription Order",
            sub_id,
            ["frequency", "duration_months", "total_deliveries"],
            as_dict=True
        )
        if not sub:
            return None

        # Compute 1-based delivery_index from delivered count
        delivered_count = frappe.db.count(
            "Subscription Delivery",
            {"parent": sub_id, "status": "delivered"}
        )
        delivery_index = delivered_count  # current order is being delivered, so count = index

        return {
            "subscription_id": sub_id,
            "subscription_label": row.get("subscription_label") or "",
            "frequency": sub.get("frequency") or "",
            "duration_months": sub.get("duration_months") or 0,
            "delivery_index": delivery_index or 1,
            "total_deliveries": sub.get("total_deliveries") or 0,
        }

    except Exception:
        frappe.log_error(
            frappe.get_traceback(),
            f"get_subscription_block_for_order Error — Order {order_name}"
        )
        return None
