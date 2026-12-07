# Rider App Guide: No-QR Availability and Multi-Order Delivery

For the **mobile app developers** of the Rider app. It lists what changes in the app, which APIs are new or different, and what each screen should do.

Backend background (settings, locks, route logic) is in `RIDER_MULTI_ORDER_AND_NO_QR.md`. You do not need it to build the app changes.

---

## 1. What changes for the rider

1. **No QR scan.** The rider becomes available by switching the **availability toggle ON**. Remove the QR scan screen from the login/home flow.
2. **Several orders in one trip.** The rider can accept more than one order while at the store (default limit **20**), pick them all up together, and deliver them one by one in a suggested order.
3. **Coming back is explicit.** After the last delivery the app must call `back_to_store` and then `arrived_at_store`. This replaces the QR "return scan".

Old APIs keep working and keep their response shapes, so the existing screens will not crash. The changes below are what you need to add or adjust.

---

## 2. Conventions

- Base path: `/api/method/<module.path.function>`
- Method: `POST`, JSON body. Use the same `Authorization` header you use for the other rider APIs.
- Most rider APIs reply in this shape:

```json
{ "status": true,  "message": "...", "data": { } }
{ "status": false, "message": "...", "data": [], "error_type": "ORDER_LIMIT_REACHED" }
```

  The HTTP status code also reflects the error (400, 403, 404, 409, 500).
- The **toggle** and **QR** APIs (`qr_attendance_api`) use an older shape:

```json
{ "type": "success", "message": "...", ... }
{ "type": "error",   "message": "..." }
```

- Branch on `error_type` (or `type`), never on the message text.

---

## 3. Rider states the app must understand

The rider's state comes from `rider_workflow` (returned by `get_rider_active_orders` and `get_rider_online_status`).

| `rider_workflow` | Meaning | App behaviour |
|---|---|---|
| empty / `Awaiting New Order` | At store, no orders | Show "waiting for orders". New-order alerts allowed |
| `Rider Assigned` | Accepted one or more orders, not picked up | Show accepted orders and the **Pick up all** button. More alerts allowed |
| `Out For Delivery` | At least one order picked up and out | Show the route. **No new alerts** until the trip ends |
| `Awaiting customer` | Rider marked arrived at a stop | Show the OTP and cash screen for that stop |
| `Delivered` | Last order delivered | Call `back_to_store` |
| `Return to Store` | Heading back | Show "return to store" map. Call `arrived_at_store` on arrival |

A rider can only receive and accept orders while **at the store**: workflow empty, `Awaiting New Order` or `Rider Assigned`.

---

## 4. Screen flow

```
Home
 ├─ Availability toggle ON  ──────────────►  waiting for orders
 │
 ├─ New order push (all riders at once) ──►  Accept / Reject popup
 │        accept ─► order added to "My orders" (can accept more while at store)
 │
 ├─ "My orders" (accepted)  ──► [Pick up all] ──► pickup_orders
 │
 ├─ Route screen (get_rider_active_orders)
 │        per stop:  Arrived ─► Collect cash (COD) ─► Enter OTP ─► Delivered
 │        after each delivery: back_to_store ─► next stop (or return)
 │
 └─ After last delivery ─► Return to store ─► arrived_at_store ─► waiting for orders
```

---

## 5. API reference

### 5.1 Toggle ON / OFF (replaces the QR scan)

`POST /api/method/sindhiapp.rider.qr_attendance_api.toggle_rider_active_state`

```json
{ "rider_id": "RIDER-26-04-15-0001", "is_active": 1 }
```

- `is_active: 1` = ON, `0` = OFF.
- ON now makes the rider available (online, attendance recorded, workflow reset to "Awaiting New Order" if the rider has no open orders).
- Success response (note the `type` shape):

```json
{ "type": "success", "rider_id": "...", "is_active": 1, "is_attended": 1,
  "toggle_count_today": 3, "toggle_state": "ON" }
```

App changes:
- Remove the QR scanner screen and the "scan QR first" gate before the toggle.
- The toggle is the only availability control. When it is OFF the rider gets no alerts and cannot accept orders.
- Riders with an Inactive, Suspended or Onboarding Pending account cannot become available; show a message to contact admin.

### 5.2 Old QR scan (do not use any more)

`POST /api/method/sindhiapp.rider.qr_attendance_api.verify_rider_qr`

Still works if an old app version calls it (the `qr_code` is optional now), so there is no forced upgrade. New app builds should not call it.

