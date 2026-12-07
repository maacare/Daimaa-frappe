# Subscription API Reference
**App:** sindhiapp  
**Base URL:** `https://your-frappe-domain.com`  
**Authentication:** `Authorization: token <api_key>:<api_secret>`  
**Content-Type (POST):** `application/x-www-form-urlencoded`  
**Response envelope:** All responses are wrapped by Frappe as `{"message": <actual_return>}`

---

## Child Customer Support

**All subscription APIs now support both parent customers (CUST-xxx) and child customers (CHILD-xxx).**

When a child customer creates a subscription:
- Pass `customer_id=CHILD-2026-06-05-001` to the API
- System automatically resolves to parent customer and stores both IDs
- Orders created from subscription will have:
  - `customer_id` = parent (CUST-xxx)  
  - `child_customer_id` = child (CHILD-xxx)
  - `customer_name` = child's name
  - `customer_mobno` = child's phone number

This ensures proper workflow validation and admin can accept orders without errors.

---

## Frequency & Duration Reference

| `frequency` | Interval | Deliveries/Month |
|---|---|---|
| `weekly` | Every 7 days | 4 |
| `biweekly` | Every 15 days | 2 |
| `monthly` | Every 30 days | 1 |

| `duration_months` | `weekly` total | `biweekly` total | `monthly` total |
|---|---|---|---|
| `3` | 12 deliveries | 6 deliveries | 3 deliveries |
| `6` | 24 deliveries | 12 deliveries | 6 deliveries |
| `12` | 48 deliveries | 24 deliveries | 12 deliveries |

**Payment mode:** Always `Cash on Delivery` (auto-set, not sent by client).

---

## Common Error Responses

```json
{ "message": { "status": "not_found", "message": "Subscription not found" } }
{ "message": { "status": "failed",    "message": "<reason>" } }
{ "message": { "status": "error",     "message": "Failed to ... Please try again." } }
```

`error` = unexpected server exception (logged in Frappe error log).  
`failed` = business rule violation (show message to user).  
`not_found` = wrong ID or not owned by this customer.

---

## API 1 — Create Subscription

**Endpoint:** `POST /api/method/sindhiapp.subscription_api.create_subscription`

### Request Parameters

| Parameter | Type | Required | Notes |
|---|---|---|---|
| `customer_id` | string | ✅ | Parent: `CUST-0001` or Child: `CHILD-2026-06-05-001` (auto-resolved to parent) |
| `product_id` | string | ✅ | Must have `is_subscription = 1` on Product Master |
| `quantity` | int | ✅ | 1 – 99 |
| `frequency` | string | ✅ | `weekly` / `biweekly` / `monthly` |
| `duration_months` | int | ✅ | `3`, `6`, or `12` only |
| `start_date` | string | ✅ | `YYYY-MM-DD` — today or future |
| `address_id` | string | ✅ | Must belong to this customer |

### cURL

```bash
curl -X POST "https://your-domain.com/api/method/sindhiapp.subscription_api.create_subscription" \
  -H "Authorization: token <api_key>:<api_secret>" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "customer_id=CUST-0001" \
  -d "product_id=PROD-0042" \
  -d "quantity=2" \
  -d "frequency=weekly" \
  -d "duration_months=3" \
  -d "start_date=2026-05-25" \
  -d "address_id=ADD-00012"
```

### Success Response `200`

```json
{
  "message": {
    "status": "success",
    "data": {
      "id": "SUB-2026-05-25-0001",
      "customer_id": "CUST-0001",
      "product_id": "PROD-0042",
      "product_name": "Cow Milk",
      "product_image": "/files/milk.jpg",
      "product_brand": "Amul",
      "product_packing": "500ml",
      "product_unit": "Packet",
      "product_sale_price": 30.0,
      "product_mrp": 35.0,
      "quantity": 2,
      "frequency": "weekly",
      "duration_months": 3,
      "total_deliveries": 12,
      "start_date": "2026-05-25",
      "next_delivery_date": "2026-05-25",
      "amount_per_delivery": 60.0,
      "total_amount": 720.0,
      "address": {
        "address_id": "ADD-00012",
        "formatted_address": "Home, Karachi Colony, Sindh, 74000",
        "city": "Karachi Colony",
        "state": "Sindh",
        "postal_code": "74000"
      },
      "status": "active",
      "created_at": "2026-05-25T10:30:00",
      "cancelled_at": null,
      "deliveries": [
        {
          "id": "row-abc001",
          "subscription_id": "SUB-2026-05-25-0001",
          "order_id": null,
          "delivery_date": "2026-05-25",
          "status": "upcoming",
          "amount": 60.0,
          "item_count": 2
        },
        {
          "id": "row-abc002",
          "subscription_id": "SUB-2026-05-25-0001",
          "order_id": null,
          "delivery_date": "2026-06-01",
          "status": "upcoming",
          "amount": 60.0,
          "item_count": 2
        }
        // ... up to total_deliveries rows
      ]
    }
  }
}
```

