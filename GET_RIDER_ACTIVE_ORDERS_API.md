# Rider App API: Get Active Orders

Returns all open orders for a rider, in the suggested delivery order.

**New:** each order now includes `item_count` and `items` (with product names).

---

## 1. Endpoint

`GET` or `POST`

```
/api/method/sindhiapp.rider.multi_order.get_rider_active_orders
```

Authentication is required. Send the same `Authorization` header as for the other rider APIs.

| Parameter | Type | Required | Description |
|---|---|---|---|
| `rider_id` | string | Yes | Rider ID |

### Example request

```bash
curl -X POST "https://<your-domain>/api/method/sindhiapp.rider.multi_order.get_rider_active_orders" \
  -H "Authorization: <same value as other rider APIs>" \
  -H "Content-Type: application/json" \
  -d '{"rider_id": "RIDER-26-04-15-0001"}'
```

---

## 2. What changed

Two fields were added to every entry in `data.orders`. No existing field was removed or renamed.

| Field | Type | Description |
|---|---|---|
| `item_count` | integer | Number of product lines in the order. It is **not** the total number of units |
| `items` | array | Products in the order. Empty array `[]` if there are none |
| `items[].product_id` | string | Product ID |
| `items[].product_name` | string | Product name. Empty string `""` if not available |
| `items[].quantity` | number | Units of this product. Parse it leniently (accept a number or a numeric string) |

Example: 3 units of Product A and 1 unit of Product B give `item_count: 2`. To show total units, add up `items[].quantity` (4).

The same two fields also appear in:

| API | Where |
|---|---|
| `sindhiapp.rider.rider_order_assignment.pickup_orders` | each entry in `data.route` |
| `sindhiapp.rider.rider_order_assignment.back_to_store` | `data.next_stop`, when more deliveries are pending |

---

## 3. Success response (HTTP 200)

All values below are examples.

```json
{
  "status": true,
  "message": "1 open order(s)",
  "data": {
    "rider_id": "RIDER-26-04-15-0001",
    "rider_workflow": "Out For Delivery",
    "open_orders": 1,
    "max_orders": 20,
    "cod_to_collect": 450.0,
    "cash_exposure": 4200.0,
    "max_cash": 60000.0,
    "orders": [
      {
        "sequence": 1,
        "order_id": "ORD-1",
        "workflow_state": "Out For Delivery",
        "picked_up": true,
        "is_urgent": 1,
        "delivery_date": "2026-11-27",
        "delivery_time": "30 Min Delivery",
        "slot_end": "",
        "is_overdue": false,
        "customer_name": "Customer Name",
        "customer_mobile": "9000000000",
        "delivery_address": "Flat 12, Sample Area, City, State, 110001",
        "drop_lat": 28.5,
        "drop_lng": 77.2,
        "payment_mode": "Cash On Delivery",
        "payment_status": "Pending",
        "amount_to_collect": 450.0,
        "distance_from_previous_km": 1.2,
        "item_count": 2,
        "items": [
          { "product_id": "PRD-001", "product_name": "Product A", "quantity": 3 },
          { "product_id": "PRD-002", "product_name": "Product B", "quantity": 1 }
        ]
      }
    ]
  }
}
```

If the rider has no open orders, the response is still successful, with `open_orders: 0` and `orders: []`.

---

## 4. Field reference

### `data`

| Field | Type | Description |
|---|---|---|
| `rider_id` | string | Rider ID |
| `rider_workflow` | string or null | Current rider state |
| `open_orders` | integer | Number of open orders |
| `max_orders` | integer | Maximum open orders allowed per rider |
| `cod_to_collect` | number | Total cash still to collect across these orders |
| `cash_exposure` | number | Cash collected but not yet submitted, plus cash still to collect |
| `max_cash` | number | Cash limit per rider. `0` means no limit |
| `orders` | array | Open orders in suggested delivery order |

### `data.orders[]`

| Field | Type | Description |
|---|---|---|
| `sequence` | integer | Position in the route, starting at 1 |
| `order_id` | string | Order ID |
| `workflow_state` | string | `Rider Assigned`, `Out For Delivery` or `Awaiting customer` |
| `picked_up` | boolean | `true` once the order is picked up |
| `is_urgent` | integer (0/1) | `1` for "30 Min Delivery" orders |
| `delivery_date` | string | `YYYY-MM-DD`, or `""` |
| `delivery_time` | string | Delivery slot label, or `""` |
| `slot_end` | string | Slot end as `YYYY-MM-DD HH:MM:SS`, or `""` |
| `is_overdue` | boolean | `true` if the slot end time has passed |
| `customer_name` | string | Customer name |
| `customer_mobile` | string | Customer mobile number |
| `delivery_address` | string | Full delivery address |
| `drop_lat` / `drop_lng` | number or null | Delivery coordinates. `null` if the address could not be located |
| `payment_mode` | string | For example `Cash On Delivery` |
| `payment_status` | string | Payment status |
| `amount_to_collect` | number | Cash to collect at the door. `0` if there is nothing to collect |
| `distance_from_previous_km` | number or null | Approximate straight-line distance from the previous stop (for the first stop, from the rider) |
| **`item_count`** | integer | **New.** Number of product lines |
| **`items`** | array | **New.** Product list, see section 2 |

---

## 5. Error responses

| HTTP | `error_type` | When | App action |
|---|---|---|---|
| 404 | `RIDER_NOT_FOUND` | `rider_id` is empty or does not exist | Check the logged-in rider ID |
| 500 | `SERVER_ERROR` | Unexpected server error | Show a retry option |

```json
{
  "status": false,
  "message": "Rider not found",
  "data": [],
  "error_type": "RIDER_NOT_FOUND"
}
```

**Note:** `data` is an object on success but an empty array `[]` on error. Check `status` before parsing `data`.

Failures that happen before the API runs, such as a bad `Authorization` header or a request without `rider_id`, do not use this response format. Check the HTTP status code too.

---

## 6. App notes

- **Order card:** show the item count, for example "2 items".
- **Order details:** list each `product_name` with its `quantity`, for example "Product A × 3".
- **Long lists:** show the first one or two product names with "+N more", and expand on tap.
- **Empty values:** handle `items: []` and an empty `product_name` without crashing. A placeholder such as the `product_id` works.
- **Older app versions:** the change only adds fields. They keep working if the app's JSON parser ignores unknown fields.
- **Sorting:** show `orders` in the given `sequence`. Refresh after each delivery or cancellation, and when the app returns to the foreground.
