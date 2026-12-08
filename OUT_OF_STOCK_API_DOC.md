# Out-of-Stock Feature: API Document for Mobile App

Version 1.0 (2026-10-26) · Backend commit `0dfb8eb`

Base URL pattern (Frappe): `https://<host>/api/method/<method path>`
Auth and headers are unchanged from the existing APIs.

## Response envelopes

- APIs that return through `api_response` (`search_product`) return `{ "status": true|false, "message": "...", "data": ... }`.
- Plain Frappe APIs (everything else below) return their value wrapped by Frappe as `{ "message": <value> }`. Examples show the `<value>` part and say so when it is wrapped.
- Example values are illustrative. Field sets follow the existing responses.

---

## 1. What changed

1. Out-of-stock products are now **returned** by search and listing APIs. Earlier they were hidden.
2. Every product and cart item now carries `"out_of_stock": 0 | 1`.
   - `0`: in stock, can be bought.
   - `1`: out of stock, shown but cannot be bought.
3. Lists are sorted with in-stock products first and out-of-stock products after them. Order within each group is unchanged.
4. Out-of-stock products **cannot be added to the cart or have their quantity increased**. The server rejects it.
5. Out-of-stock items already in a cart stay in the cart, shown greyed out. They are **not** included in any amount (MRP, savings, coupon, delivery charge, payable).
6. When an order is placed, out-of-stock items are silently left out of the order (COD, Wallet and Razorpay).
7. If a Razorpay payment has already started, the items being paid for are locked in (see 5.3 and 5.4).

### What the app must do

- Read `out_of_stock` on every product card, product detail, search result and cart row.
- If `out_of_stock == 1`, show an "Out of Stock" badge and disable or hide the Add (+) button.
- In the cart, grey out those rows, label them "Out of stock - not included in this order" and offer a Remove button.
- Handle the new add-to-cart failure response (4.1).
- Handle the new `create_order` error (5.2).

---

## 2. Product object: new field

Wherever a product object is returned (listing, search, home sections, product detail):

```json
"out_of_stock": 0   // in stock
"out_of_stock": 1   // out of stock
```

It is an integer (0/1). Treat any non-zero value as out of stock. All other product fields are unchanged.

---

## 3. Search and listing APIs

Common change: out-of-stock products are included, flagged, and sorted after in-stock ones. **Request parameters of all APIs below are unchanged.**

### 3.1 Typesense search (main search)

`GET sindhiapp.custom_api.search_product` (allow_guest)

| Param | Type | Notes |
|---|---|---|
| `query` | string | required |
| `page` | int | default 1 |

Success response (**not** wrapped in `message`):

```json
{
  "status": true,
  "message": "Products fetched successfully",
  "data": {
    "found": 3,
    "page": 1,
    "hits": [
      {
        "document": {
          "name": "PROD-00123",
          "product_name": "Dolo 650 Tablet",
          "search_product_name": "dolo 650",
          "mrp_price": 30,
          "sale_price": 27,
          "image": "/files/dolo.png",
          "unit_master": "Strip",
          "packing_unit_master": "15 Tablets",
          "quantity": 0,
          "product_info": "...",
          "out_of_stock": 0
        },
        "text_match": 578730123
      },
      {
        "document": { "name": "PROD-00456", "product_name": "Dolo 500 Tablet", "out_of_stock": 1 },
        "text_match": 578730999
      }
    ]
  }
}
```

- `out_of_stock` is inside each hit's `document`.
- In-stock hits come first, then out-of-stock. Relevance decides the order inside each group.
- No match: `{ "status": true, "message": "Products not found", "data": [] }`

### 3.2 DB search (search results page)

`GET sindhiapp.custom_api.search_page_api`
Params: `keys`, `start`, `page_length`, `customer_id` (optional)

Response (wrapped in `message`):

```json
{
  "products": [
    {
      "name": "PROD-00123", "product_name": "...", "brand_name": "...",
      "mrp_price": 30, "sale_price": 27, "image": "...",
      "packing_unit_master": "...", "unit_master": "...",
      "search_product_name": "...", "out_of_stock": 0, "quantity": 2
    },
    { "name": "PROD-00456", "out_of_stock": 1, "quantity": 0 }
  ],
  "cart_items": 1,
  "total_mrp": []
}
```

`quantity` is the quantity of that product already in the customer's cart.

### 3.3 Search suggestions

`GET sindhiapp.custom_api.search_data_api`
Params: `keys` (min 3 characters), `start`, `page_length`
Returns a list of `{ "name", "product_name", "out_of_stock" }`.

### 3.4 Listing APIs

Same params as before. Each product now has `out_of_stock`, and in-stock products come first.

