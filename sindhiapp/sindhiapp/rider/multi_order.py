"""
Multi-order support for riders.

Helpers shared by rider_order_assignment.py and qr_attendance_api.py:

  * settings           - qr_required / max_orders_per_rider / max_cash_per_rider
                         (stored on the "QR Settings" single doctype)
  * eligibility        - toggle ON, account status, at-store, order cap, cash cap
  * rider_workflow     - derived from the rider's open orders (no longer a single
                         value that each order overwrites)
  * accept locks       - serialise concurrent accepts for the same order / rider
  * route              - ordered stop list for a rider's open orders
                         (urgent first, then slot end, then nearest)
  * re-alert           - give "Rider Not Assigned" orders another round

Nothing here changes a DocType schema except the three settings fields on
"QR Settings" (see qr_settings.json).
"""

import json
import re
from datetime import datetime, time as dtime

import frappe
from frappe.utils import getdate, now_datetime

from sindhiapp.utils.api_response import api_response


# Order states in which an order counts against a rider's cap
OPEN_STATES = ("Rider Assigned", "Out For Delivery", "Awaiting customer")

# rider_workflow values from which a rider may still receive / accept orders
# (None / "" = rider never went through the old QR flow)
AVAILABLE_WORKFLOWS = (None, "", "Awaiting New Order", "Rider Assigned")

# Rider.status values that may never take orders (same list verify_rider_qr blocks)
BLOCKED_STATUSES = ("Inactive", "Suspended", "Onboarding Pending")

URGENT_DELIVERY_TIME = "30 Min Delivery"

DEFAULT_MAX_ORDERS = 20
DEFAULT_MAX_CASH = 60000.0


# =====================================================
# SETTINGS
# =====================================================

def _single(field, default):
    try:
        val = frappe.db.get_single_value("QR Settings", field)
    except Exception:
        val = None
    return default if val in (None, "") else val


def get_rider_delivery_settings():
    """
    Returns a _dict:
        qr_required : 0/1  - 1 = rider must scan the QR before going online
        max_orders  : int  - max simultaneous open orders per rider
        max_cash    : float- max cash (collected-not-submitted + open COD) per rider;
                             0 disables the cash check
    """
    try:
        max_orders = int(_single("max_orders_per_rider", DEFAULT_MAX_ORDERS) or DEFAULT_MAX_ORDERS)
    except Exception:
        max_orders = DEFAULT_MAX_ORDERS
    try:
        max_cash = float(_single("max_cash_per_rider", DEFAULT_MAX_CASH) or 0)
    except Exception:
        max_cash = DEFAULT_MAX_CASH
    try:
        qr_required = 1 if int(_single("qr_required", 0) or 0) else 0
    except Exception:
        qr_required = 0

    return frappe._dict(
        qr_required=qr_required,
        max_orders=max(1, max_orders),
        max_cash=max(0.0, max_cash),
    )


# =====================================================
# OPEN ORDERS / WORKFLOW
# =====================================================

def count_open_orders(rider_id):
    return frappe.db.count(
        "Order",
        {"assigned_rider": rider_id, "workflow_state": ["in", list(OPEN_STATES)]},
    )


def get_open_order_names(rider_id):
    return frappe.get_all(
        "Order",
        filters={"assigned_rider": rider_id, "workflow_state": ["in", list(OPEN_STATES)]},
        pluck="name",
    )


def derive_rider_workflow(rider_id):
    """Workflow for display/gating, derived from the rider's open orders. None if no open orders."""
    states = set(
        frappe.get_all(
            "Order",
            filters={"assigned_rider": rider_id, "workflow_state": ["in", list(OPEN_STATES)]},
            pluck="workflow_state",
        )
    )
    if "Awaiting customer" in states:
        return "Awaiting customer"
    if "Out For Delivery" in states:
        return "Out For Delivery"
    if "Rider Assigned" in states:
        return "Rider Assigned"
    return None


