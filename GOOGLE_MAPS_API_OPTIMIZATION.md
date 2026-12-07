# Google Maps API Cost Optimization Guide

## Overview

The location API now implements a **3-layer caching and rate limiting strategy** to significantly reduce Google Maps API costs.

```
User Request
    ↓
Rate Limit Check (Reject if exceeded)
    ↓
Redis Cache (Fast - <10ms, 7 days)
    ↓
Database Cache (Medium - 50-100ms, persistent)
    ↓
Google API Call (Expensive, last resort)
    ↓
Cache Results → Redis → Database
```

## Cost Reduction Strategy

### Layer 1: Rate Limiting
- **Normal APIs**: 100 requests/hour per user
- **Autocomplete**: 10 requests/minute per user (aggressive)
- Prevents excessive API hits from same user

### Layer 2: Redis Cache (In-Memory)
- **Speed**: <10ms response time
- **TTL**: 7 days
- **Cost**: $0 (no API call)
- Ideal for repeated queries within same session

### Layer 3: Database Cache (Persistent)
- **Speed**: 50-100ms response time
- **TTL**: 7 days
- **Cost**: $0 (no API call)
- Survives server restarts, benefits multiple users
- Hits count tracked for analytics

### Layer 4: Google API Call
- **Speed**: 500ms-2s
- **Cost**: Actual API charges (see pricing below)
- Only called if not found in cache

## Google Maps API Pricing

| API | Cost per Request | Result |
|-----|------------------|--------|
| Reverse Geocoding | $5 (SKU: Geocoding) | 1 query = $5 |
| Place Autocomplete | $2.80 + $0.30 | 1 query = ~$2-3 |
| Place Details | $0.03 | 1 query = $0.03 |

**Example Savings:**
```
Without optimization:
- User searches for address 10 times in 1 hour = 10 × $2 = $20

With optimization:
- First search: $2 (Google API)
- 9 subsequent searches: $0 (from cache)
- Total: $2 (90% cost reduction!)
```

## Setup Instructions

### 1. Create Database Caches

```bash
bench execute sindhiapp.sindhiapp.location_api.create_cache_doctypes
```

Or manually:
- Create `Google Geo Cache` doctype
- Create `Google Maps API Usage` doctype

### 2. Enable Caching in site_config.json

```json
{
  "google_maps_api_key": "YOUR_API_KEY",
  "google_api_cache_enabled": true,
  "google_api_rate_limit_enabled": true
}
```

### 3. Verify in Redis

```bash
# Check cache keys
redis-cli KEYS "google_geo_cache:*"

# Check rate limit keys
redis-cli KEYS "google_api_ratelimit:*"
```

## API Usage Examples

### Reverse Geocoding (Locate Me)

```python
# First call - hits Google (cost: $5)
result = frappe.call('sindhiapp.sindhiapp.location_api.detect_address',
    args={'lat': 28.6139, 'lng': 77.2090})
# Response includes: cache_source: "google"

# Second call - from Redis cache (cost: $0)
result = frappe.call('sindhiapp.sindhiapp.location_api.detect_address',
    args={'lat': 28.6139, 'lng': 77.2090})
# Response includes: cache_source: "redis"
```

### Autocomplete Search

```python
# First call - hits Google (cost: $2-3)
result = frappe.call('sindhiapp.sindhiapp.location_api.address_autocomplete',
    args={'query': 'delhi', 'country_code': 'in'})
# Response includes: cache_source: "google"

# Rate limit: 10 requests/minute
# If exceeded: returns error with reset_in_seconds
```

### Place Details

```python
# First call - hits Google (cost: $0.03)
result = frappe.call('sindhiapp.sindhiapp.location_api.get_place_details',
    args={'place_id': 'ChIJ1234567890...'})
# Response includes: cache_source: "google"

# Second call - from database cache (cost: $0)
```

## Monitoring & Analytics

### Check Cache Hit Rate

```sql
-- SQL query to check cache performance
SELECT
  api_type,
  cache_source,
  COUNT(*) as requests,
  ROUND(SUM(CASE WHEN cache_source != 'google' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 2) as cache_hit_percent,
  SUM(CASE WHEN cache_source = 'google' THEN cost_units ELSE 0 END) as total_cost
FROM `tabGoogle Maps API Usage`
WHERE timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY)
GROUP BY api_type, cache_source;
```