### Failure Responses

```json
{ "message": { "status": "failed", "message": "Start date must be today or in the future" } }
{ "message": { "status": "failed", "message": "Duration must be one of: [3, 6, 12] months" } }
{ "message": { "status": "failed", "message": "Frequency must be one of: ['weekly', 'biweekly', 'monthly']" } }
{ "message": { "status": "failed", "message": "Quantity must be between 1 and 99" } }
{ "message": { "status": "failed", "message": "Product not found" } }
{ "message": { "status": "failed", "message": "This product is not available for subscription" } }
{ "message": { "status": "failed", "message": "Product is currently out of stock" } }
{ "message": { "status": "failed", "message": "Address does not belong to this customer" } }
{ "message": { "status": "failed", "message": "An active subscription already exists for this product. Please edit or cancel the existing one first." } }
```

---

## API 2 — List Subscriptions

**Endpoint:** `GET /api/method/sindhiapp.subscription_api.list_subscriptions`

### Request Parameters

| Parameter | Type | Required | Notes |
|---|---|---|---|
| `customer_id` | string | ✅ | |
| `status` | string | ❌ | Filter: `active` / `paused` / `cancelled` |
| `start` | int | ❌ | Pagination offset. Default `0` |
| `page_length` | int | ❌ | Page size. Default `50` |

### cURL

```bash
# All subscriptions
curl -X GET "https://your-domain.com/api/method/sindhiapp.subscription_api.list_subscriptions?customer_id=CUST-0001" \
  -H "Authorization: token <api_key>:<api_secret>"

# Filter by status + pagination
curl -X GET "https://your-domain.com/api/method/sindhiapp.subscription_api.list_subscriptions?customer_id=CUST-0001&status=active&start=0&page_length=20" \
  -H "Authorization: token <api_key>:<api_secret>"
```

### Success Response `200`

```json
{
  "message": {
    "status": "success",
    "data": {
      "subscriptions": [
        {
          "id": "SUB-2026-05-25-0001",
          "customer_id": "CUST-0001",
          "product_id": "PROD-0042",
          "product_name": "Cow Milk",
          "product_image": "/files/milk.jpg",
          "product_brand": "Amul",
          "product_packing": "500ml",
          "product_unit": "Packet",
          "product_sale_price": 30.0,
          "product_mrp": 35.0,
          "quantity": 2,
          "frequency": "weekly",
          "duration_months": 3,
          "total_deliveries": 12,
          "start_date": "2026-05-25",
          "next_delivery_date": "2026-06-01",
          "amount_per_delivery": 60.0,
          "total_amount": 720.0,
          "address": {
            "address_id": "ADD-00012",
            "formatted_address": "Home, Karachi Colony, Sindh, 74000"
          },
          "status": "active",
          "created_at": "2026-05-25T10:30:00",
          "cancelled_at": null,
          "deliveries": []
        }
      ],
      "total_count": 3
    }
  }
}
```

> **Note:** `deliveries` is always `[]` in list response to reduce payload size. Call **API 3** to get the full delivery schedule for a specific subscription.

---

## API 3 — Get Subscription Details

**Endpoint:** `GET /api/method/sindhiapp.subscription_api.get_subscription`

### Request Parameters

| Parameter | Type | Required |
|---|---|---|
| `subscription_id` | string | ✅ |
| `customer_id` | string | ✅ |

### cURL

```bash
curl -X GET "https://your-domain.com/api/method/sindhiapp.subscription_api.get_subscription?subscription_id=SUB-2026-05-25-0001&customer_id=CUST-0001" \
  -H "Authorization: token <api_key>:<api_secret>"
```

### Success Response `200`