def sync_rider_workflow(rider_id, fallback=None):
    """
    Replacement for _update_rider_workflow in multi-order flows.

    If the rider still has open orders, rider_workflow is derived from them.
    Otherwise it is set to `fallback` (e.g. "Delivered", "Return to Store").
    Returns the value written (or None if nothing was written).
    """
    try:
        if not rider_id or not frappe.db.exists("Rider", rider_id):
            return None
        wf = derive_rider_workflow(rider_id) or fallback
        if wf:
            frappe.db.set_value("Rider", rider_id, "rider_workflow", wf, update_modified=False)
            frappe.db.commit()
        return wf
    except Exception as e:
        try:
            frappe.log_error(message=str(e), title="Sync Rider Workflow Error")
        except Exception:
            pass
        return None


# =====================================================
# CASH
# =====================================================

def order_cod_amount(order):
    """Cash the rider still has to collect for this order (0 for prepaid / already collected)."""
    try:
        if (order.get("payment_mode") == "Cash On Delivery"
                and order.get("payment_status") != "Cash Collected"):
            return float(order.get("total_amount_payable") or 0)
    except Exception:
        pass
    return 0.0


def get_rider_cash_exposure(rider_id):
    """
    Cash the rider is (or is about to be) responsible for:
      collected-but-not-submitted  +  COD still to collect on open orders
    """
    collected = frappe.db.sql(
        """SELECT COALESCE(SUM(total_amount_payable), 0) FROM `tabOrder`
           WHERE assigned_rider = %s AND payment_status = 'Cash Collected'""",
        (rider_id,),
    )[0][0]

    submitted = frappe.db.sql(
        """SELECT COALESCE(SUM(amount_submitted), 0) FROM `tabRider Cash Submission`
           WHERE rider_id = %s""",
        (rider_id,),
    )[0][0]

    placeholders = ", ".join(["%s"] * len(OPEN_STATES))
    pending_cod = frappe.db.sql(
        f"""SELECT COALESCE(SUM(total_amount_payable), 0) FROM `tabOrder`
            WHERE assigned_rider = %s
              AND workflow_state IN ({placeholders})
              AND payment_mode = 'Cash On Delivery'
              AND (payment_status IS NULL OR payment_status != 'Cash Collected')""",
        (rider_id, *OPEN_STATES),
    )[0][0]

    held = max(0.0, float(collected or 0) - float(submitted or 0))
    return held + float(pending_cod or 0)


# =====================================================
# ELIGIBILITY
# =====================================================

def check_rider_eligibility(rider_id, order=None, rider=None):
    """
    Can this rider be alerted for / accept `order` right now?
    Returns (ok: bool, error_code: str|None, message: str|None)

    `rider` may be a dict/row with status, is_active, rider_workflow to avoid a query.
    """
    r = rider
    if not r or "is_active" not in r:
        r = frappe.db.get_value(
            "Rider", rider_id, ["name", "status", "is_active", "rider_workflow"], as_dict=True
        )
    if not r:
        return False, "RIDER_NOT_FOUND", "Rider not found"

    if r.get("status") in BLOCKED_STATUSES:
        return False, "RIDER_NOT_ACTIVE", "Your account is not active. Please contact admin."

    if not int(r.get("is_active") or 0):
        return False, "RIDER_TOGGLE_OFF", "Turn on your availability toggle to accept orders."

    if r.get("rider_workflow") not in AVAILABLE_WORKFLOWS:
        return (
            False,
            "RIDER_NOT_AT_STORE",
            "Finish your current delivery trip and return to the store before accepting new orders.",
        )

    s = get_rider_delivery_settings()

    if count_open_orders(rider_id) >= s.max_orders:
        return (
            False,
            "ORDER_LIMIT_REACHED",
            f"You already have the maximum of {s.max_orders} orders.",
        )

    if s.max_cash > 0 and order is not None:
        cod = order_cod_amount(order)
        if cod > 0 and get_rider_cash_exposure(rider_id) + cod > s.max_cash:
            return (
                False,
                "CASH_LIMIT_REACHED",
                f"Cash limit of Rs {s.max_cash:,.0f} reached. Submit cash before accepting more COD orders.",
            )

    return True, None, None


