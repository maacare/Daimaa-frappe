"""
Rider app: delivered order history.

Read-only. Reads `tabDelivery_History` (rows are marked 'Delivered' by
rider_order_assignment.complete_order) and joins `tabOrder` for order details.
"""

from datetime import datetime

import frappe
from frappe.utils import cint, flt

from sindhiapp.rider.multi_order import _items_by_order
from sindhiapp.utils.api_response import api_response

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 50


def _parse_positive_int(value, default):
    """default when empty, None when the value is not a whole number above 0."""
    if value in (None, ""):
        return default
    try:
        number = int(str(value).strip())
    except ValueError:
        return None
    return number if number > 0 else None


def _parse_date(value):
    """date for a 'YYYY-MM-DD' string, None when empty. Raises ValueError otherwise."""
    if value in (None, ""):
        return None
    return datetime.strptime(str(value).strip(), "%Y-%m-%d").date()


@frappe.whitelist(allow_guest=False)
def get_rider_order_history(rider_id=None, from_date=None, to_date=None, page=1, page_size=DEFAULT_PAGE_SIZE):
    """
    Delivered orders of a rider, newest first.

    GET/POST /api/method/sindhiapp.rider.order_history_api.get_rider_order_history

    Args:
        rider_id: Rider ID (required)
        from_date: 'YYYY-MM-DD', inclusive (optional)
        to_date: 'YYYY-MM-DD', inclusive (optional)
        page: starts at 1
        page_size: default 20, values above 50 are reduced to 50
    """
    try:
        if not rider_id:
            return api_response(False, "rider_id is required", [], "MISSING_RIDER_ID", 400)

        page = _parse_positive_int(page, 1)
        page_size = _parse_positive_int(page_size, DEFAULT_PAGE_SIZE)
        if page is None or page_size is None:
            return api_response(
                False, "page and page_size must be whole numbers above 0", [], "INVALID_PAGINATION", 400
            )
        page_size = min(page_size, MAX_PAGE_SIZE)

        try:
            start = _parse_date(from_date)
            end = _parse_date(to_date)
        except ValueError:
            return api_response(False, "Dates must be in YYYY-MM-DD format", [], "INVALID_DATE", 400)
        if start and end and start > end:
            return api_response(False, "from_date cannot be after to_date", [], "INVALID_DATE_RANGE", 400)

        if not frappe.db.exists("Rider", rider_id):
            return api_response(False, "Rider not found", [], "RIDER_NOT_FOUND", 404)

        # Only these fixed strings go into the SQL text; all values are parameters.
        conditions = ["dh.rider_id = %(rider_id)s", "dh.status = 'Delivered'"]
        values = {"rider_id": rider_id}
        # date_time_delivery is the column the weekly earnings API filters on
        if start:
            conditions.append("DATE(dh.date_time_delivery) >= %(from_date)s")
            values["from_date"] = str(start)
        if end:
            conditions.append("DATE(dh.date_time_delivery) <= %(to_date)s")
            values["to_date"] = str(end)
        where = " AND ".join(conditions)

        total_records = cint(frappe.db.sql(
            f"SELECT COUNT(DISTINCT dh.order_id) FROM `tabDelivery_History` dh WHERE {where}",
            values,
        )[0][0])

        values.update({"limit": page_size, "offset": (page - 1) * page_size})

        # Grouped by order: an order with more than one history row is listed once
        rows = frappe.db.sql(
            f"""
            SELECT
                dh.order_id,
                MAX(COALESCE(dh.completed_at, dh.date_time_delivery)) AS delivered_at,
                MAX(dh.delivery_location)       AS delivery_address,
                MAX(dh.actual_forward_distance) AS distance_km,
                MAX(dh.actual_forward_time)     AS delivery_time_minutes,
                MAX(dh.order_value)             AS history_order_value,
                MAX(o.customer_name)            AS customer_name,
                MAX(o.total_amount_payable)     AS total_amount,
                MAX(o.payment_mode)             AS payment_mode,
                MAX(o.payment_status)           AS payment_status
            FROM `tabDelivery_History` dh
            LEFT JOIN `tabOrder` o ON o.name = dh.order_id
            WHERE {where}
            GROUP BY dh.order_id
            ORDER BY delivered_at DESC, dh.order_id DESC
            LIMIT %(limit)s OFFSET %(offset)s
            """,
            values,
            as_dict=True,
        )

        items_by_order = _items_by_order([r["order_id"] for r in rows]) if rows else {}

        orders = []
        for r in rows:
            items = items_by_order.get(r["order_id"], [])
            amount = r["total_amount"] if r["total_amount"] is not None else r["history_order_value"]
            # No customer phone number or delivery OTP in history
            orders.append({
                "order_id": r["order_id"],
                "delivered_at": str(r["delivered_at"] or ""),
                "customer_name": r["customer_name"] or "",
                "delivery_address": r["delivery_address"] or "",
                "distance_km": flt(r["distance_km"], 3),
                "delivery_time_minutes": cint(r["delivery_time_minutes"]),
                "total_amount": flt(amount, 2),
                "payment_mode": r["payment_mode"] or "",
                "payment_status": r["payment_status"] or "",
                "item_count": len(items),
                "items": items,
            })

        return api_response(
            True,
            f"{total_records} delivered order(s)",
            {
                "rider_id": rider_id,
                "page": page,
                "page_size": page_size,
                "total_records": total_records,
                "has_more": page * page_size < total_records,
                "orders": orders,
            },
        )
    except Exception:
        try:
            frappe.log_error(message=frappe.get_traceback(), title="Get Rider Order History Error")
        except Exception:
            pass
        return api_response(False, "Could not fetch order history", [], "SERVER_ERROR", 500)