Same shape as **API 1** success response — full object with all `deliveries` rows populated.

```json
{
  "message": {
    "status": "success",
    "data": {
      "id": "SUB-2026-05-25-0001",
      "customer_id": "CUST-0001",
      "product_id": "PROD-0042",
      "product_name": "Cow Milk",
      "product_image": "/files/milk.jpg",
      "product_brand": "Amul",
      "product_packing": "500ml",
      "product_unit": "Packet",
      "product_sale_price": 30.0,
      "product_mrp": 35.0,
      "quantity": 2,
      "frequency": "weekly",
      "duration_months": 3,
      "total_deliveries": 12,
      "start_date": "2026-05-25",
      "next_delivery_date": "2026-06-01",
      "amount_per_delivery": 60.0,
      "total_amount": 720.0,
      "address": {
        "address_id": "ADD-00012",
        "formatted_address": "Home, Karachi Colony, Sindh, 74000",
        "city": "Karachi Colony",
        "state": "Sindh",
        "postal_code": "74000"
      },
      "status": "active",
      "created_at": "2026-05-25T10:30:00",
      "cancelled_at": null,
      "deliveries": [
        {
          "id": "row-abc001",
          "subscription_id": "SUB-2026-05-25-0001",
          "order_id": "ORD-2026-05-21-0055",
          "delivery_date": "2026-05-25",
          "status": "delivered",
          "amount": 60.0,
          "item_count": 2
        },
        {
          "id": "row-abc002",
          "subscription_id": "SUB-2026-05-25-0001",
          "order_id": null,
          "delivery_date": "2026-06-01",
          "status": "upcoming",
          "amount": 60.0,
          "item_count": 2
        }
      ]
    }
  }
}
```

### Failure Responses

```json
{ "message": { "status": "not_found", "message": "Subscription not found" } }
```

### Delivery Row — `status` Values

| Value | Meaning |
|---|---|
| `upcoming` | Not yet fulfilled |
| `delivered` | Order was delivered |
| `cancelled` | Order was cancelled or subscription was cancelled before this delivery |

---

## API 4 — Cancel Subscription

**Endpoint:** `POST /api/method/sindhiapp.subscription_api.cancel_subscription`

### Request Parameters

| Parameter | Type | Required | Notes |
|---|---|---|---|
| `subscription_id` | string | ✅ | |
| `customer_id` | string | ✅ | |
| `reason` | string | ❌ | Cancellation reason text |

### cURL

```bash
curl -X POST "https://your-domain.com/api/method/sindhiapp.subscription_api.cancel_subscription" \
  -H "Authorization: token <api_key>:<api_secret>" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "subscription_id=SUB-2026-05-25-0001" \
  -d "customer_id=CUST-0001" \
  -d "reason=No longer needed"
```

### Success Response `200`

```json
{
  "message": {
    "status": "success",
    "data": {
      "id": "SUB-2026-05-25-0001",
      "status": "cancelled",
      "cancelled_at": "2026-05-25T10:45:00Z"
    }
  }
}
```

### Failure Responses

```json
{ "message": { "status": "not_found", "message": "Subscription not found" } }
{ "message": { "status": "failed",    "message": "Subscription is already cancelled" } }
```

### Side Effects

| Linked Order State | What Happens |
|---|---|
| `Order Placed` / `Payment Pending` | Order is **auto-cancelled** (no payment taken for COD) |
| `Order Accepted` / `Order In Process` / `Out For Delivery` | Order continues, but `subscription_cancelled = 1` flag is set for admin review |
| `Delivered` | Untouched |

---

## API 5 — Update Subscription

**Endpoint:** `POST /api/method/sindhiapp.subscription_api.update_subscription`

> Edits one or more fields on an **active** or **paused** subscription. Any field not sent keeps its current value. All upcoming (not yet delivered) deliveries are **replaced** with a fresh schedule from the new `start_date`.

### Request Parameters

| Parameter | Type | Required | Notes |
|---|---|---|---|
| `subscription_id` | string | ✅ | |
| `customer_id` | string | ✅ | |
| `quantity` | int | ❌ | Leave blank to keep current |
| `frequency` | string | ❌ | `weekly` / `biweekly` / `monthly` |
| `duration_months` | int | ❌ | `3`, `6`, or `12` |
| `start_date` | string | ❌ | `YYYY-MM-DD` — today or future |
| `address_id` | string | ❌ | Must belong to this customer |