### 5.3 New order alert (push notification, unchanged payload)

The push notification and its payload are the same as before:

```json
{ "order_id": "ORD-1", "pickup_address": "...", "drop_address": "...",
  "drop_lat": "..", "drop_lng": "..", "amount": "450.0",
  "distance": "2.1 km", "estimated_time": "9 mins", "items": [ ... ] }
```

What changed:
- **Every eligible rider is alerted at the same moment**, so the order may already be gone when the rider taps Accept. Handle `ORDER_LOCKED` (see 5.4).
- A rider is no longer alerted while out delivering, toggled OFF, at the order limit, or at the cash limit.

### 5.4 Accept / Reject

`POST /api/method/sindhiapp.rider.rider_order_assignment.accept_reject_order`

```json
{ "order_id": "ORD-1", "rider_id": "RIDER-...", "action": "accept" }
```

Success data is unchanged (`order_details`, `delivery_code`, ...).

The rider can now call accept **several times** (once per order) while still at the store.

New `error_type` values to handle on accept:

| `error_type` | HTTP | Show the rider |
|---|---|---|
| `ORDER_LOCKED` | 409 | "This order was taken by another rider." Close the popup |
| `BUSY` | 409 | "Please try again." Allow a retry |
| `RIDER_TOGGLE_OFF` | 400 | "Turn on availability to accept orders." Highlight the toggle |
| `RIDER_NOT_AT_STORE` | 400 | "Finish your trip and return to the store first." |
| `ORDER_LIMIT_REACHED` | 400 | "You already have the maximum number of orders." |
| `CASH_LIMIT_REACHED` | 400 | "Cash limit reached. Submit cash before accepting more COD orders." |
| `RIDER_NOT_ACTIVE` | 400 | "Your account is not active. Contact admin." |
| `INVALID_ORDER_STATE`, `ORDER_ALREADY_ASSIGNED`, `ORDER_NOT_FOUND` | 400/404 | Close popup, order no longer available |

### 5.5 Pick up all accepted orders (new)

`POST /api/method/sindhiapp.rider.rider_order_assignment.pickup_orders`

```json
{ "rider_id": "RIDER-...", "order_ids": ["ORD-1", "ORD-2", "ORD-3"] }
```

- `order_ids` is optional. Leave it out to pick up every accepted order ("Rider Assigned") of this rider.
- Each picked-up order is moved to Out For Delivery and its customer gets an OTP by SMS.
- Response:

```json
{
  "status": true,
  "message": "2 order(s) picked up, 1 failed",
  "data": {
    "picked_up": [ {"order_id": "ORD-1", "delivery_otp": "4821"},
                   {"order_id": "ORD-2", "delivery_otp": "1937"} ],
    "failed":    [ {"order_id": "ORD-3", "code": "INVALID_ORDER_STATE", "message": "..."} ],
    "route":     [ ...ordered stops, same as get_rider_active_orders... ]
  }
}
```

- `status` is `true` if at least one order was picked up. If none were, `error_type` is `PICKUP_FAILED`, with the details in `data.failed`.
- Show failed orders to the rider and let them retry only those.
- After this the rider is out for delivery and will not receive new alerts.

The old single-order call still works and gives the same result for one order:
`sindhiapp.rider.rider_order_assignment.respond_to_order` with `order_id`, `rider_id`.

### 5.6 Get my orders and route (new)

`POST /api/method/sindhiapp.rider.multi_order.get_rider_active_orders`