def get_eligible_riders(order, rider_id=None, name_like=None):
    """
    Riders that should receive the alert for `order`:
      toggle ON, account OK, FCM token set, at store, below order cap, below cash cap.
    With qr_required=1, the rider must also be is_online (QR scanned).
    """
    s = get_rider_delivery_settings()

    filters = [
        ["Rider", "is_active", "=", 1],
        ["Rider", "fcm_token", "is", "set"],
        ["Rider", "fcm_token", "!=", ""],
    ]
    if s.qr_required:
        filters.append(["Rider", "is_online", "=", 1])
    if rider_id:
        filters.append(["Rider", "name", "=", rider_id])
    if name_like:
        filters.append(["Rider", "first_name", "like", f"%{name_like}%"])

    rows = frappe.db.get_list(
        "Rider",
        filters=filters,
        fields=[
            "name", "fcm_token", "first_name", "last_name", "mobile_number",
            "status", "is_active", "rider_workflow",
        ],
        ignore_permissions=True,
    )

    eligible = []
    for row in rows:
        ok, _code, _msg = check_rider_eligibility(row["name"], order, rider=row)
        if ok:
            eligible.append(row)
    return eligible


# =====================================================
# ACCEPT LOCKS
# =====================================================

def _lock_name(prefix, key):
    return f"{prefix}:{key}"[:64]


def acquire_accept_locks(order_id, rider_id, timeout=10):
    """
    Take session-level DB locks on the order and the rider so two taps can neither
    assign the same order twice nor push one rider past the cap.

    Commits afterwards so the next reads see the latest committed data
    (InnoDB REPEATABLE READ would otherwise reuse an older snapshot).
    Returns a list of lock names to pass to release_accept_locks, or None on failure.
    """
    got = []
    for name in (_lock_name("oa", order_id), _lock_name("ra", rider_id)):
        res = frappe.db.sql("SELECT GET_LOCK(%s, %s)", (name, timeout))
        if res and res[0][0] == 1:
            got.append(name)
        else:
            release_accept_locks(got)
            return None
    frappe.db.commit()
    return got


def release_accept_locks(names):
    if not names:
        return
    for name in names:
        try:
            frappe.db.sql("SELECT RELEASE_LOCK(%s)", (name,))
        except Exception:
            pass


# =====================================================
# SLOT PARSING
# =====================================================

_AMPM_RE = re.compile(r"(\d{1,2})(?::(\d{2}))?\s*(AM|PM)", re.I)
_24H_RE = re.compile(r"(\d{1,2}):(\d{2})")


def parse_slot_end(delivery_date, delivery_time):
    """Best-effort end datetime of a slot label like '10:00 AM To 05:00 PM'. None if unknown."""
    if not delivery_time or delivery_time == URGENT_DELIVERY_TIME:
        return None
    try:
        hh = mm = None
        matches = _AMPM_RE.findall(delivery_time)
        if matches:
            h, m, ap = matches[-1]
            hh = int(h) % 12 + (12 if ap.upper() == "PM" else 0)
            mm = int(m or 0)
        else:
            matches = _24H_RE.findall(delivery_time)
            if matches:
                hh, mm = int(matches[-1][0]), int(matches[-1][1])
        if hh is None or hh > 23 or mm > 59:
            return None
        day = getdate(delivery_date) if delivery_date else getdate()
        return datetime.combine(day, dtime(hh, mm))
    except Exception:
        return None


# =====================================================
# ROUTE
# =====================================================

def _items_by_order(order_ids):
    """{order_id: [{product_id, product_name, quantity}]} using a single query."""
    rows = frappe.get_all(
        "Order Item",
        filters={"parent": ["in", order_ids], "parenttype": "Order"},
        fields=["parent", "product_id", "product_name", "product_quantity"],
        order_by="parent asc, idx asc",
        limit_page_length=0,
    )
    result = {}
    for row in rows:
        result.setdefault(row.parent, []).append({
            "product_id": row.product_id,
            "product_name": row.product_name or "",
            "quantity": row.product_quantity,
        })
    return result


def _redis():
    import redis as _r
    return _r.Redis.from_url(frappe.conf.get("redis_cache") or "redis://localhost:6379")