### cURL

```bash
curl -X POST "https://your-domain.com/api/method/sindhiapp.subscription_api.update_subscription" \
  -H "Authorization: token <api_key>:<api_secret>" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "subscription_id=SUB-2026-05-25-0001" \
  -d "customer_id=CUST-0001" \
  -d "quantity=3" \
  -d "frequency=biweekly" \
  -d "duration_months=6" \
  -d "start_date=2026-06-01" \
  -d "address_id=ADD-00015"
```

### Success Response `200`

Same shape as **API 1** success response — full subscription object with regenerated `deliveries`.

### Failure Responses

```json
{ "message": { "status": "not_found", "message": "Subscription not found" } }
{ "message": { "status": "failed", "message": "Cannot edit a cancelled subscription" } }
{ "message": { "status": "failed", "message": "Start date must be today or in the future" } }
{ "message": { "status": "failed", "message": "Duration must be one of: [3, 6, 12] months" } }
{ "message": { "status": "failed", "message": "Frequency must be one of: ['weekly', 'biweekly', 'monthly']" } }
{ "message": { "status": "failed", "message": "Quantity must be between 1 and 99" } }
{ "message": { "status": "failed", "message": "Address does not belong to this customer" } }
```

### Side Effects

- All `upcoming` deliveries are **deleted and regenerated** from the new `start_date`.
- Already-synced orders (linked to upcoming deliveries) in `Order Placed` / `Payment Pending` state are **auto-cancelled**.
- `delivered` delivery rows are preserved.

---

## API 6 — Pause Subscription *(Phase 2)*

**Endpoint:** `POST /api/method/sindhiapp.subscription_api.pause_subscription`

### Request Parameters

| Parameter | Type | Required | Notes |
|---|---|---|---|
| `subscription_id` | string | ✅ | |
| `customer_id` | string | ✅ | |
| `resume_on` | string | ❌ | `YYYY-MM-DD` — auto-resumes on this date via daily cron |

### cURL

```bash
curl -X POST "https://your-domain.com/api/method/sindhiapp.subscription_api.pause_subscription" \
  -H "Authorization: token <api_key>:<api_secret>" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "subscription_id=SUB-2026-05-25-0001" \
  -d "customer_id=CUST-0001" \
  -d "resume_on=2026-06-15"
```

### Success Response `200`

```json
{
  "message": {
    "status": "success",
    "data": {
      "id": "SUB-2026-05-25-0001",
      "customer_id": "CUST-0001",
      "product_id": "PROD-0042",
      "product_name": "Cow Milk",
      "product_image": "/files/milk.jpg",
      "product_brand": "Amul",
      "product_packing": "500ml",
      "product_unit": "Packet",
      "product_sale_price": 30.0,
      "product_mrp": 35.0,
      "quantity": 2,
      "frequency": "weekly",
      "duration_months": 3,
      "total_deliveries": 12,
      "start_date": "2026-05-25",
      "next_delivery_date": "2026-06-01",
      "amount_per_delivery": 60.0,
      "total_amount": 720.0,
      "address": {
        "address_id": "ADD-00012",
        "formatted_address": "Home, Karachi Colony, Sindh, 74000",
        "city": "Karachi Colony",
        "state": "Sindh",
        "postal_code": "74000"
      },
      "status": "paused",
      "created_at": "2026-05-25T10:30:00",
      "cancelled_at": null,
      "deliveries": []
    }
  }
}
```

### Failure Responses

```json
{ "message": { "status": "not_found", "message": "Subscription not found" } }
{ "message": { "status": "failed",    "message": "Only active subscriptions can be paused" } }
```

> **Note:** Upcoming deliveries are NOT cancelled when paused — the daily cron simply skips them while `status == paused`. If `resume_on` is set and the date arrives, the cron auto-resumes the subscription.

---

## API 7 — Resume Subscription *(Phase 2)*

**Endpoint:** `POST /api/method/sindhiapp.subscription_api.resume_subscription`

### Request Parameters

| Parameter | Type | Required |
|---|---|---|
| `subscription_id` | string | ✅ |
| `customer_id` | string | ✅ |

### cURL

```bash
curl -X POST "https://your-domain.com/api/method/sindhiapp.subscription_api.resume_subscription" \
  -H "Authorization: token <api_key>:<api_secret>" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "subscription_id=SUB-2026-05-25-0001" \
  -d "customer_id=CUST-0001"
```