### Expected Results

With proper caching:
- **Cache Hit Rate**: >80-90% after first week
- **Cost Reduction**: 85-95% reduction in API costs
- **Response Time**: <100ms average (vs 1-2sec without cache)

## Clearing Cache

### Clear all Google API Cache

```python
frappe.db.delete("Google Geo Cache")
frappe.db.delete("Google Maps API Usage")

# Also clear Redis cache
redis_conn = frappe.cache()
redis_conn.delete_many(['google_geo_cache:*', 'google_api_ratelimit:*'])
```

### Clear specific cache type

```python
# Clear only address cache
frappe.db.delete("Google Geo Cache", {"data_type": "address"})

# Clear only autocomplete cache
frappe.db.delete("Google Geo Cache", {"data_type": "autocomplete"})
```

## Rate Limit Details

### Normal Rate Limit (Reverse Geocoding, Place Details)
- **Window**: 1 hour
- **Max**: 100 requests per user

### Aggressive Rate Limit (Autocomplete)
- **Window**: 1 minute
- **Max**: 10 requests per user
- Applied to autocomplete since users type multiple queries quickly

### Rate Limit Response

```json
{
  "status": false,
  "message": "Rate limit exceeded. Please try again later.",
  "data": {
    "reset_in_seconds": 1234
  }
}
```

## Configuration Constants

Edit in `location_api.py`:

```python
GOOGLE_API_CACHE_EXPIRY = 86400 * 7  # 7 days
RATE_LIMIT_WINDOW = 3600  # 1 hour
RATE_LIMIT_MAX_REQUESTS = 100  # per hour
RATE_LIMIT_AGGRESSIVE_WINDOW = 60  # 1 minute
RATE_LIMIT_AGGRESSIVE_MAX = 10  # per minute
```

## Troubleshooting

### Cache Not Working

1. Check Redis connection:
   ```bash
   redis-cli ping  # Should return PONG
   ```

2. Check database DocTypes exist:
   ```bash
   frappe eval "frappe.db.table_exists('Google Geo Cache')"
   ```

3. Enable logging:
   ```python
   frappe.logger.setLevel('DEBUG')
   ```

### Rate Limit Too Strict

Adjust in `location_api.py`:
```python
RATE_LIMIT_MAX_REQUESTS = 200  # Increase from 100
RATE_LIMIT_AGGRESSIVE_MAX = 20  # Increase from 10
```

## Cache Statistics Report

To view cache effectiveness:

1. **In Bench CLI:**
   ```python
   frappe eval """
   import frappe
   from frappe.utils import now_datetime
   from datetime import timedelta

   # Last 7 days stats
   data = frappe.db.sql('''
     SELECT api_type, cache_source, COUNT(*) as count,
            SUM(cost_units) as cost
     FROM `tabGoogle Maps API Usage`
     WHERE timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY)
     GROUP BY api_type, cache_source
   ''', as_dict=True)

   for row in data:
     print(row)
   """
   ```

2. **Create Report in Frappe:**
   - Go to Home → Reports → New Report
   - Select "Google Maps API Usage" as doctype
   - Add filters for date range
   - Group by `api_type` and `cache_source`

## Best Practices

1. ✅ **Always use cache**: Responses indicate source (redis/db/google)
2. ✅ **Monitor costs**: Use API Usage report weekly
3. ✅ **Respect rate limits**: Already built-in, but don't disable
4. ✅ **Clear stale cache**: Run cleanup monthly
5. ✅ **Use session tokens**: For related queries (autocomplete → place_details)

```python
# Good flow:
session_token = generate_uuid()  # Generate once per session

# Autocomplete
suggestions = address_autocomplete(query="Delhi", session_token=session_token)

# Get details (same session token)
place_id = suggestions[0]['place_id']
details = get_place_details(place_id, session_token=session_token)
# Google combines these as 1 session = ~$0.30 instead of $2 + $0.03
```

## Summary

**Before optimization:**
- 100 address searches = 100 × $2 = **$200/month**

**After optimization:**
- 100 searches = 10-15 unique × $2 = **$20-30/month**
- **85-95% cost reduction!**

The caching layer transparently handles all optimization. No code changes needed in controllers/views!
