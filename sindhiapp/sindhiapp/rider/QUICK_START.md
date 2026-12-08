# 🚀 Rider App - Quick Reference for App Developer

## Two APIs Ready to Use

### 1️⃣ Send OTP
```
POST /api/method/sindhiapp.Rider.rider_api.send_otp_rider

Request:
{
  "mobile": "9876543210",
  "fcm_token": "optional-token"
}

Response:
{
  "type": "success",
  "message": "OTP sent successfully",
  "status": "success"
}
```

### 2️⃣ Verify OTP
```
POST /api/method/sindhiapp.Rider.rider_api.verify_otp_rider

Request:
{
  "otp": "1234",
  "mobile": "9876543210",
  "fcm_token": "optional-token"
}

Response (New Rider):
{
  "type": "success",
  "message": "OTP verified successfully",
  "existing": false,
  "rider_id": ""
}

Response (Existing Rider):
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

---

## 🧪 Test Immediately

**Test Number:** `9870567441`
**Test OTP:** `8989`

```bash
# Step 1: Send OTP
curl -X POST http://localhost:8000/api/method/sindhiapp.Rider.rider_api.send_otp_rider \
  -H "Content-Type: application/json" \
  -d '{"mobile": "9870567441"}'

# Step 2: Verify OTP
curl -X POST http://localhost:8000/api/method/sindhiapp.Rider.rider_api.verify_otp_rider \
  -H "Content-Type: application/json" \
  -d '{"otp": "8989", "mobile": "9870567441"}'
```

---

## 📁 File Locations

- **APIs:** `sindhiapp/Rider/rider_api.py`
- **Full Docs:** `sindhiapp/Rider/API_DOCUMENTATION.md`
- **Test Guide:** `sindhiapp/Rider/CURL_TESTING_GUIDE.md`
- **Detailed Info:** `sindhiapp/Rider/IMPLEMENTATION_SUMMARY.md`

---

## ⚡ Key Features

✅ Phone number login (no password)
✅ 4-digit OTP via SMS
✅ Auto rider profile creation
✅ FCM token for push notifications
✅ Rate limited (7 OTP/day)
✅ Visible in admin desk
✅ Session-based (no token needed)

---

## 🔑 Important Notes

1. **No authentication token** - APIs are whitelist(), accessible from app
2. **Test number always works** - Use `9870567441` + OTP `8989` for development
3. **FCM token optional** - But needed for push notifications
4. **Admin can see riders** - In Frappe Desk under "Rider" menu
5. **Rider profile auto-created** - On first OTP send

---

## 📱 App Developer Quick Steps

1. Copy the two API URLs above
2. Test with CURL commands
3. Implement in your app using the same pattern as customer OTP
4. Use test number `9870567441` for testing
5. Share rider_id from verify response with backend for orders/tracking

---

**Ready?** Go to `sindhiapp/Rider/CURL_TESTING_GUIDE.md` and test now! 🎉