```json
{ "rider_id": "RIDER-..." }
```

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
        "drop_lat": 28.5,
        "drop_lng": 77.2,
        "payment_mode": "Cash On Delivery",
        "payment_status": "Pending",
        "amount_to_collect": 450.0,
        "distance_from_previous_km": 1.2
      }
    ]
  }
}
```

How to use it:
- Render `orders` in the given `sequence`. This is the suggested delivery order (urgent first, then by slot end, then nearest).
- The first entry is the **current stop**. Refresh the list after every delivery, cancellation, or when the app returns to the foreground.
- `is_urgent: 1` orders should be marked clearly (30-minute delivery).
- `is_overdue: true` means the slot end time has passed; highlight it.
- `amount_to_collect` is the cash to take at the door (0 for prepaid orders). `cod_to_collect` is the total across all stops.
- `drop_lat` / `drop_lng` can be `null` when the address could not be located. Fall back to the address text.
- Also use this API to rebuild state when the app restarts: if `open_orders > 0`, go straight to the right screen using `rider_workflow` and each order's `workflow_state`.

The rider may deliver stops in a different order than suggested; the backend allows it. Each order has its own OTP.

### 5.7 Arrived at a stop (unchanged)

`POST /api/method/sindhiapp.rider.rider_order_assignment.mark_order_arrived`

```json
{ "order_id": "ORD-1", "rider_id": "RIDER-...", "latitude": 28.5, "longitude": 77.2 }
```

Call it for the stop the rider is at. It only works for orders that are Out For Delivery.

### 5.8 Collect cash (unchanged)

`POST /api/method/sindhiapp.rider.rider_order_assignment.collect_cash`

```json
{ "order_id": "ORD-1", "rider_id": "RIDER-..." }
```

Per order. Only show it when `amount_to_collect > 0`.

### 5.9 Complete delivery with OTP (unchanged)

`POST /api/method/sindhiapp.rider.rider_order_assignment.complete_order`

```json
{ "order_id": "ORD-1", "rider_id": "RIDER-...", "otp": "4821" }
```

Per order. Wrong OTP returns `INVALID_OTP`. After success, call `back_to_store` (next section).

### 5.10 After each delivery: back_to_store (changed behaviour)

`POST /api/method/sindhiapp.rider.rider_order_assignment.back_to_store`

```json
{ "order_id": "ORD-1", "rider_id": "RIDER-...", "lat": 28.5, "lng": 77.2,
  "store_lat": 28.6, "store_lng": 77.1, "pickup_address": "..." }
```

`order_id` is the order that was just delivered. The response now has two cases:

**More deliveries pending** (the rider still has open orders):

```json
{
  "status": true,
  "message": "More deliveries pending. Continue to the next stop.",
  "data": {
    "order_id": "ORD-1",
    "ride_status": "forward_ride",
    "workflow_state": "Out For Delivery",
    "remaining_orders": 2,
    "next_stop": { ...same shape as an entry in get_rider_active_orders.orders... }
  }
}
```

Go to `next_stop`. Do **not** show the "return to store" screen, and keep sending the forward-ride location updates as before.

**Last delivery done** (`ride_status: "backward_ride"`, `workflow_state: "Return to Store"`): show the "return to store" screen and start sending backward-ride location updates, as the app does today.

Branch on `data.ride_status`.

### 5.11 Back at the store: arrived_at_store (now required)

`POST /api/method/sindhiapp.rider.rider_order_assignment.arrived_at_store`

```json
{ "rider_id": "RIDER-...", "order_id": "ORD-3" }
```

- `order_id` is optional; pass the **last delivered order**, so its backward distance is saved.
- This is what makes the rider available again. It replaces the QR return scan.
- Response: `data.rider_workflow` is `Awaiting New Order`. Go back to the "waiting for orders" screen.
- If the app never calls it, the rider stays unavailable. As a fallback the rider can switch the toggle OFF and ON.

### 5.12 Rider status check (unchanged)

`sindhiapp.rider.qr_attendance_api.get_rider_online_status` still works. Prefer `get_rider_active_orders` for the screen state, since it also returns the open orders.

---

## 6. Existing screens: what to change

| Screen / feature | Change |
|---|---|
| Login / home gate | Remove "scan QR to go online". The toggle is the only gate |
| Availability toggle | Call `toggle_rider_active_state`; show the new error messages if the account is blocked |
| New order popup | Handle `ORDER_LOCKED`, `ORDER_LIMIT_REACHED`, `CASH_LIMIT_REACHED`, `RIDER_NOT_AT_STORE`, `RIDER_TOGGLE_OFF` |
| After accept | Do not jump to a single-order screen. Add the order to "My orders" and let the rider accept more or tap **Pick up all** |
| Order details / "Mark as picked up" | Replace with **Pick up all** (`pickup_orders`). Keep the single-order button only as a fallback |
| Active delivery screen | Drive it from `get_rider_active_orders` (list of stops), not from one order |
| Delivery complete | After `complete_order`, call `back_to_store` and branch on `ride_status` |
| Return to store | Show only after the last delivery. Call `arrived_at_store` on arrival |
| Location tracking | Forward-ride updates continue for every stop. Backward-ride updates only after the last delivery |
| Cash | Show `cod_to_collect` and each stop's `amount_to_collect`. Warn near the cash limit |
| Help / cancel at door | Unchanged API (`submit_help_reason`). Refresh the route afterwards |

---

## 7. Pseudocode

```text
onToggleOn():
    res = toggle_rider_active_state(rider_id, 1)
    if res.type == "error": show(res.message); toggle.off(); return
    showWaitingScreen()