| Method |
|---|
| `sindhiapp.new_api2.shop_by_category(customer_id, parent_cat_id, sub_cat_id, child_cat_id)` |
| `sindhiapp.custom_api.product_get_list(parent_cat, sub_cat, child_cat, customer_id, search, start, page_length)` |
| `sindhiapp.custom_api.shop_by_brnad(brand_id, start, page_length, customer_id)` |
| `sindhiapp.custom_api.test_shop_by_brnad(brand_id, start, page_length, customer_id)` |
| `sindhiapp.custom_api.similar_products_non_medicine(customer_id, product_id, start, page_length)` |
| `sindhiapp.custom_api.similar_product(customer_id, product_id, composition_salt, start, page_length)` |
| `sindhiapp.customer_check.get_product_by_cat(parent, sub, child)` |
| `sindhiapp.customer_check.get_todays_deal(customer_id, start, page_length)` |
| `sindhiapp.customer_check.get_sexual_wellness_deal(customer_id, start, page_length)` |
| `sindhiapp.customer_check.get_hot_deal(customer_id, start, page_length)` |

> **Pagination:** out-of-stock products are placed after in-stock ones across the whole result, so they appear on the last pages. Keep paginating until an empty page comes back.

### 3.5 Product detail

`GET sindhiapp.customer_check.get_product_by_id`
Params: `customer_id`, `product_id`

Previously this returned nothing for an out-of-stock product. It now returns the product with `"out_of_stock": 1` and the usual fields (`product_quantity` is the quantity in cart). Show the detail page with the Add button disabled.

### 3.6 Home page: "Previously Ordered Item" (Order Again) and "Recently Viewed"

`GET sindhiapp.api.get_home_page(customer_id, start, page_length)`

Items in these two sections now include out-of-stock products, with in-stock items listed first:

```json
{
  "search_product_name": "...", "name": "PROD-00456",
  "mrp_price": 30, "sale_price": 27, "image": "...",
  "sales_percentage": 10, "quantity": 0, "out_of_stock": 1
}
```

Disable the Add button for `out_of_stock == 1`.

---

## 4. Cart APIs

### 4.1 Add / change cart items

`POST sindhiapp.api.active_cart`

| Param | Notes |
|---|---|
| `customer` | mobile, CUST id or CHILD- id |
| `items_array` | JSON string: `[ { "product_id": "PROD-00123", "product_quantity": 2 } ]` |

Success (unchanged), wrapped in `message`:

```json
[ "Success", <item_count> ]
```

**New rejection.** If ANY item in the request is out of stock and is being added or has its quantity increased, **nothing in the request is saved**. Wrapped in `message`:

```json
{
  "status": "failed",
  "message": "Out of stock: Dolo 500 Tablet",
  "out_of_stock_items": ["PROD-00456"]
}
```

| Case | Result |
|---|---|
| New product that is out of stock | Rejected |
| Quantity increased on an out-of-stock cart item | Rejected |
| Quantity decreased or set to 0 (remove) | Allowed |
| Same quantity re-sent for an out-of-stock item | Allowed (ignored, no duplicate row) |

The app should check the response. If `message.status == "failed"`, show the message and refresh the product (it is now out of stock).

### 4.2 Get cart

- `GET sindhiapp.api.cart_data(customer)`
- `GET sindhiapp.api.cart_data_string(customer)`

Each cart item (in `child_get` / `child_medicine` / `child_up` for `cart_data`, and the same groups for `cart_data_string`) now has `"out_of_stock": 0 | 1`.

- Cart totals (`cart_data[0]`) are calculated from **in-stock items only**: `total_mrp`, `total_saving`, `discounted__amount`, `delivery_charges`, `total_amount_payable`.
- `item_count` still counts **all** rows, including out-of-stock ones.
- A product can be flagged out of stock after the customer added it, so always read the flag from the cart response, not from an earlier product list.

Example (extract):

```json
{
  "cart_data": [
    { "name": "AC-0001", "total_mrp": 60, "total_saving": 6, "delivery_charges": 30, "total_amount_payable": 84 }
  ],
  "child_medicine": [
    { "product_id": "PROD-00123", "product_quantity": 2, "product_mrp": 30, "product_sale_price": 27, "out_of_stock": 0 },
    { "product_id": "PROD-00456", "product_quantity": 1, "product_mrp": 25, "product_sale_price": 22, "out_of_stock": 1 }
  ],
  "item_count": 2
}
```

The second row (`out_of_stock: 1`) is **not** included in the amounts above.

Suggested cart UI:

- Grey row, badge "Out of stock", text "Not included in this order", Remove button.
- If every row is out of stock, disable the Place Order button.
- If some rows are out of stock, show a notice before payment: "Out-of-stock items will not be part of this order."

### 4.3 Coupons

Eligibility is checked on in-stock items only. A coupon that was valid with the out-of-stock items may stop being valid once they are excluded. `apply_coupon_code(...)` responses are unchanged.

---

## 5. Placing an order

