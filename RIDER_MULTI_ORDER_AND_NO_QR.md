# Rider App: QR-free Availability and Multi-Order Delivery

This document covers two changes to the rider flow and how they are implemented in this app.

1. **QR removal.** A rider no longer scans a QR code to mark attendance. Switching the toggle ON makes the rider available.
2. **Multi-order delivery.** A rider can hold and deliver several orders in one trip (default maximum 20).

> Status: implemented in code, **not yet run on a live site**. Test on staging first (see [Testing checklist](#testing-checklist)).

---

## 1. Summary

| | Before | After |
|---|---|---|
| Becoming available | Scan store QR (`verify_rider_qr`) | Switch toggle ON (`toggle_rider_active_state`) |
| Orders per rider | 1 at a time | Up to `max_orders_per_rider` (default 20) |
| Who is alerted | `is_active=1`, `is_online=1`, workflow = "Awaiting New Order" | Every eligible rider, all at once (see [Eligibility](#3-eligibility-rules)) |
| Back at store | QR "return scan" | `arrived_at_store` API |
| Delivery order | None | Computed route (`get_rider_active_orders`) |
| Cash held | Not limited | Limited per rider (default Rs 60,000) |

Everything is controlled by three fields on the **QR Settings** single doctype. Setting `max_orders_per_rider = 1` and ticking `qr_required` gives back the old behaviour.

---

## 2. Settings (QR Settings doctype)

File: `sindhiapp/sindhiapp/sindhiapp/doctype/qr_settings/qr_settings.json`

| Field | Type | Default | Meaning |
|---|---|---|---|
| `qr_required` | Check | 0 | 1 = old QR behaviour. 0 = toggle ON makes the rider available. |
| `max_orders_per_rider` | Int | 20 | Max open orders (Rider Assigned, Out For Delivery, Awaiting customer) per rider. |
| `max_cash_per_rider` | Currency | 60000 | Max of (cash collected and not yet submitted) + (COD still to collect on open orders). 0 disables the check. |

If a field has never been saved, the code falls back to the same defaults (`multi_order.get_rider_delivery_settings`).

---

## 3. Eligibility rules

Implemented in `check_rider_eligibility` ([multi_order.py](sindhiapp/sindhiapp/rider/multi_order.py)). A rider can be alerted for, and accept, an order only if **all** are true:

1. `Rider.status` is not Inactive, Suspended or Onboarding Pending.
2. `is_active = 1` (toggle ON).
3. `rider_workflow` is `Awaiting New Order`, `Rider Assigned`, or empty. This means the rider has not left the store with a trip.
4. Open orders are below `max_orders_per_rider`.
5. For a COD order: cash exposure + this order's COD amount is within `max_cash_per_rider`.
6. For alerts only: the rider has an FCM token. If `qr_required = 1`, the rider must also have `is_online = 1`.

Accept returns these error types when a check fails:

| `error_type` | Reason |
|---|---|
| `RIDER_NOT_ACTIVE` | Account status blocks the rider |
| `RIDER_TOGGLE_OFF` | Toggle is OFF |
| `RIDER_NOT_AT_STORE` | Rider is out delivering or returning |
| `ORDER_LIMIT_REACHED` | Rider already holds the maximum |
| `CASH_LIMIT_REACHED` | COD would exceed the cash cap |
| `ORDER_LOCKED` | Order was just taken by someone else |
| `BUSY` | Could not get the accept lock within 10 s; retry |

---

## 4. Feature 1: QR removal

### 4.1 How a rider becomes available now

```
Toggle ON  ->  toggle_rider_active_state
                 -> is_active = 1 (existing)
                 -> _mark_available_without_qr (new, only when qr_required = 0)
                      - Rider.is_online = 1, last_online_at, qr_verified_at
                      - Rider Daily Attendance row for today (if none)
                      - rider_workflow = "Awaiting New Order"   (unless rider has open orders)
                      - queue re-alert of "Rider Not Assigned" orders
```

The helper does nothing for Inactive, Suspended or Onboarding Pending riders.

### 4.2 `verify_rider_qr`

Still available so old app versions keep working.

- `qr_code` is now optional.
- When `qr_required = 0`: skips the QR operating-window check and the QR code validation, and sets `is_active = 1`.
- It never resets the rider's workflow while the rider still holds open orders.
- Account status checks (Inactive, Suspended, Onboarding Pending) still apply.

### 4.3 Returning to the store

The QR "return scan" used to be the only way back to "Awaiting New Order". That is now done by `arrived_at_store` (see 5.6). Toggling OFF then ON also resets a rider with no open orders.

### 4.4 Alert filter and admin dialog

- `alert_to_rider` no longer requires `is_online = 1` (only when `qr_required = 1`).
- The admin "Alert to Rider" dialog (`order_actions.get_alert_to_rider_dialog`) lists riders by toggle (`is_active = 1`) when QR is off.

### 4.5 Untouched QR parts

QR generation and rotation jobs, `Rider QR Codes`, `Rider Daily Attendance`, QR dashboards and reports, and `reset_riders_end_of_day`.

> **Note:** `reset_riders_end_of_day` still runs every minute and switches all riders OFF after the QR end time. A rider who toggles ON after that time is switched OFF again within a minute. Change the QR end time to your real shift end, or untick "QR Active Today" to stop it.

---

## 5. Feature 2: multi-order delivery

### 5.1 Overall flow

```
Admin: "Alert to Rider"
        |
        v
alert_to_rider -> every eligible rider gets the push at the same time
        |
        v
accept_reject_order(accept)   (first tap wins; locks + eligibility re-check)
        |   repeat for more orders while rider is still at the store
        v
pickup_orders  -> all accepted orders: Out For Delivery, OTP per order, route returned
        |
        v
get_rider_active_orders  -> ordered stops
        |
   for each stop:  mark_order_arrived -> collect_cash (COD) -> complete_order (OTP)
        |
        v
last delivery -> back_to_store -> arrived_at_store -> rider available again
```

### 5.2 Alerting

`alert_to_rider` calls `multi_order.get_eligible_riders(order, ...)` for the `all`, `by_id` and `by_name` selection types and alerts every returned rider at once. There is no staging and no fairness check, so distribution depends on who accepts first.

### 5.3 Accepting an order

`accept_reject_order(order_id, rider_id, action)` for `accept`:

1. Takes two MariaDB named locks: one on the order, one on the rider (`acquire_accept_locks`), then commits so reads are fresh.
2. Reloads the order. If it is already assigned or no longer in "Rider Alert Sent", returns `ORDER_LOCKED` (409).
3. Runs `check_rider_eligibility` (section 3).
4. Assigns the order, sets `rider_workflow` from open orders, writes the log and Delivery_History row (as before).
5. Releases the locks in a `finally` block.

Rejections are counted only for the latest alert round (`timestamp >= order_alert_sent_at`), so a re-alerted order does not instantly fall back to "Rider Not Assigned".

### 5.4 Pickup

`respond_to_order` (one order) and the new `pickup_orders` (many) share `_pickup_order`. For each order it checks state and rider, generates a 4-digit OTP, sets "Out For Delivery", SMSes the customer and logs it.

### 5.5 Route

`multi_order.build_route(rider_id)` returns the rider's open orders in delivery order:

1. The stop where the rider is already waiting for the customer ("Awaiting customer").
2. Urgent orders (`delivery_time == "30 Min Delivery"`).
3. Earlier slot end first (parsed from the `delivery_time` text, e.g. `10:00 AM To 05:00 PM`; 24-hour labels also work).
4. Nearest next stop (haversine, no Google calls). Drop coordinates are cached 12 h in Redis (`order_drop_coords:<order>`).

The sequence is calculated on each call; it is not stored on the order.

### 5.6 Delivery and return

| Step | API | Multi-order behaviour |
|---|---|---|
| Arrive | `mark_order_arrived` | Per order; rider workflow derived from open orders |
| Cash | `collect_cash` | Unchanged, per order |
| Complete | `complete_order` | Per order. Rider workflow stays on the next open order until the last one is delivered, then "Delivered" |
| Next stop | `back_to_store` | If the rider has other open orders, no return ride starts. Response is `ride_status: forward_ride` with `remaining_orders` and `next_stop`. After the last order it starts the return ride as before |
| At store | `arrived_at_store` | Sets "Awaiting New Order" (unless open orders remain) and queues a re-alert |
| Cancel at door | `submit_help_reason` | Order becomes "Order Cancelled"; rider workflow is derived (falls back to "Return to Store" if no open orders) |

### 5.7 Re-alert of unassigned orders

When every alerted rider rejects, the order goes to "Rider Not Assigned" (existing behaviour). `realert_unassigned_orders` (background job) moves those orders back to "Rider Alert Sent" and alerts eligible riders again. It is queued when a rider toggles ON, scans, or calls `arrived_at_store`. If nobody is eligible, the order returns to "Rider Not Assigned".

### 5.8 `rider_workflow` is now derived

`multi_order.sync_rider_workflow(rider_id, fallback)` replaces direct writes. With open orders it picks, in order: Awaiting customer, Out For Delivery, Rider Assigned. With none, it writes the fallback (Delivered, Return to Store, Awaiting New Order).

### 5.9 Cash exposure

`get_rider_cash_exposure(rider_id)`:

```
collected-not-submitted = SUM(Order.total_amount_payable where payment_status = 'Cash Collected')
                          - SUM(Rider Cash Submission.amount_submitted)       (all time, floor 0)
pending COD             = SUM(total_amount_payable of open COD orders not yet 'Cash Collected')
exposure                = collected-not-submitted + pending COD
```

Prepaid orders are never blocked by the cash check.

---

## 6. API reference (new and changed)

All are `POST /api/method/<path>` and need the usual rider auth.

### `sindhiapp.rider.rider_order_assignment.pickup_orders` (new)

| Param | Notes |
|---|---|
| `rider_id` | required |
| `order_ids` | list, JSON list or comma string. Omit to pick up every "Rider Assigned" order of the rider |

```json
{
  "status": true,
  "message": "3 order(s) picked up",
  "data": {
    "picked_up": [{"order_id": "ORD-1", "delivery_otp": "4821"}],
    "failed":    [{"order_id": "ORD-9", "code": "INVALID_ORDER_STATE", "message": "..."}],
    "route":     [ ...same shape as get_rider_active_orders.orders... ]
  }
}
```

`status` is true when at least one order was picked up.

### `sindhiapp.rider.multi_order.get_rider_active_orders` (new)

| Param | Notes |
|---|---|
| `rider_id` | required |

```json
{
  "status": true,
  "data": {
    "rider_id": "RIDER-...",
    "rider_workflow": "Out For Delivery",
    "open_orders": 3,
    "max_orders": 20,
    "cod_to_collect": 1250.0,
    "cash_exposure": 4200.0,
    "max_cash": 60000.0,
    "orders": [
      {
        "sequence": 1,
        "order_id": "ORD-1",
        "workflow_state": "Out For Delivery",
        "picked_up": true,
        "is_urgent": 1,
        "delivery_date": "2026-11-17",
        "delivery_time": "30 Min Delivery",
        "slot_end": "",
        "is_overdue": false,
        "customer_name": "...",
        "customer_mobile": "...",
        "delivery_address": "...",
        "drop_lat": 28.5, "drop_lng": 77.2,
        "payment_mode": "Cash On Delivery",
        "payment_status": "Pending",
        "amount_to_collect": 450.0,
        "distance_from_previous_km": 1.2
      }
    ]
  }
}
```

### Changed behaviour of existing APIs

| API | Change |
|---|---|
| `accept_reject_order` | Locks + eligibility checks; new error types (section 3) |
| `respond_to_order` | Same result; now calls the shared helper |
| `back_to_store` | Returns next stop while open orders remain |
| `arrived_at_store` | Resets the rider to "Awaiting New Order" and triggers re-alert; response `rider_workflow` shows the real value |
| `verify_rider_qr` | `qr_code` optional; QR checks skipped when `qr_required = 0` |
| `toggle_rider_active_state` | Toggle ON also marks the rider available when `qr_required = 0` |

---

## 7. Files changed

| File | Change |
|---|---|
| `sindhiapp/sindhiapp/rider/multi_order.py` | **New.** Settings, eligibility, cash, locks, route, slot parsing, re-alert, `get_rider_active_orders` |
| `sindhiapp/sindhiapp/rider/rider_order_assignment.py` | Alert filter, accept locks and checks, `_pickup_order`, `pickup_orders`, workflow sync, `back_to_store`, `arrived_at_store` |
| `sindhiapp/sindhiapp/rider/qr_attendance_api.py` | Optional QR in `verify_rider_qr`, `_mark_available_without_qr`, toggle hook |
| `sindhiapp/sindhiapp/order_actions.py` | Admin dialog rider list follows the toggle when QR is off |
| `sindhiapp/sindhiapp/sindhiapp/doctype/qr_settings/qr_settings.json` | Three new settings fields |

No new doctypes, no patches, no changes to the Order doctype or workflow.

---

## 8. Deployment steps

1. `bench --site <site> migrate`  (adds the QR Settings fields)
2. `bench restart`  (make sure a worker for the `default` queue is running; re-alert uses it)
3. Open **QR Settings** in the desk, confirm the three fields, and Save.
4. Decide the shift end: update **QR End Time**, or untick **QR Active Today** (see the note in 4.5).
5. Release the rider app update (see 9).

To roll back to single-order QR mode: set `max_orders_per_rider = 1` and tick `qr_required`.

---

## 9. Rider app changes needed

- Remove the QR scan screen; the toggle is now the way to go online.
- After accepting orders at the store, call `pickup_orders` once, then show the list from `get_rider_active_orders`.
- Use `back_to_store` after each delivery. If the response has `remaining_orders > 0`, go to `next_stop`.
- After the last delivery, call `back_to_store`, then `arrived_at_store` when physically back.
- Handle the new accept error types in section 3.

Older app versions keep working: `verify_rider_qr`, `respond_to_order` and the other existing APIs still respond as before.

---

## 10. Known limits and risks

- **Distribution is first-tap-wins.** One fast rider can take up to the cap. There is no fairness check by design.
- **Not built:** trip record, `slot_start` / `slot_end` fields, scheduled alerting for slot orders (admin still triggers alerts), stored delivery sequence.
- **Earnings not changed.** Distance tracking is per order and the live-location cache still holds one order id per rider. Check multi-drop trips against rider earnings before relying on payouts.
- **Attendance means "toggled on"** now, not "scanned at the store". Check whether incentives or payouts count attendance days.
- **Cash limit uses all-time totals.** If past cash submissions were under-recorded, some riders may be blocked from COD orders. Set `max_cash_per_rider = 0` to disable the check.
- **Stuck rider states.** A rider whose workflow is "Delivered" or "Return to Store" stays unavailable until `arrived_at_store` or a toggle OFF then ON. An order cancelled by admin mid-trip does not recalculate the rider's workflow automatically.
- **Slot times are parsed from free text.** Labels that do not contain a recognizable time have no slot end and sort after those that do.

---

## 11. Testing checklist

- Toggle ON with no QR: rider becomes online, attendance row created, workflow "Awaiting New Order".
- Toggle OFF: rider gets no alerts and cannot accept.
- Alert with 5 riders: all eligible riders get the push at the same time.
- Two riders accept the same order at once: only one succeeds, the other gets `ORDER_LOCKED`.
- One rider accepts several orders up to the cap: the next accept returns `ORDER_LIMIT_REACHED`.
- COD order that would pass Rs 60,000: `CASH_LIMIT_REACHED`; prepaid order is still accepted.
- `pickup_orders` for several orders: each customer gets an OTP; rider no longer gets alerts.
- Urgent order is first in the route; slot orders are ordered by slot end, then distance.
- Deliver orders out of sequence: each completes with its own OTP.
- Cancel one order at the door: other orders stay open.
- Last delivery then `back_to_store` then `arrived_at_store`: rider is available again.
- All riders reject an order: it goes to "Rider Not Assigned", and is re-offered when a rider becomes available.
- Rider with an Inactive, Suspended or Onboarding Pending status: cannot be alerted or accept.
- `qr_required = 1` and `max_orders_per_rider = 1`: old single-order QR behaviour is back.
