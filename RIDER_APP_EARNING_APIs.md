# Rider App - Earning History APIs

Documentation for week-wise and day-wise earning APIs for the Rider Mobile App.

**Base URL:** `https://your-domain.com` or `http://localhost:8000`

---

## 📱 API 1: Week-Wise Earnings History

Get earning history for last N weeks with complete breakdown (Images 1 & 2).

### **Endpoint**
```
GET /api/method/sindhiapp.rider.rider_earnings_api.get_rider_week_wise_earnings
```

### **Parameters**
| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `rider_id` | String | Yes | - | Rider ID (e.g., RIDER-001) |
| `num_weeks` | Integer | No | 4 | Number of past weeks to fetch |

### **CURL Example**

```bash
# Get last 4 weeks earnings
curl -X GET "http://localhost:8000/api/method/sindhiapp.rider.rider_earnings_api.get_rider_week_wise_earnings?rider_id=RIDER-001&num_weeks=4" \
  -H "Content-Type: application/json"

# Get last 10 weeks earnings
curl -X GET "http://localhost:8000/api/method/sindhiapp.rider.rider_earnings_api.get_rider_week_wise_earnings?rider_id=RIDER-001&num_weeks=10" \
  -H "Content-Type: application/json"
```

### **Production CURL**
```bash
curl -X GET "https://your-domain.com/api/method/sindhiapp.rider.rider_earnings_api.get_rider_week_wise_earnings?rider_id=RIDER-001&num_weeks=4" \
  -H "Content-Type: application/json" \
  -H "Authorization: token YOUR_API_TOKEN"
```

### **Response Example**

```json
{
  "type": "success",
  "data": {
    "payout_schedule": {
      "week_start_day": "Monday",
      "week_end_day": "Sunday",
      "payout_start_time": "00:00:00",
      "payout_end_time": "23:59:00"
    },
    "current_week": {
      "week_number": 17,
      "week_label": "Week 17 (20 - 26 Apr)",
      "week_start_date": "2026-04-20",
      "week_end_date": "2026-04-26",
      "total_earned": 3450,
      "fixed_amount": 100,
      "incentives": 442,
      "per_km_earning": 1000,
      "spr_bonus": 100,
      "rating_bonus": 100,
      "refer_earn": 1000,
      "deductions": 0,
      "total_deliveries": 72,
      "total_distance_km": 127.5,
      "ontime_deliveries": 65,
      "is_current_week": true
    },
    "weeks": [
      {
        "week_number": 17,
        "week_label": "Week 17 (20 - 26 Apr)",
        "week_start_date": "2026-04-20",
        "week_end_date": "2026-04-26",
        "total_earned": 3450,
        "fixed_amount": 100,
        "incentives": 442,
        "per_km_earning": 1000,
        "spr_bonus": 100,
        "rating_bonus": 100,
        "refer_earn": 1000,
        "deductions": 0,
        "total_deliveries": 72,
        "total_distance_km": 127.5,
        "ontime_deliveries": 65,
        "is_current_week": true
      },
      {
        "week_number": 16,
        "week_label": "Week 16 (13 - 19 Apr)",
        "week_start_date": "2026-04-13",
        "week_end_date": "2026-04-19",
        "total_earned": 2850,
        "fixed_amount": 100,
        "incentives": 350,
        "per_km_earning": 850,
        "spr_bonus": 80,
        "rating_bonus": 80,
        "refer_earn": 800,
        "deductions": 0,
        "total_deliveries": 58,
        "total_distance_km": 105.2,
        "ontime_deliveries": 52,
        "is_current_week": false
      }
    ],
    "rider_id": "RIDER-001"
  }
}
```

### **Mobile App Usage (React Native / Flutter)**

**React Native / JavaScript:**
```javascript
// Fetch week-wise earnings
async function fetchWeekWiseEarnings(riderId, numWeeks = 4) {
  try {
    const response = await fetch(
      `https://your-domain.com/api/method/sindhiapp.rider.rider_earnings_api.get_rider_week_wise_earnings?rider_id=${riderId}&num_weeks=${numWeeks}`,
      {
        method: 'GET',
        headers: {
          'Content-Type': 'application/json',
          // 'Authorization': `token ${apiToken}` // If authentication required
        }
      }
    );
    
    const result = await response.json();
    
    if (result.type === 'success') {
      const { payout_schedule, current_week, weeks } = result.data;
      
      // Display week tabs
      weeks.forEach(week => {
        console.log(`Week ${week.week_number}: ₹${week.total_earned}`);
      });
      
      // Display current week summary
      console.log(`You have Earned ₹${current_week.total_earned} in this week`);
      console.log(`Fixed Amount: ₹${current_week.fixed_amount}`);
      console.log(`Incentive: ₹${current_week.incentives}`);
      console.log(`Per KM: ₹${current_week.per_km_earning}`);
      console.log(`SPR Bonus: ₹${current_week.spr_bonus}`);
      console.log(`Rating Bonus: ₹${current_week.rating_bonus}`);
      console.log(`Refer Earn: ₹${current_week.refer_earn}`);
      
      return result.data;
    } else {
      console.error('Error:', result.message);
    }
  } catch (error) {
    console.error('API Error:', error);
  }
}