`POST sindhiapp.custom_api.create_order`
Params (unchanged): `cart_id`, `order_date`, `address_id`, `payment_mode`, `delivery_time`, `delivery_date`, `prescription`, `delivery_type`, `call_customer`, `p_f`

Server behaviour (new):

1. The cart's items are checked against the **live** `out_of_stock` flag at that moment.
2. Out-of-stock items are dropped from the order. The amount is calculated from the remaining items, so the amount shown in the cart equals the amount charged.
3. Dropped items stay in the customer's cart (still greyed out). Only ordered items are removed.

### 5.1 Cash On Delivery / Wallet

Success (unchanged), wrapped in `message`:

```json
{ "order_id": "Order-12345", "amount": 84, "rzp_order_id": null, "is_cancellable": 1 }
```

The order contains only the in-stock items. Take the order's item list from the order details API and do not assume all cart rows were ordered. After success, call `cart_data` again. Any remaining rows are the out-of-stock items that were left out.

### 5.2 Nothing orderable (every cart item is out of stock)

Wrapped in `message`:

```json
{ "error": "No orderable items in cart. All items are out of stock." }
```

No order is created. Ask the customer to remove the items or add other products.

### 5.3 Razorpay, step 1: create the Razorpay order

Same endpoint with `payment_mode = "Razorpay"`. Success (unchanged), wrapped in `message`:

```json
{
  "rzp_order_id": "order_XXXX", "amount": 84, "wallet_used": 0, "original_amount": 84,
  "cart_id": "AC-0001", "customer_id": "CUST-0001", "is_cancellable": 1
}
```

**New:** at this moment the server freezes the items and amounts being paid for (a snapshot). `amount` excludes out-of-stock items. The error from 5.2 is returned if nothing is orderable.

### 5.4 Razorpay, step 2: confirm after payment

`POST sindhiapp.payments.add_rz_params_to_order`
Params (unchanged): `cart_id`, `order_date`, `address_id`, `delivery_time`, `delivery_date`, `razorpay_payment_id`, `razorpay_order_id`, `razorpay_signature`, `prescription`, `delivery_type`, `call_customer`, `p_f`, `child_customer_id`, `customer_id`

The order is built from the snapshot taken in 5.3:

- If a product became out of stock **after** the customer started the payment, it is still in the order (the customer paid for it).
- Editing the cart while paying does not change the order.
- The Razorpay webhook uses the same snapshot, so the app-confirm and webhook paths give the same order.
- The response is unchanged. The app does **not** need to send any extra parameter.

### 5.5 Other order endpoint

`sindhiapp.custom_api.active_cart_create_order(cart_id, payment_mode, child_customer_id, customer_id)`
Same rules as 5.1: out-of-stock items are left out. If nothing is orderable it returns `false` with a message.

---

## 6. Scenarios

| # | Situation | What the app sees |
|---|---|---|
| 6.1 | Customer opens a listing or search | Out-of-stock products appear last, flagged. Add button disabled. |
| 6.2 | Customer taps Add on an out-of-stock product (stale screen) | `active_cart` returns `{ "status": "failed", "message": "Out of stock: <name>", ... }`. Show the message and mark the product out of stock locally. |
| 6.3 | Product goes out of stock while the customer is on the Razorpay screen | Payment goes through and the order includes that product (locked in at payment start). |
| 6.4 | Product goes out of stock while in the cart | `cart_data` returns it with `out_of_stock = 1`. Totals and order exclude it. |
| 6.5 | Mixed cart, COD | Order is placed without the out-of-stock rows. They remain in the cart. |
| 6.6 | Product comes back in stock | `out_of_stock` returns to 0 and the item counts in totals again automatically. |
| 6.7 | Subscriptions | Unchanged. Subscribing to an out-of-stock product still returns `{ "status": "failed", "message": "Product is currently out of stock" }`. |

---

## 7. App checklist

- [ ] Read `out_of_stock` on search results (both APIs), all listings, product detail, home sections and cart.
- [ ] Badge and disabled Add button for `out_of_stock == 1`.
- [ ] Cart: grey rows, "not included" text, Remove button, notice before payment for mixed carts.
- [ ] Disable Place Order when no in-stock item is left in the cart.
- [ ] Handle the `active_cart` failure object (`message.status == "failed"`).
- [ ] Handle `create_order` `{ "error": "No orderable items in cart..." }`.
- [ ] After order success, refresh the cart (left-out items stay there).
- [ ] Do not compute totals on the device from all cart rows. Use the totals returned by `cart_data`.
- [ ] Keep paginating listings until an empty page (out-of-stock items are at the end).

---

## Backend deployment notes (not for the app)

Run `bench migrate`, then `reindex_out_of_stock_products`. The migrate step creates the new `Razorpay Cart Snapshot` doctype. The reindex backfills the `out_of_stock` field in Typesense.