### Success Response `200`

Same shape as **API 6** success response but with `"status": "active"`.

### Failure Responses

```json
{ "message": { "status": "not_found", "message": "Subscription not found" } }
{ "message": { "status": "failed",    "message": "Only paused subscriptions can be resumed" } }
```

---

## API 8 — Order Details (Subscription Block)

This is an **extension** of the existing `get_oreder_details_api` — no new endpoint. A `subscription` key is added to the existing response.

**Endpoint:** `GET /api/method/sindhiapp.api.get_oreder_details_api`

### cURL

```bash
curl -X GET "https://your-domain.com/api/method/sindhiapp.api.get_oreder_details_api?order_id=ORD-2026-05-25-0099&customer_id=CUST-0001" \
  -H "Authorization: token <api_key>:<api_secret>"
```

### Response — Subscription-generated Order

```json
{
  "message": {
    "order": [
      {
        "name": "ORD-2026-05-25-0099",
        "workflow_state": "Delivered",
        "total_amount_payable": 60.0,
        "payment_mode": "Cash on Delivery"
      }
    ],
    "items": [
      {
        "product_id": "PROD-0042",
        "product_name": "Cow Milk",
        "product_quantity": 2
      }
    ],
    "subscription": {
      "subscription_id": "SUB-2026-05-25-0001",
      "subscription_label": "3 Months · Every Weekly",
      "subscription_delivery_id": "row-abc003"
    }
  }
}
```

### Response — Regular (non-subscription) Order

```json
{
  "message": {
    "order": [ { "...existing order fields..." } ],
    "items": [ { "...existing item fields..." } ],
    "subscription": null
  }
}
```

---

## Subscription Object — Full Field Reference

| Field | Type | Notes |
|---|---|---|
| `id` | string | Subscription name e.g. `SUB-2026-05-25-0001` |
| `customer_id` | string | |
| `product_id` | string | |
| `product_name` | string | Snapshot at time of creation |
| `product_image` | string | |
| `product_brand` | string | |
| `product_packing` | string | |
| `product_unit` | string | |
| `product_sale_price` | float | Price per unit at time of creation |
| `product_mrp` | float | |
| `quantity` | int | Units per delivery |
| `frequency` | string | `weekly` / `biweekly` / `monthly` |
| `duration_months` | int | `3` / `6` / `12` |
| `total_deliveries` | int | = deliveries_per_month × duration_months |
| `start_date` | string | `YYYY-MM-DD` |
| `next_delivery_date` | string \| null | Earliest upcoming unsynced delivery date |
| `amount_per_delivery` | float | = product_sale_price × quantity |
| `total_amount` | float | = amount_per_delivery × total_deliveries |
| `address.address_id` | string | |
| `address.formatted_address` | string | |
| `address.city` | string | |
| `address.state` | string | |
| `address.postal_code` | string | |
| `status` | string | `active` / `paused` / `cancelled` |
| `created_at` | string \| null | ISO datetime |
| `cancelled_at` | string \| null | ISO datetime |
| `deliveries` | array | See below. Empty `[]` in list response |

### Delivery Row Fields

| Field | Type | Notes |
|---|---|---|
| `id` | string | Child row name |
| `subscription_id` | string | Parent subscription |
| `order_id` | string \| null | Linked Order name once synced by cron |
| `delivery_date` | string | `YYYY-MM-DD` |
| `status` | string | `upcoming` / `delivered` / `cancelled` |
| `amount` | float | Amount for this delivery |
| `item_count` | int | Quantity for this delivery |

---

## Backend Automation Notes (for reference)

### Cron — Auto Order Creation
- Runs daily at **08:00 AM Asia/Kolkata**
- Creates an `Order` (COD, `Order Placed`) for every `active` subscription delivery due in **4 days**
- Links back: `subscription_id`, `subscription_label`, `subscription_delivery_id` are stamped on the Order

### Order Status Hook
- When an Order transitions to **Delivered** → linked delivery row set to `delivered`
- When an Order transitions to **Cancelled** → linked delivery row set to `cancelled`
- `next_delivery_date` on the subscription is updated automatically in both cases

### Auto-Resume
- If a paused subscription has `resume_on <= today`, the cron flips it back to `active` automatically