def _drop_coords(order):
    """(lat, lng) for the order's drop address, cached 12h so we don't geocode on every call."""
    key = f"order_drop_coords:{order.name}"
    try:
        raw = _redis().get(key)
        if raw:
            d = json.loads(raw)
            return d.get("lat"), d.get("lng")
    except Exception:
        pass

    try:
        from sindhiapp.rider.rider_order_assignment import get_order_delivery_coordinates
        res = get_order_delivery_coordinates(order.name, order)
        if res.get("status") and res.get("lat") and res.get("lng"):
            lat, lng = float(res["lat"]), float(res["lng"])
            try:
                _redis().setex(key, 43200, json.dumps({"lat": lat, "lng": lng}))
            except Exception:
                pass
            return lat, lng
    except Exception:
        pass
    return None, None


def build_route(rider_id):
    """
    Ordered list of the rider's open orders.

    Priority: order whose customer the rider is already waiting for, then urgent
    orders, then by slot end (earliest first). Within the same priority/slot the
    nearest next stop is chosen (haversine, no Google calls).
    """
    from sindhiapp.rider.rider_order_assignment import (
        build_order_delivery_address,
        get_rider_live_or_cached_location,
        haversine_km,
    )

    names = get_open_order_names(rider_id)
    if not names:
        return []

    now = now_datetime()
    items_by_order = _items_by_order(names)
    stops = []
    for name in names:
        order = frappe.get_doc("Order", name)
        lat, lng = _drop_coords(order)
        is_urgent = order.delivery_time == URGENT_DELIVERY_TIME
        slot_end = parse_slot_end(order.delivery_date, order.delivery_time)
        try:
            address = build_order_delivery_address(order).get("address_string", "")
        except Exception:
            address = ""
        items = items_by_order.get(name, [])
        stops.append({
            "order": order,
            "order_id": name,
            "workflow_state": order.workflow_state,
            "picked_up": order.workflow_state in ("Out For Delivery", "Awaiting customer"),
            "is_urgent": 1 if is_urgent else 0,
            "delivery_date": str(order.delivery_date or ""),
            "delivery_time": order.delivery_time or "",
            "slot_end": str(slot_end) if slot_end else "",
            "is_overdue": bool(slot_end and now > slot_end),
            "customer_name": order.customer_name or "",
            "customer_mobile": order.customer_mob_no or "",
            "delivery_address": address,
            "drop_lat": lat,
            "drop_lng": lng,
            "payment_mode": order.payment_mode or "",
            "payment_status": order.payment_status or "",
            "amount_to_collect": order_cod_amount(order),
            "item_count": len(items),
            "items": items,
            "_slot_end": slot_end,
        })

    cur = None
    try:
        loc = get_rider_live_or_cached_location(rider_id)
        if loc and loc.get("lat") and loc.get("lng"):
            cur = (float(loc["lat"]), float(loc["lng"]))
    except Exception:
        cur = None

    far = 1e9
    far_dt = datetime.max

    def _rank(s):
        if s["workflow_state"] == "Awaiting customer":
            return 0
        return 1 if s["is_urgent"] else 2

    ordered = []
    remaining = list(stops)
    while remaining:
        def _key(s):
            dist = far
            if cur and s["drop_lat"] is not None and s["drop_lng"] is not None:
                dist = haversine_km(cur[0], cur[1], s["drop_lat"], s["drop_lng"])
            return (_rank(s), s["_slot_end"] or far_dt, dist)

        nxt = min(remaining, key=_key)
        remaining.remove(nxt)

        leg = None
        if cur and nxt["drop_lat"] is not None and nxt["drop_lng"] is not None:
            leg = round(haversine_km(cur[0], cur[1], nxt["drop_lat"], nxt["drop_lng"]), 2)
            cur = (nxt["drop_lat"], nxt["drop_lng"])
        nxt["distance_from_previous_km"] = leg
        ordered.append(nxt)

    result = []
    for i, s in enumerate(ordered, start=1):
        s["sequence"] = i
        s.pop("order", None)
        s.pop("_slot_end", None)
        result.append(s)
    return result


