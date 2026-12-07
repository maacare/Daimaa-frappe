# Rider App: Delivered Order History API

For the **mobile app developers** of the Rider app. It describes the API behind the rider's order history screen.

This is a new API. No existing API has changed.

---

## 1. Request

```
POST /api/method/sindhiapp.rider.order_history_api.get_rider_order_history
```

Use the same `Authorization` header you use for the other rider APIs. `GET` with query parameters also works.

| Parameter | Type | Required | Default | Notes |
|---|---|---|---|---|
| `rider_id` | string | Yes | | The logged-in rider's ID, from OTP verification |
| `from_date` | string | No | no limit | `YYYY-MM-DD`, includes that day |
| `to_date` | string | No | no limit | `YYYY-MM-DD`, includes that day |
| `page` | integer | No | `1` | Starts at 1 |
| `page_size` | integer | No | `20` | Maximum `50`. Larger values are reduced to 50 |

Send either date alone or both. For a single day, set both to that date. To show all history, send neither.

```bash
curl -X POST "https://<your-domain>/api/method/sindhiapp.rider.order_history_api.get_rider_order_history" \
  -H "Authorization: <same value as other rider APIs>" \
  -H "Content-Type: application/json" \
  -d '{"rider_id": "RIDER-26-04-15-0001", "page": 1, "page_size": 20}'
```

---

## 2. Success response (HTTP 200)

The values below are examples.

```json
{
  "status": true,
  "message": "42 delivered order(s)",
  "data": {
    "rider_id": "RIDER-26-04-15-0001",
    "page": 1,
    "page_size": 20,
    "total_records": 42,
    "has_more": true,
    "orders": [
      {
        "order_id": "ORD-0001",
        "delivered_at": "2026-11-26 18:42:10.123456",
        "customer_name": "Test Customer",
        "delivery_address": "12 Example Street, Flat 4, Sample Area, Sample City",
        "distance_km": 3.42,
        "delivery_time_minutes": 18,
        "total_amount": 540.0,
        "payment_mode": "Cash On Delivery",
        "payment_status": "Cash Collected",
        "item_count": 1,
        "items": [
          { "product_id": "PROD-001", "product_name": "Sample Product", "quantity": 2 }
        ]
      }
    ]
  }
}
```

The response above shows only one of the 20 orders on the page.

### `data` fields

| Field | Type | Description |
|---|---|---|
| `total_records` | integer | Delivered orders matching the date filter, across all pages |
| `has_more` | boolean | `true` if there is a next page |
| `orders` | array | Newest delivery first |

### `orders[]` fields

| Field | Type | Description |
|---|---|---|
| `order_id` | string | Order ID. Unique within a response |
| `delivered_at` | string | `YYYY-MM-DD HH:MM:SS`, sometimes followed by a fraction of a second. Server time, with no timezone in the value. Can be `""` |
| `customer_name` | string | Can be `""` |
| `delivery_address` | string | Can be `""` |
| `distance_km` | number | Tracked distance to the customer. `0` can mean it was not recorded |
| `delivery_time_minutes` | integer | Tracked travel time to the customer. `0` can mean it was not recorded or was under a minute |
| `total_amount` | number | Order amount payable. This is **not** the rider's earning |
| `payment_mode` | string | For example `Cash On Delivery`. Can be `""` |
| `payment_status` | string | The order's current payment status. Can be `""` |
| `item_count` | integer | Number of product lines, not total units |
| `items` | array | Empty array `[]` if there are none |
| `items[].product_id` | string | Product ID |
| `items[].product_name` | string | `""` if not available |
| `items[].quantity` | number | Parse leniently (accept a number or a numeric string) |

The customer's phone number is intentionally not included.

### No results

A rider with no matching deliveries gets HTTP 200 with `total_records: 0`, `has_more: false` and `orders: []`. Show an empty state, not an error. A page past the last one also returns `orders: []`, with `total_records` unchanged.

---

## 3. Errors

```json
{ "status": false, "message": "Rider not found", "data": [], "error_type": "RIDER_NOT_FOUND" }
```

`data` is an empty array on errors, but an object on success. Check `status` before parsing `data`.

| HTTP | `error_type` | Cause | App action |
|---|---|---|---|
| 400 | `MISSING_RIDER_ID` | `rider_id` not sent | Fix the request. Check the login state |
| 400 | `INVALID_PAGINATION` | `page` or `page_size` is not a whole number above 0 | Fix the request |
| 400 | `INVALID_DATE` | A date is not a valid `YYYY-MM-DD` date | Fix the request |
| 400 | `INVALID_DATE_RANGE` | `from_date` is after `to_date` | Ask the rider to pick the dates again |
| 404 | `RIDER_NOT_FOUND` | Unknown rider ID | Send the rider to login |
| 500 | `SERVER_ERROR` | Server problem | Show a retry button |

Branch on `error_type`, never on the message text.

If the `Authorization` header is missing or invalid, the server framework rejects the request before it reaches this API. That response does **not** use the format above, so also check the HTTP status code (`401` or `403`).

---

## 4. Screen behaviour

1. On open, request `page = 1` with no dates.
2. **Infinite scroll:** when the rider nears the end and `has_more` is `true`, request the next page. Allow only one request at a time.
3. **Pull to refresh and filter changes:** clear the list and start again at `page = 1`.
4. **Avoid duplicates:** if a delivery is completed while the rider is scrolling, later pages shift by one. When adding a page, skip any `order_id` already in the list.
5. **Filters:** for "Today" or a date range, send `from_date` and `to_date`. For a payout week, use `week_start_date` and `week_end_date` from the earning history API.
6. **Detail view:** each entry already contains the fields listed above, so no second API call is needed to show them.
7. After `complete_order` succeeds, refresh the history the next time the screen opens.

### Suggested list card

- Order ID and delivery date/time
- Customer name and delivery address
- Item count, order amount and payment mode
- Distance and delivery time. Hide either one when it is `0`

---

## 5. Related APIs

| Need | API |
|---|---|
| Open orders | `sindhiapp.rider.multi_order.get_rider_active_orders` |
| Weekly earnings and daily totals | `sindhiapp.rider.rider_earnings_api.get_rider_earning_history_complete` |

Each order appears once here. If the server holds more than one delivery record for an order, the delivery count in the earnings API can be higher than `total_records` for the same dates.
