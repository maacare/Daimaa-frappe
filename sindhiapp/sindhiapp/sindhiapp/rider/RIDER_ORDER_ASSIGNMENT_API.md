# 🚀 Rider-Based Order Assignment API Documentation

**Last Updated:** 2026-04-16
**Status:** Production Ready

---

## 📋 Table of Contents
1. [System Architecture](#architecture)
2. [Admin APIs](#admin-apis)
3. [Rider APIs](#rider-apis)
4. [Error Codes](#error_codes)
5. [Request/Response Examples](#examples)
6. [cURL Testing Guide](#curl_guide)

---

## 🏗️ System Architecture {#architecture}

### Overall Flow

```
Admin Dashboard (Frappe Desk)
        ↓
Order Status: "Order In Process"
        ↓
Admin Clicks: "Alert to Rider" → Selects Riders (All/Specific)
        ↓
System Sends FCM Notifications to Selected Riders
        ↓
Rider App Receives Notification → Shows "Accept/Reject" Popup
        ↓
   REJECT                                    ACCEPT
     ↓                                         ↓
  Logged                                  Rider Assigned
  Try Next Rider                         OTP Generated
                                         Status → "Out For Delivery"
                                         ↓
                                    Rider App Shows Order Details
                                    with OTP
                                         ↓
                                    Rider Delivers Package
                                    Enters OTP to Confirm
                                         ↓
                                    Status → "Delivered"
                                    ✅ Order Complete
```

### Key Concepts

- **Order Locking**: First rider who accepts gets the order. Others receive "Already Assigned" error.
- **OTP Verification**: 4-digit random OTP prevents unauthorized deliveries.
- **Audit Trail**: All rider actions (alert, accept, reject, complete) are logged in Order Rider Logs.
- **Real-time Notifications**: FCM pushes orders to riders immediately.

---

## 📡 Admin APIs {#admin-apis}

### 1. Alert to Rider

**Endpoint:** `POST /api/method/sindhiapp.Rider.rider_order_assignment.alert_to_rider`

**Authentication:** Bearer Token (Admin/Manager role required)

**Purpose:** Alert rider(s) about a new order available for assignment

**Request Body:**

```json
{
  "order_id": "ORD-001",
  "rider_selection_type": "all|by_name|by_id",
  "rider_id": "RIDER-001 (optional, for by_name or by_id)"
}
```

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| order_id | String | Yes | Order to assign |
| rider_selection_type | String | Yes | "all" = all online riders, "by_name" = specific rider, "by_id" = specific rider ID |
| rider_id | String | No | Rider ID/Name (required if not "all") |

**Response (Success - 200):**

```json
{
  "message": "Alert sent to 5 rider(s)",
  "status": true,
  "data": {
    "order_id": "ORD-001",
    "riders_alerted": 5,
    "riders_list": ["RIDER-001", "RIDER-002", "RIDER-003", "RIDER-004", "RIDER-005"]
  }
}
```

**Response (Error - 400/404/500):**

```json
{
  "message": "Order must be in 'Order In Process' state",
  "status": false,
  "error_type": "INVALID_ORDER_STATE",
  "_server_messages": []
}
```

**Error Cases:**
- Order not in "Order In Process" state
- Order already assigned
- No riders online
- Rider not found

---

### 2. Get Available Riders (For Admin Dropdown)

**Endpoint:** `POST /api/method/sindhiapp.order_actions.get_alert_to_rider_dialog`

**Authentication:** Bearer Token (Admin/Manager role)

**Purpose:** Get list of online riders and order details for the admin popup

**Request Body:**

```json
{
  "order_id": "ORD-001"
}
```

**Response (Success):**

```json
{
  "message": "Dialog loaded successfully",
  "status": true,
  "data": {
    "order_id": "ORD-001",
    "order_details": {
      "customer_name": "John Doe",
      "total_amount": 500,
      "delivery_address": "123 Main St, Apt 5"
    },
    "available_riders": [
      {
        "name": "RIDER-001",
        "rider_name": "Rajesh Kumar",
        "mobile_number": "9876543210"
      },
      {
        "name": "RIDER-002",
        "rider_name": "Ahmed Ali",
        "mobile_number": "9876543211"
      }
    ],
    "riders_count": 2
  }
}
```

---

## 🚴 Rider App APIs {#rider-apis}

### 1. Accept/Reject Order

**Endpoint:** `POST /api/method/sindhiapp.Rider.rider_order_assignment.respond_to_order`

**Authentication:** Bearer Token (Rider must be logged in)

**Purpose:** Rider accepts or rejects an order assignment

**Request Body:**

```json
{
  "order_id": "ORD-001",
  "rider_id": "RIDER-001",
  "action": "accept|reject"
}
```

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| order_id | String | Yes | Order ID from notification |
| rider_id | String | Yes | Current logged-in rider ID |
| action | String | Yes | "accept" or "reject" |

---

#### 1.a ACCEPT Response (200):

```json
{
  "message": "Order assigned successfully",
  "status": true,
  "data": {
    "order_id": "ORD-001",
    "action": "accepted",
    "assigned_rider": "RIDER-001",
    "delivery_otp": "5834",
    "status": "Out For Delivery"
  }
}
```

**Next Steps for App:**
- Store the OTP on device
- Show order details with OTP
- Navigate to delivery screen

---

#### 1.b REJECT Response (200):

```json
{
  "message": "Order rejected. Will try other riders.",
  "status": true,
  "data": {
    "order_id": "ORD-001",
    "action": "rejected"
  }
}
```

---

#### 1.c Error Response (400/409):

```json
{
  "message": "Order already assigned to RIDER-002",
  "status": false,
  "error_type": "ORDER_ALREADY_ASSIGNED"
}
```

**Error Cases:**
- ORDER_ALREADY_ASSIGNED (409): Another rider accepted first
- INVALID_ORDER_STATE (400): Order not in correct state
- ORDER_NOT_FOUND (404): Order doesn't exist

---

### 2. Get Order Details (After Accept)

**Endpoint:** `GET /api/method/sindhiapp.Rider.rider_order_assignment.get_order_details?order_id=ORD-001`

**Authentication:** Bearer Token

**Purpose:** Fetch full order details for rider's delivery

**Response (Success - 200):**

```json
{
  "message": "Order details fetched",
  "status": true,
  "data": {
    "order_id": "ORD-001",
    "customer_name": "John Doe",
    "customer_mobile": "9876543210",
    "delivery_address": "123 Main St, 5, Lane 2, Mumbai",
    "items": [
      {
        "product_id": "PROD-001",
        "product_name": "Aspirin 500mg",
        "quantity": 2,
        "price": 100
      },
      {
        "product_id": "PROD-002",
        "product_name": "Cough Syrup",
        "quantity": 1,
        "price": 150
      }
    ],
    "total_amount": 500,
    "delivery_otp": "5834",
    "estimated_delivery": "2026-04-16"
  }
}
```

---

### 3. Complete Order (Verify OTP)

**Endpoint:** `POST /api/method/sindhiapp.Rider.rider_order_assignment.complete_order`

**Authentication:** Bearer Token

**Purpose:** Rider confirms OTP and marks order as delivered

**Request Body:**

```json
{
  "order_id": "ORD-001",
  "rider_id": "RIDER-001",
  "otp": "5834"
}
```

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| order_id | String | Yes | Order being completed |
| rider_id | String | Yes | Rider's ID |
| otp | String | Yes | 4-digit OTP from order |

**Response (Success - 200):**

```json
{
  "message": "Order delivered successfully",
  "status": true,
  "data": {
    "order_id": "ORD-001",
    "status": "Delivered",
    "completed_at": "2026-04-16 14:35:22"
  }
}
```

**Response (Error):**

```json
{
  "message": "Incorrect OTP",
  "status": false,
  "error_type": "INVALID_OTP"
}
```

**Error Cases:**
- INVALID_OTP (400): OTP doesn't match
- INVALID_ORDER_STATE (400): Order not out for delivery
- UNAUTHORIZED_RIDER (403): Order not assigned to this rider

---

## ❌ Error Codes Reference {#error_codes}

| Error Code | HTTP | Description | Action |
|------------|------|-------------|--------|
| INVALID_ORDER_STATE | 400 | Order not in expected state | Verify order status |
| ORDER_NOT_FOUND | 404 | Order doesn't exist | Check order ID |
| ORDER_ALREADY_ASSIGNED | 409 | Another rider accepted | Request new order |
| NO_RIDERS_AVAILABLE | 404 | No online riders | Wait & retry |
| RIDER_NOT_FOUND | 404 | Selected rider doesn't exist | Choose different rider |
| INVALID_ACTION | 400 | Action not "accept"/"reject" | Use valid action |
| INVALID_OTP | 400 | OTP mismatch | Ask customer for OTP |
| UNAUTHORIZED_RIDER | 403 | Order not assigned to rider | Verify rider ID |
| MISSING_RIDER_ID | 400 | Rider ID required | Provide rider ID |
| SERVER_ERROR | 500 | Internal server error | Retry or contact support |

---

## 📝 Request/Response Examples {#examples}

### Example 1: Complete Order Flow

```
STEP 1: Admin sends alert
POST /api/method/sindhiapp.Rider.rider_order_assignment.alert_to_rider
{
  "order_id": "ORD-1001",
  "rider_selection_type": "all"
}
✅ Response: Alert sent to 5 riders

STEP 2: Rider receives FCM notification
- Title: "New Order Assignment"
- Message: "New order ORD-1001 available for pickup"
- Data: { order_id, pickup_address, items, amount, etc. }

STEP 3: Rider clicks "Accept"
POST /api/method/sindhiapp.Rider.rider_order_assignment.respond_to_order
{
  "order_id": "ORD-1001",
  "rider_id": "RIDER-100",
  "action": "accept"
}
✅ Response: Assigned! OTP: 7342

STEP 4: Rider fetches order details
GET /api/method/sindhiapp.Rider.rider_order_assignment.get_order_details?order_id=ORD-1001
✅ Response: Full order details with OTP

STEP 5: Rider delivers and completes
POST /api/method/sindhiapp.Rider.rider_order_assignment.complete_order
{
  "order_id": "ORD-1001",
  "rider_id": "RIDER-100",
  "otp": "7342"
}
✅ Response: Order delivered!
```

---

## 🧪 cURL Testing Guide {#curl_guide}

### Prerequisites

```bash
# Get your API token
# Go to Frappe Desk > User > Your User
# Scroll to "API Token" section and generate/copy token

export TOKEN="your_api_token_here"
export SERVER="http://localhost:8000"
```

### Test 1: Admin Alerts All Riders

```bash
curl -X POST "$SERVER/api/method/sindhiapp.Rider.rider_order_assignment.alert_to_rider" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "order_id": "ORD-001",
    "rider_selection_type": "all"
  }'
```

**Expected Response:**
```json
{
  "message": "Alert sent to 3 rider(s)",
  "status": true,
  "data": {
    "riders_alerted": 3,
    "riders_list": ["RIDER-001", "RIDER-002", "RIDER-003"]
  }
}
```

---

### Test 2: Rider Accepts Order

```bash
curl -X POST "$SERVER/api/method/sindhiapp.Rider.rider_order_assignment.respond_to_order" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "order_id": "ORD-001",
    "rider_id": "RIDER-001",
    "action": "accept"
  }'
```

**Expected Response:**
```json
{
  "message": "Order assigned successfully",
  "status": true,
  "data": {
    "assigned_rider": "RIDER-001",
    "delivery_otp": "5834",
    "status": "Out For Delivery"
  }
}
```

---

### Test 3: Rider Gets Order Details

```bash
curl -X GET "$SERVER/api/method/sindhiapp.Rider.rider_order_assignment.get_order_details?order_id=ORD-001" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json"
```

---

### Test 4: Rider Completes Order with OTP

```bash
curl -X POST "$SERVER/api/method/sindhiapp.Rider.rider_order_assignment.complete_order" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "order_id": "ORD-001",
    "rider_id": "RIDER-001",
    "otp": "5834"
  }'
```

**Expected Response:**
```json
{
  "message": "Order delivered successfully",
  "status": true,
  "data": {
    "status": "Delivered",
    "completed_at": "2026-04-16 14:35:22"
  }
}
```

---

### Test 5: Rider Rejects Order

```bash
curl -X POST "$SERVER/api/method/sindhiapp.Rider.rider_order_assignment.respond_to_order" \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "order_id": "ORD-001",
    "rider_id": "RIDER-002",
    "action": "reject"
  }'
```

---

## 🔒 Security & Validation Rules

1. **Order Locking**: Only first rider to accept gets the order
2. **OTP Verification**: Required to mark order as delivered
3. **Rider Status**: Only ONLINE riders receive alerts
4. **Authorization**: Rider can only complete orders assigned to them
5. **Audit Trail**: All actions logged in Order Rider Logs

---

## 🔧 Configuration

### FCM Server Key

Set in **Desk > Store Settings**:
- Field: `fcm_server_key`
- Get from: Firebase Console > Project Settings > Service Accounts

### Notification Customization

Customize FCM messages in:
- `send_fcm_notification()` in `rider_order_assignment.py`

---

## 📊 Database Schema

### Order Doctype (New Fields)

| Field | Type | Description |
|-------|------|-------------|
| assigned_rider | Link (Rider) | Rider assigned to order |
| delivery_otp | String | 4-digit OTP |
| rider_accepted_at | Datetime | When rider accepted |
| delivery_completed_at | Datetime | When order delivered |
| order_alert_sent_at | Datetime | When alert was sent |
| order_alert_sent_to_riders | Text | List of alerted riders |

### Order Rider Logs Table

| Field | Type | Description |
|-------|------|-------------|
| order_id | Link (Order) | Order reference |
| rider_id | Link (Rider) | Rider reference |
| action | Select | alerted/accepted/rejected/completed |
| timestamp | Datetime | Action timestamp |
| notes | Text | Notes |
| rejection_reason | Select | Reason for rejection |

---

## 🎯 Integration Checklist for App Developer

- [ ] Implement FCM listener to receive order notifications
- [ ] Create "Accept/Reject" popup in rider app
- [ ] Show order details after accept
- [ ] Implement OTP entry screen
- [ ] Call complete_order API with OTP
- [ ] Handle error responses (ORDER_ALREADY_ASSIGNED, INVALID_OTP, etc.)
- [ ] Show loading indicators during API calls
- [ ] Retry logic for network failures
- [ ] Logout/login flow with token storage
- [ ] Test with provided cURL commands

---

## ❓ FAQ

**Q: What if multiple riders accept simultaneously?**
A: Order locking prevents race conditions. First COMMIT wins. Others get ORDER_ALREADY_ASSIGNED error.

**Q: Can admin re-alert if no rider accepts?**
A: Yes! This is a "Re-alert Riders" button on the order form (visible if order still in progress && no acceptance yet).

**Q: How long is OTP valid?**
A: OTP is valid for the entire delivery period. No auto-expiry. Admin can regenerate if needed.

**Q: What to do if rider goes offline during delivery?**
A: Order remains assigned. Rider can still complete if they come back online with valid OTP.

**Q: Is payment collected by rider or admin?**
A: Payment mode is set during order creation (COD/Prepaid). Rider just verifies OTP and delivers.

---

## 📞 Support

For API integration issues, contact the development team with:
1. API endpoint called
2. Full request body
3. Full response received
4. Timestamp of the issue
5. Order/Rider IDs involved