// Usage
fetchWeekWiseEarnings('RIDER-001', 4);
```

**Flutter / Dart:**
```dart
import 'dart:convert';
import 'package:http/http.dart' as http;

Future<Map<String, dynamic>?> fetchWeekWiseEarnings(String riderId, {int numWeeks = 4}) async {
  try {
    final url = Uri.parse(
      'https://your-domain.com/api/method/sindhiapp.rider.rider_earnings_api.get_rider_week_wise_earnings'
    ).replace(queryParameters: {
      'rider_id': riderId,
      'num_weeks': numWeeks.toString(),
    });
    
    final response = await http.get(
      url,
      headers: {
        'Content-Type': 'application/json',
        // 'Authorization': 'token YOUR_API_TOKEN', // If required
      },
    );
    
    if (response.statusCode == 200) {
      final result = json.decode(response.body);
      
      if (result['type'] == 'success') {
        final data = result['data'];
        final currentWeek = data['current_week'];
        final weeks = data['weeks'] as List;
        
        // Display data
        print('You have Earned ₹${currentWeek['total_earned']} in this week');
        print('Total Deliveries: ${currentWeek['total_deliveries']}');
        
        return data;
      } else {
        print('Error: ${result['message']}');
      }
    }
  } catch (e) {
    print('API Error: $e');
  }
  return null;
}

// Usage
fetchWeekWiseEarnings('RIDER-001', numWeeks: 4);
```

---

## 📅 API 2: Day-Wise Earnings Breakdown

Get daily earnings breakdown for a specific week (Image 3).

### **Endpoint**
```
GET /api/method/sindhiapp.rider.rider_earnings_api.get_rider_day_wise_earnings
```

### **Parameters**
| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `rider_id` | String | Yes | - | Rider ID (e.g., RIDER-001) |
| `week_number` | Integer | No | Current week | Week number (1-52) |
| `year` | Integer | No | Current year | Year (e.g., 2026) |

### **CURL Examples**

```bash
# Get current week's day-wise earnings
curl -X GET "http://localhost:8000/api/method/sindhiapp.rider.rider_earnings_api.get_rider_day_wise_earnings?rider_id=RIDER-001" \
  -H "Content-Type: application/json"

# Get specific week's day-wise earnings (Week 16 of 2026)
curl -X GET "http://localhost:8000/api/method/sindhiapp.rider.rider_earnings_api.get_rider_day_wise_earnings?rider_id=RIDER-001&week_number=16&year=2026" \
  -H "Content-Type: application/json"

# Get Week 17 of 2026
curl -X GET "http://localhost:8000/api/method/sindhiapp.rider.rider_earnings_api.get_rider_day_wise_earnings?rider_id=RIDER-001&week_number=17&year=2026" \
  -H "Content-Type: application/json"
```

### **Production CURL**
```bash
curl -X GET "https://your-domain.com/api/method/sindhiapp.rider.rider_earnings_api.get_rider_day_wise_earnings?rider_id=RIDER-001&week_number=17&year=2026" \
  -H "Content-Type: application/json" \
  -H "Authorization: token YOUR_API_TOKEN"
