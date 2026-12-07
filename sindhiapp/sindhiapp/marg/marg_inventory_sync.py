"""
Marg ↔ Frappe inventory synchronisation.

Two responsibilities:
  1. Cron (every 10 min): poll LiveOrderDispatchStatus2017 to reconcile
     Marg-side dispatch/delivery with Frappe Order workflow states.

  2. Inventory adjustment on order completion/cancellation:
     - Called from hooks.py via doc_workflow_action on Order.
     - Delivered  → deduct stock in Frappe (Marg handles its own side).
     - Cancelled  → no stock change (Marg holds stock).

Hook registration (hooks.py):
    scheduler_events["cron"]["*/10 * * * *"] →
        "sindhiapp.marg.marg_inventory_sync.check_dispatch_status"
"""

import frappe
from frappe.utils import now_datetime
from frappe.model.workflow import apply_workflow
from sindhiapp.marg.marg_client import call_dispatch_status, get_marg_settings


# ---------------------------------------------------------------------------
# Dispatch status poll
# ---------------------------------------------------------------------------

MARG_DISPATCH_STATUS_MAP = {
    # Map Marg status strings → Frappe workflow state (best-effort)
    "Dispatched": "Order Dispatched",
    "Delivered":  "Delivered",
    "Cancelled":  "Cancelled",
    "Pending":    None,   # No state change
    "Processing": None,
}


def check_dispatch_status():
    """
    Cron handler: poll Marg for dispatch updates and align Frappe Order states.
    Only processes Orders that have a marg_order_id and are not yet Delivered/Cancelled.
    """
    try:
        cfg = get_marg_settings()
    except Exception:
        return  # Not configured

    last_sync = cfg.get("last_dispatch_sync") or ""
    index = 0

    while True:
        records = call_dispatch_status(datetime_str=last_sync, index=index)
        if not records:
            break

        for record in records:
            try:
                _reconcile_dispatch_record(record)
            except Exception as e:
                frappe.log_error(
                    f"Dispatch reconcile error for record {record}: {e}",
                    "Marg Inventory Sync",
                )

        if len(records) < 100:
            break
        index += 1

    try:
        frappe.db.set_value("Marg Settings", "Marg Settings", "last_dispatch_sync", str(now_datetime()))
        frappe.db.commit()
    except Exception as e:
        frappe.log_error(f"Could not update last_dispatch_sync: {e}", "Marg Inventory Sync")


def _reconcile_dispatch_record(record: dict):
    """
    Map a single Marg dispatch record back to a Frappe Order.
    Uses marg_order_id as the link key.
    """
    marg_ref = (
        record.get("OrderID")
        or record.get("order_id")
        or record.get("OrderNo")
        or record.get("order_no")
    )
    if not marg_ref:
        return

    # Find the matching Frappe Order
    order_name = frappe.db.get_value("Order", {"marg_order_id": str(marg_ref)}, "name")
    if not order_name:
        return

    order = frappe.get_doc("Order", order_name)
    current_state = order.workflow_state or ""

    # Skip already-terminal states
    if current_state in ("Delivered", "Cancelled", "Order Returned"):
        return

    marg_status = str(record.get("Status") or record.get("DispatchStatus") or "").strip()
    target_state = MARG_DISPATCH_STATUS_MAP.get(marg_status)

    if target_state and target_state != current_state:
        frappe.logger("marg").info(
            f"Marg dispatch update: Order {order_name} → {target_state} (Marg: {marg_status})"
        )

        # Always record the raw Marg status string for audit trail
        frappe.db.set_value("Order", order_name, "marg_dispatch_status", marg_status)
        frappe.db.commit()

        # Apply the Frappe workflow transition so all existing hooks fire correctly:
        # - on_update → handle_order_inventory_on_workflow (stock deduction on Delivered)
        # - other doc_events (rider assignment, prescription sync, etc.)
        try:
            # Reload doc so it picks up the marg_dispatch_status write above
            order.reload()
            apply_workflow(order, target_state)
            frappe.logger("marg").info(
                f"Workflow applied: Order {order_name} transitioned to '{target_state}'"
            )
        except frappe.exceptions.WorkflowTransitionError as e:
            # The transition may not be valid from the current state in this workflow
            # (e.g. cannot go directly Pending → Delivered). Log and skip.
            frappe.log_error(
                f"Workflow transition blocked for Order {order_name} "
                f"({current_state} → {target_state}): {e}",
                "Marg Inventory Sync"
            )
        except Exception as e:
            frappe.log_error(
                f"Unexpected error applying workflow for Order {order_name}: {e}",
                "Marg Inventory Sync"
            )