@frappe.whitelist(allow_guest=False)
def get_rider_active_orders(rider_id):
    """
    Rider app: all open orders for the rider in delivery order.

    GET/POST /api/method/sindhiapp.rider.multi_order.get_rider_active_orders
    """
    try:
        if not rider_id or not frappe.db.exists("Rider", rider_id):
            return api_response(False, "Rider not found", [], "RIDER_NOT_FOUND", 404)

        s = get_rider_delivery_settings()
        route = build_route(rider_id)
        return api_response(
            True,
            f"{len(route)} open order(s)",
            {
                "rider_id": rider_id,
                "rider_workflow": frappe.db.get_value("Rider", rider_id, "rider_workflow"),
                "open_orders": len(route),
                "max_orders": s.max_orders,
                "cod_to_collect": sum(x["amount_to_collect"] for x in route),
                "cash_exposure": get_rider_cash_exposure(rider_id),
                "max_cash": s.max_cash,
                "orders": route,
            },
        )
    except Exception as e:
        try:
            frappe.log_error(message=str(e), title="Get Rider Active Orders Error")
        except Exception:
            pass
        return api_response(False, str(e), [], "SERVER_ERROR", 500)


# =====================================================
# ADMIN: RIDER STATUS BOARD (Alert Riders dialog)
# =====================================================

PICKED_UP_STATES = ("Out For Delivery", "Awaiting customer")
RETURNING_WORKFLOWS = ("Delivered", "Return to Store")
STALE_ORDER_HOURS = 24


def _rider_display_name(r):
    name = (r.get("full_name") or "").strip()
    if not name:
        name = " ".join(p for p in [(r.get("first_name") or "").strip(),
                                    (r.get("last_name") or "").strip()] if p)
    return name or r.get("name")


@frappe.whitelist()
def get_rider_status_board(order_id=None):
    """
    Desk only. Riders grouped for the "Alert Riders for Order Assignment" dialog.

    available        : toggle ON and at the store. `will_be_alerted` says whether
                       "Send Alert" will actually reach them for this order; if not,
                       `reason` explains why (order cap, cash cap, no app token, ...).
    out_for_delivery : riders with picked-up orders, or returning to the store.
    offline_count    : toggle OFF riders (Active account, no open orders).

    Read-only: changes nothing.
    """
    frappe.has_permission("Order", "read", throw=True)

    s = get_rider_delivery_settings()
    order = None
    if order_id and frappe.db.exists("Order", order_id):
        order = frappe.get_doc("Order", order_id)

    riders = frappe.get_all(
        "Rider",
        filters={"status": ["not in", list(BLOCKED_STATUSES)]},
        fields=["name", "full_name", "first_name", "last_name", "mobile_number", "status",
                "is_active", "is_online", "rider_workflow", "fcm_token"],
        order_by="full_name asc",
        limit_page_length=0,
    )

    # One query for every rider's open orders (no per-rider order lookups)
    placeholders = ", ".join(["%s"] * len(OPEN_STATES))
    open_rows = frappe.db.sql(
        f"""SELECT name, assigned_rider, workflow_state, delivery_time, creation
            FROM `tabOrder`
            WHERE workflow_state IN ({placeholders})
              AND IFNULL(assigned_rider, '') != ''
            ORDER BY creation ASC""",
        tuple(OPEN_STATES),
        as_dict=True,
    )
    by_rider = {}
    for row in open_rows:
        by_rider.setdefault(row.assigned_rider, []).append(row)

    now = now_datetime()
    available, out_for_delivery = [], []
    offline_count = 0

    for r in riders:
        orders = by_rider.get(r.name, [])
        picked = [o for o in orders if o.workflow_state in PICKED_UP_STATES]
        waiting_pickup = [o for o in orders if o.workflow_state == "Rider Assigned"]
        oldest = orders[0].creation if orders else None
        stale = bool(oldest and (now - oldest).total_seconds() > STALE_ORDER_HOURS * 3600)
        base = {
            "rider_id": r.name,
            "rider_name": _rider_display_name(r),
            "mobile_number": r.mobile_number or "",
            "toggle_on": int(r.is_active or 0),
            "rider_workflow": r.rider_workflow or "",
            "open_orders": len(orders),
            "picked_up": len(picked),
            "waiting_pickup": len(waiting_pickup),
            "order_ids": [o.name for o in orders][:5],
            "oldest_open_order_at": str(oldest) if oldest else "",
            "has_stale_orders": stale,
        }

        if picked or r.rider_workflow in PICKED_UP_STATES or (
                int(r.is_active or 0) and r.rider_workflow in RETURNING_WORKFLOWS and not orders):
            if picked or r.rider_workflow in PICKED_UP_STATES:
                base["state"] = "Awaiting customer" if any(
                    o.workflow_state == "Awaiting customer" for o in picked) else "Out For Delivery"
            else:
                base["state"] = "Returning to store"
            out_for_delivery.append(base)
            continue

        if not int(r.is_active or 0):
            offline_count += 1
            continue

        # Toggle ON and at the store: will "Send Alert" reach this rider?
        ok, _code, msg = check_rider_eligibility(r.name, order, rider=r)
        if ok and not r.fcm_token:
            ok, msg = False, "No app login (no push token)"
        if ok and s.qr_required and not int(r.is_online or 0):
            ok, msg = False, "QR attendance not marked"
        base["will_be_alerted"] = bool(ok)
        base["reason"] = "" if ok else (msg or "")
        base["state"] = "At store" + (f" ({len(waiting_pickup)} to pick up)" if waiting_pickup else "")
        available.append(base)

    available.sort(key=lambda x: (not x["will_be_alerted"], x["open_orders"], x["rider_name"]))
    out_for_delivery.sort(key=lambda x: (x["has_stale_orders"], x["rider_name"]))

    return {
        "order_id": order_id or "",
        "order_cod_amount": order_cod_amount(order) if order else 0,
        "max_orders": s.max_orders,
        "max_cash": s.max_cash,
        "available": available,
        "available_alertable_count": sum(1 for x in available if x["will_be_alerted"]),
        "out_for_delivery": out_for_delivery,
        "offline_count": offline_count,
    }