```

### **Response Example**

```json
{
  "type": "success",
  "data": {
    "payout_schedule": {
      "week_start_day": "Monday",
      "week_end_day": "Sunday"
    },
    "week_info": {
      "week_number": 17,
      "week_start_date": "2026-04-20",
      "week_end_date": "2026-04-26",
      "total_deliveries": 72,
      "total_km": "127.5 KM",
      "base_pay_per_km": 4
    },
    "daily_earnings": [
      {
        "date": "23 Apr 2026",
        "day": "Thursday",
        "deliveries": 12,
        "distance_km": "38.5 KM",
        "ontime_deliveries": 11,
        "amount": 720
      },
      {
        "date": "22 Apr 2026",
        "day": "Wednesday",
        "deliveries": 14,
        "distance_km": "42 KM",
        "ontime_deliveries": 13,
        "amount": 720
      },
      {
        "date": "21 Apr 2026",
        "day": "Tuesday",
        "deliveries": 10,
        "distance_km": "28 KM",
        "ontime_deliveries": 9,
        "amount": 480
      },
      {
        "date": "20 Apr 2026",
        "day": "Monday",
        "deliveries": 11,
        "distance_km": "32 KM",
        "ontime_deliveries": 10,
        "amount": 580
      }
    ],
    "rider_id": "RIDER-001"
  }
}
```

### **Mobile App Usage**

**React Native / JavaScript:**
```javascript
// Fetch day-wise earnings for current week
async function fetchDayWiseEarnings(riderId, weekNumber = null, year = null) {
  try {
    let url = `https://your-domain.com/api/method/sindhiapp.rider.rider_earnings_api.get_rider_day_wise_earnings?rider_id=${riderId}`;
    
    if (weekNumber && year) {
      url += `&week_number=${weekNumber}&year=${year}`;
    }
    
    const response = await fetch(url, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
      }
    });
    
    const result = await response.json();
    
    if (result.type === 'success') {
      const { week_info, daily_earnings } = result.data;
      
      // Display week summary
      console.log(`Total Delivery: ${week_info.total_deliveries}`);
      console.log(`Total KM: ${week_info.total_km}`);
      
      // Display daily breakdown
      daily_earnings.forEach(day => {
        console.log(`${day.date} ${day.day}: ₹${day.amount}`);
        console.log(`  ${day.deliveries} deliveries • ${day.distance_km}`);
      });
      
      return result.data;
    } else {
      console.error('Error:', result.message);
    }
  } catch (error) {
    console.error('API Error:', error);
  }
}

// Usage
// Current week
fetchDayWiseEarnings('RIDER-001');

// Specific week
fetchDayWiseEarnings('RIDER-001', 17, 2026);
```

**Flutter / Dart:**
```dart
Future<Map<String, dynamic>?> fetchDayWiseEarnings(
  String riderId, {
  int? weekNumber,
  int? year,
}) async {
  try {
    final queryParams = <String, String>{'rider_id': riderId};
    
    if (weekNumber != null) {
      queryParams['week_number'] = weekNumber.toString();
    }
    if (year != null) {
      queryParams['year'] = year.toString();
    }
    
    final url = Uri.parse(
      'https://your-domain.com/api/method/sindhiapp.rider.rider_earnings_api.get_rider_day_wise_earnings'
    ).replace(queryParameters: queryParams);
    
    final response = await http.get(
      url,
      headers: {'Content-Type': 'application/json'},
    );
    
    if (response.statusCode == 200) {
      final result = json.decode(response.body);
      
      if (result['type'] == 'success') {
        final data = result['data'];
        final weekInfo = data['week_info'];
        final dailyEarnings = data['daily_earnings'] as List;
        
        // Display summary
        print('Total Delivery: ${weekInfo['total_deliveries']}');
        print('Total KM: ${weekInfo['total_km']}');
        
        // Display daily data
        for (var day in dailyEarnings) {
          print('${day['date']} ${day['day']}: ₹${day['amount']}');
          print('  ${day['deliveries']} deliveries • ${day['distance_km']}');
        }
        
        return data;
      }
    }
  } catch (e) {
    print('API Error: $e');
  }
  return null;
}

// Usage
// Current week
fetchDayWiseEarnings('RIDER-001');

// Specific week
fetchDayWiseEarnings('RIDER-001', weekNumber: 17, year: 2026);
```

---

## 🔧 Postman Collection

### **Import into Postman**

1. Create new Collection: "Rider Earning APIs"
2. Add Request 1: "Week-Wise Earnings"
3. Add Request 2: "Day-Wise Earnings"

### **Request 1: Week-Wise Earnings**

```
Name: Get Week-Wise Earnings
Method: GET
URL: {{base_url}}/api/method/sindhiapp.rider.rider_earnings_api.get_rider_week_wise_earnings
Params:
  - rider_id: RIDER-001
  - num_weeks: 4

Headers:
  - Content-Type: application/json
  - Authorization: token {{api_token}} (if required)

Tests (JavaScript):
pm.test("Status code is 200", function() {
    pm.response.to.have.status(200);
});

pm.test("Response is success", function() {
    var jsonData = pm.response.json();
    pm.expect(jsonData.type).to.eql("success");
});

pm.test("Has current week data", function() {
    var jsonData = pm.response.json();
    pm.expect(jsonData.data.current_week).to.exist;
    pm.expect(jsonData.data.current_week.total_earned).to.be.a('number');
});
```

### **Request 2: Day-Wise Earnings**

```
Name: Get Day-Wise Earnings
Method: GET
URL: {{base_url}}/api/method/sindhiapp.rider.rider_earnings_api.get_rider_day_wise_earnings
Params:
  - rider_id: RIDER-001
  - week_number: 17 (optional)
  - year: 2026 (optional)

