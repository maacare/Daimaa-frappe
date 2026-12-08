# Rider Authentication APIs

## Overview
Two APIs for rider phone number-based login using OTP verification. Identical to customer authentication flow but specific to riders.

## API Endpoints

### 1. send_otp_rider
**Endpoint:** `POST /api/method/sindhiapp.Rider.rider_api.send_otp_rider`

**Purpose:** Send OTP to rider's mobile number

**Parameters:**
- `mobile` (string, required): Rider's 10-digit mobile number
- `fcm_token` (string, optional): Firebase Cloud Messaging token for push notifications

**Request Example:**
```javascript
fetch('/api/method/sindhiapp.Rider.rider_api.send_otp_rider', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'X-Frappe-CSRF-Token': frappe.csrf_token
  },
  body: JSON.stringify({
    mobile: '9876543210',
    fcm_token: 'eJwt32FuwjAM/BXLZ0hsQ0IhTbtJU7dIU6Xtwj...'
  })
})
```

**Response Success:**
```json
{
  "type": "success",
  "message": "OTP sent successfully",
  "status": "success"
}
```

**Response Error:**
```json
{
  "type": "error",
  "message": "Invalid mobile number.",
  "status": "error"
}
```

**Behavior:**
- Creates a new Rider record if mobile number doesn't exist
- Updates FCM token if provided
- Limits OTP requests to 7 per day (prevents spam)
- OTP valid for 1 minute
- Test number: `9870567441` always gets OTP `8989` immediately
- Stores OTP in `Rider OTP Logs` doctype

---

### 2. verify_otp_rider
**Endpoint:** `POST /api/method/sindhiapp.Rider.rider_api.verify_otp_rider`

**Purpose:** Verify OTP entered by rider and return rider data

**Parameters:**
- `otp` (string, required): 4-digit OTP entered by rider
- `mobile` (string, required): Rider's 10-digit mobile number
- `fcm_token` (string, optional): Firebase Cloud Messaging token

**Request Example:**
```javascript
fetch('/api/method/sindhiapp.Rider.rider_api.verify_otp_rider', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
    'X-Frappe-CSRF-Token': frappe.csrf_token
  },
  body: JSON.stringify({
    otp: '1234',
    mobile: '9876543210',
    fcm_token: 'eJwt32FuwjAM/BXLZ0hsQ0IhTbtJU7dIU6Xtwj...'
  })
})
```

**Response Success (Existing Rider):**
```json
{
  "type": "success",
  "message": "OTP verified successfully",
  "existing": true,
  "rider_id": "RIDER-001",
  "rider_data": {
    "rider_id": "RIDER-001",
    "full_name": "John Doe",
    "email": "john@example.com"
  }
}
```

**Response Success (New Rider):**
```json
{
  "type": "success",
  "message": "OTP verified successfully",
  "existing": false,
  "rider_id": ""
}
```

**Response Error:**
```json
{
  "type": "error",
  "message": "Error verifying OTP",
  "error": "OTP not verified",
  "existing": false
}
```

**Behavior:**
- Returns `existing: true` if rider already had profile data
- Returns rider details (name, email) only if existing rider
- Updates FCM token for push notifications
- Marks OTP as verified in `Rider OTP Logs`
- Test number verification: mobile=`9870567441`, otp=`8989` always succeeds

---

## Admin Dashboard Integration

Admins can view and manage riders from the Desk:
1. Navigate to **Rider** doctype in Desk
2. View list of all riders with:
   - Mobile Number
   - Full Name
   - Email
   - Status (Active/Inactive/Suspended)
   - FCM Token
   - Joining Date
3. Edit rider details as needed

## Implementation Notes

1. **OTP Validation:**
   - MSG91 API used for OTP delivery
   - OTP expires in 1 minute
   - 7 attempts per day limit

2. **Database Storage:**
   - Rider records stored in `Rider` doctype
   - OTP history in `Rider OTP Logs` (for auditing)
   - Supports 10-digit Indian mobile numbers

3. **Mobile App Integration:**
   - No authentication token required (session-based like customer app)
   - Auto-fetch OTP on Android using SMS Retriever API
   - FCM token essential for push notifications

4. **Error Handling:**
   - Invalid mobile format returns error
   - OTP limit exceeded returns specific error
   - All errors logged in Frappe error logs

## Test Cases

**Test Mobile Number:** `9870567441`
- send_otp_rider: Always succeeds, returns `{"type": "success"}`
- verify_otp_rider: Requires OTP `8989`, returns verified response

## API URL Pattern
```
POST /api/method/sindhiapp.Rider.rider_api.{function_name}
```

All APIs whitelist with `@frappe.whitelist()` - accessible from mobile app without token.