# =====================================================
# RE-ALERT
# =====================================================

def queue_realert():
    """Fire-and-forget: re-offer 'Rider Not Assigned' orders now that a rider is available."""
    try:
        frappe.enqueue(
            "sindhiapp.rider.multi_order.realert_unassigned_orders",
            queue="default",
            timeout=300,
            enqueue_after_commit=True,
        )
    except Exception as e:
        try:
            frappe.log_error(message=str(e), title="Queue Re-alert Error")
        except Exception:
            pass


def realert_unassigned_orders(limit=50):
    """
    Move 'Rider Not Assigned' orders back to 'Rider Alert Sent' and alert all eligible
    riders again. If nobody is eligible the order is put back to 'Rider Not Assigned'.
    Runs in a background worker (no HTTP request), so alert_to_rider returns plain dicts.
    """
    from sindhiapp.rider.rider_order_assignment import alert_to_rider

    rows = frappe.get_all(
        "Order",
        filters={"workflow_state": "Rider Not Assigned"},
        fields=["name", "assigned_rider"],
        order_by="creation asc",
        limit=limit,
    )
    for row in rows:
        if row.get("assigned_rider"):
            continue
        name = row["name"]
        try:
            frappe.db.set_value("Order", name, "workflow_state", "Rider Alert Sent", update_modified=False)
            frappe.db.commit()
            res = alert_to_rider(order_id=name, rider_selection_type="all")
            if not isinstance(res, dict) or not res.get("status"):
                frappe.db.set_value("Order", name, "workflow_state", "Rider Not Assigned", update_modified=False)
                frappe.db.commit()
        except Exception as e:
            try:
                frappe.db.set_value("Order", name, "workflow_state", "Rider Not Assigned", update_modified=False)
                frappe.db.commit()
                frappe.log_error(message=f"{name}: {e}", title="Re-alert Unassigned Order Error")
            except Exception:
                pass