Headers:
  - Content-Type: application/json
  - Authorization: token {{api_token}} (if required)

Tests (JavaScript):
pm.test("Status code is 200", function() {
    pm.response.to.have.status(200);
});

pm.test("Response is success", function() {
    var jsonData = pm.response.json();
    pm.expect(jsonData.type).to.eql("success");
});

pm.test("Has daily earnings", function() {
    var jsonData = pm.response.json();
    pm.expect(jsonData.data.daily_earnings).to.be.an('array');
});
```

### **Environment Variables for Postman**

```json
{
  "name": "Rider App Development",
  "values": [
    {
      "key": "base_url",
      "value": "http://localhost:8000",
      "enabled": true
    },
    {
      "key": "api_token",
      "value": "your_api_token_here",
      "enabled": true
    }
  ]
}

{
  "name": "Rider App Production",
  "values": [
    {
      "key": "base_url",
      "value": "https://your-domain.com",
      "enabled": true
    },
    {
      "key": "api_token",
      "value": "production_api_token",
      "enabled": true
    }
  ]
}
```

---

## 📝 Important Notes

### **Week Configuration**
- Both APIs use **Payout Schedule Settings** configured in Payout Management
- Week start/end days are configurable (Monday-Sunday, Wednesday-Tuesday, etc.)
- Week calculations respect your configured schedule

### **Authentication**
- APIs use `@frappe.whitelist(allow_guest=True)` - accessible without login
- For production, add authentication token in headers:
  ```
  Authorization: token YOUR_API_TOKEN
  ```

### **Data Source**
- Deliveries from: `tabDelivery_History`
- Pay settings from: `tabRider Pay Settings`
- Bonuses from: `tabRider Earnings`
- Week schedule from: `tabPayout Schedule Settings`

### **Date Filtering**
- Uses `COALESCE(completed_at, created_at)` for delivery dates
- Only counts deliveries with `status = 'Completed'`
- Week boundaries based on your configured week start day

### **Error Handling**
```json
{
  "type": "error",
  "message": "Error description here"
}
```

---

## 🚀 Quick Start Testing

### **1. Test with CURL (Local Development)**
```bash
# Week-wise earnings
curl "http://localhost:8000/api/method/sindhiapp.rider.rider_earnings_api.get_rider_week_wise_earnings?rider_id=RIDER-001&num_weeks=4"

# Day-wise earnings
curl "http://localhost:8000/api/method/sindhiapp.rider.rider_earnings_api.get_rider_day_wise_earnings?rider_id=RIDER-001"
```

### **2. Test with Postman**
- Import collection from above
- Set `base_url` to your server
- Run requests

### **3. Test with Browser**
```
http://localhost:8000/api/method/sindhiapp.rider.rider_earnings_api.get_rider_week_wise_earnings?rider_id=RIDER-001&num_weeks=4
```

---

## 📊 Expected Response Structure

### Week-Wise API Response Fields:
- `payout_schedule`: Week configuration from Payout Management
- `current_week`: Current week's complete earnings breakdown
- `weeks[]`: Array of all weeks with earnings
  - `week_number`: ISO week number
  - `week_label`: Human-readable label
  - `total_earned`: Total earnings for the week
  - `fixed_amount`: Fixed weekly pay
  - `incentives`: Weekly incentives
  - `per_km_earning`: Distance-based earnings
  - `spr_bonus`: SPR/Shift bonus
  - `rating_bonus`: Rating-based bonus
  - `refer_earn`: Referral earnings
  - `deductions`: Total deductions
  - `total_deliveries`: Number of deliveries
  - `total_distance_km`: Total kilometers
  - `ontime_deliveries`: On-time delivery count

### Day-Wise API Response Fields:
- `payout_schedule`: Week configuration
- `week_info`: Week summary stats
  - `week_number`: Week number
  - `total_deliveries`: Week total
  - `total_km`: Week distance
- `daily_earnings[]`: Array of daily records
  - `date`: Human-readable date
  - `day`: Day name (Monday, Tuesday, etc.)
  - `deliveries`: Delivery count
  - `distance_km`: Distance covered
  - `ontime_deliveries`: On-time count
  - `amount`: Earnings for the day

---

**Generated:** April 23, 2026  
**Version:** 1.0  
**APIs Location:** `sindhiapp/sindhiapp/rider/rider_earnings_api.py`