# ---------------------------------------------------------------------------
# Inventory adjustment on order delivery / cancellation
# ---------------------------------------------------------------------------

def handle_order_inventory_on_workflow(doc, method=None):
    """
    doc_events handler for Order on_update.
    Deducts Frappe stock when an order reaches 'Delivered'.
    No action on 'Cancelled' (stock stays intact).
    Never touches out_of_stock — that flag is manual-only.

    Only runs if the order was pushed to Marg (has marg_order_id).
    """
    new_state = doc.workflow_state or ""

    if new_state == "Delivered":
        _deduct_frappe_stock(doc)
    elif new_state == "Cancelled":
        # Stock stays intact in both Frappe and Marg on cancellation.
        # If the order was already pushed to Marg, log it so the store team
        # can cancel it manually in Marg (no cancel API available in InsertOrderDetailB2C).
        marg_ref = doc.get("marg_order_id")
        if marg_ref:
            frappe.logger("marg").warning(
                f"Order {doc.name} cancelled in Frappe — Marg order {marg_ref} "
                f"may still be active in Marg. Please cancel manually in Marg."
            )
            frappe.db.set_value("Order", doc.name, "marg_dispatch_status", "Cancelled-Frappe")
            frappe.db.commit()


def _deduct_frappe_stock(order_doc):
    """
    Reduce marg_stock_qty on each Product Master item in the order.
    This mirrors what Marg does on its side.

    out_of_stock is a manual-only flag and is NEVER changed here, regardless
    of how low marg_stock_qty drops.

    Accepts a Frappe Document object OR a plain dict with a 'name' key.
    """
    # Support both Frappe doc objects and plain dicts (e.g. bench execute tests)
    if isinstance(order_doc, dict):
        order_doc = frappe._dict(order_doc)

    order_items = frappe.db.get_list(
        "Order Item",
        filters={"parent": order_doc.name},
        fields=["product_id", "product_quantity"],
    )

    for item in order_items:
        product_name = item["product_id"]
        qty_sold = float(item["product_quantity"] or 0)
        if not qty_sold:
            continue

        current_qty = frappe.db.get_value("Product Master", product_name, "marg_stock_qty") or 0
        new_qty = max(float(current_qty) - qty_sold, 0)

        frappe.db.set_value(
            "Product Master",
            product_name,
            {
                "marg_stock_qty": new_qty,
                "marg_last_synced": now_datetime(),
            },
        )

    frappe.db.commit()
    frappe.logger("marg").info(
        f"Frappe stock deducted for Order {order_doc.name} ({len(order_items)} items)"
    )


# ---------------------------------------------------------------------------
# Manual helpers (callable from bench or Frappe desk)
# ---------------------------------------------------------------------------

@frappe.whitelist()
def manual_check_dispatch():
    """
    Force an immediate dispatch status poll.
    bench execute sindhiapp.marg.marg_inventory_sync.manual_check_dispatch
    """
    try:
        frappe.db.set_value("Marg Settings", "Marg Settings", "last_dispatch_sync", "")
        frappe.db.commit()
        check_dispatch_status()
        return {"status": "success"}
    except Exception as e:
        frappe.log_error(str(e), "Manual Dispatch Check")
        return {"status": "error", "message": str(e)}