onPush(order):
    showAcceptPopup(order)

onAccept(order):
    res = accept_reject_order(order.order_id, rider_id, "accept")
    if res.status: myOrders.add(res.data.order_details); show("Accepted")
    else switch res.error_type:
        ORDER_LOCKED / INVALID_ORDER_STATE -> toast("Order no longer available")
        BUSY -> retry once
        ORDER_LIMIT_REACHED / CASH_LIMIT_REACHED / RIDER_NOT_AT_STORE / RIDER_TOGGLE_OFF -> show(res.message)

onPickupAll():
    res = pickup_orders(rider_id)
    if res.status:
        if res.data.failed.length: showFailed(res.data.failed)
        showRoute(res.data.route)
    else: show(res.message)

onDelivered(order):                       // after complete_order succeeded
    res = back_to_store(order.order_id, rider_id, lat, lng, store_lat, store_lng, pickup_address)
    if res.data.ride_status == "forward_ride": showStop(res.data.next_stop)
    else: showReturnToStoreScreen(); startBackwardTracking()

onArrivedAtStore(lastOrderId):
    arrived_at_store(rider_id, lastOrderId)
    showWaitingScreen()

onAppStart():
    r = get_rider_active_orders(rider_id)
    if r.data.open_orders > 0: restoreScreenFrom(r.data)
    else: showWaitingScreen()
```

---

## 8. Edge cases to handle

- **Order taken by someone else.** Alerts go to all eligible riders at once; the first accept wins. Treat `ORDER_LOCKED` as normal, not as a failure.
- **App killed mid-trip.** On start, call `get_rider_active_orders` and restore the right screen.
- **Order cancelled while on the route.** Refresh the list; the cancelled order disappears from `orders`. If it was cancelled at the door via the help flow, continue to the next stop.
- **Wrong OTP.** Stay on the stop and let the rider retry. Do not move to the next stop.
- **Cash.** When `amount_to_collect > 0`, require `collect_cash` before or alongside the OTP step, as the app does today.
- **Rider toggles OFF with open orders.** Allowed. The rider keeps the orders but gets no new alerts.
- **Rider never calls `arrived_at_store`.** They stay unavailable. Offer the toggle OFF then ON as a workaround.
- **Shift end.** The server switches all riders OFF after the configured end time. Detect this (`is_active` back to 0) and show the toggle as OFF.
- **Missing coordinates.** `drop_lat` and `drop_lng` may be `null`. Show the address text and let the rider open maps manually.

---

## 9. Backward compatibility

| Old call | Still works? |
|---|---|
| `verify_rider_qr` | Yes. `qr_code` is optional. Marks the rider online |
| `respond_to_order` | Yes. Single order pickup, same result |
| `accept_reject_order` | Yes. Same success data, plus new error types |
| `complete_order`, `mark_order_arrived`, `collect_cash`, `submit_help_reason` | Yes. Unchanged request and response |
| `back_to_store` | Yes, but the response changes while orders remain (see 5.10). An old app would start a return ride after the first delivery of a multi-order trip, so **update the app before enabling more than 1 order per rider** |

Rollout order:
1. Backend deploy with max orders per rider = 1 (single-order behaviour, QR still optional).
2. Release the new app.
3. Raise max orders per rider to 3, then 20, once the new app is on riders' phones.

---

## 10. Test checklist for the app

- Toggle ON without any QR step: rider becomes available and receives alerts.
- Toggle OFF: no alerts; accept shows the toggle message.
- Two riders tap accept on the same order: one succeeds, the other sees "taken by another rider".
- Accept several orders; the list grows; **Pick up all** works for all of them.
- Partial pickup failure shows the failed orders.
- Route order shows urgent first and updates after each delivery.
- Each stop: arrived, cash (if COD), OTP, delivered.
- `back_to_store` after a non-last delivery goes to the next stop, with no "return to store" screen.
- `back_to_store` after the last delivery shows the return screen; `arrived_at_store` returns to the waiting screen.
- Reaching the order limit or the cash limit shows the correct message.
- Kill and restart the app mid-trip: the screen is restored from `get_rider_active_orders`.
- Old single-order flow (max orders = 1) still works end to end.
