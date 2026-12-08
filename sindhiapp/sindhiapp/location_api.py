# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

"""
Location API Module
==================
This module provides location-based APIs for:
1. Locate Me (Reverse Geocoding) - Auto detect full address from GPS coordinates
2. Address Autocomplete - Suggestions as user types (e.g., Del → Delhi)
3. Real-time Location Tracking - Track user movement like Uber/Zomato

Architecture (Production-level):
================================
Driver App (every 2-3 sec)
    │
    ▼
Frappe API
    │
    ├─ Redis → store latest location (every update - ultra fast)
    │
    ├─ publish_realtime → WebSocket push (every update - instant)
    │
    └─ MariaDB → store every 20-30 sec (periodic history - reduced load)

Redis Keys:
- driver_live_location:{user_id} → JSON with lat, lng, timestamp, etc.
- driver_last_db_save:{user_id} → timestamp of last DB save

Uses Google Maps Platform APIs:
- Geocoding API for reverse geocoding
- Places Autocomplete API for address suggestions
"""

import frappe
import requests
import json
import time
from frappe import _

# ============================================
# Configuration Constants
# ============================================
DB_SAVE_INTERVAL = 20  # Save to database every 20 seconds
REDIS_KEY_EXPIRY = 300  # Redis key expires in 5 minutes (if driver goes offline)

# Google API Optimization Constants
GOOGLE_API_CACHE_EXPIRY = 86400 * 7  # Cache for 7 days
RATE_LIMIT_WINDOW = 3600  # Rate limit window: 1 hour
RATE_LIMIT_MAX_REQUESTS = 100  # Max 100 requests per hour per user
RATE_LIMIT_AGGRESSIVE_WINDOW = 60  # Aggressive: 1 minute
RATE_LIMIT_AGGRESSIVE_MAX = 10  # Max 10 requests per minute


# ============================================
# Redis Helper Functions
# ============================================

def get_redis_connection():
    """
    Get Redis connection from Frappe's cache
    Frappe already has Redis running (redis_cache)
    """
    return frappe.cache()


def set_live_location_redis(user_id, location_data):
    """
    Store live location in Redis
    
    Args:
        user_id (str): Driver/User ID
        location_data (dict): Location data with lat, lng, timestamp, etc.
    """
    redis_conn = get_redis_connection()
    key = f"driver_live_location:{user_id}"
    
    # Store as JSON string
    redis_conn.set_value(key, json.dumps(location_data))
    
    # Set expiry (driver goes offline detection)
    redis_conn.expire(key, REDIS_KEY_EXPIRY)


def get_live_location_redis(user_id):
    """
    Get live location from Redis (ultra fast)
    
    Args:
        user_id (str): Driver/User ID
    
    Returns:
        dict: Location data or None if not found
    """
    redis_conn = get_redis_connection()
    key = f"driver_live_location:{user_id}"
    
    data = redis_conn.get_value(key)
    if data:
        if isinstance(data, str):
            return json.loads(data)
        return data
    return None


def get_last_db_save_time(user_id):
    """
    Get timestamp of last database save for this user
    """
    redis_conn = get_redis_connection()
    key = f"driver_last_db_save:{user_id}"
    
    timestamp = redis_conn.get_value(key)
    if timestamp:
        return float(timestamp)
    return 0


def set_last_db_save_time(user_id):
    """
    Update timestamp of last database save
    """
    redis_conn = get_redis_connection()
    key = f"driver_last_db_save:{user_id}"
    
    redis_conn.set_value(key, str(time.time()))
    redis_conn.expire(key, REDIS_KEY_EXPIRY)


def get_google_maps_api_key():
    """
    Get Google Maps API key from site_config.json
    Store your API key in site_config.json as:
    "google_maps_api_key": "YOUR_API_KEY"
    """
    api_key = frappe.conf.get("google_maps_api_key")
    if not api_key:
        frappe.throw(_("Google Maps API key not configured. Please add 'google_maps_api_key' in site_config.json"))
    return api_key


# ============================================
# Google API Optimization Layer
# ============================================

def get_user_identifier():
    """Get user identifier from session for rate limiting and caching"""
    try:
        if frappe.session and frappe.session.user and frappe.session.user != "Guest":
            return frappe.session.user
    except:
        pass

    try:
        return frappe.request.remote_addr or "unknown"
    except:
        return "unknown"


def check_rate_limit(user_id, aggressive=False):
    """
    Check if user has exceeded rate limit.

    Args:
        user_id (str): User identifier
        aggressive (bool): If True, use aggressive limits (10/min), else normal (100/1hr)

    Returns:
        dict: {"allowed": bool, "remaining": int, "reset_in_seconds": int}
    """
    redis_conn = get_redis_connection()

    if aggressive:
        window = RATE_LIMIT_AGGRESSIVE_WINDOW
        max_requests = RATE_LIMIT_AGGRESSIVE_MAX
        limit_type = "aggressive"
    else:
        window = RATE_LIMIT_WINDOW
        max_requests = RATE_LIMIT_MAX_REQUESTS
        limit_type = "normal"

    key = f"google_api_ratelimit:{limit_type}:{user_id}"
    current_count = redis_conn.incr(key)

    if current_count == 1:
        redis_conn.expire(key, window)
        return {
            "allowed": True,
            "remaining": max_requests - 1,
            "reset_in_seconds": window
        }

    if current_count > max_requests:
        ttl = redis_conn.ttl(key) or window
        return {
            "allowed": False,
            "remaining": 0,
            "reset_in_seconds": ttl,
            "limit_exceeded": True
        }

    return {
        "allowed": True,
        "remaining": max_requests - current_count,
        "reset_in_seconds": redis_conn.ttl(key) or window
    }


def get_cached_geo_result(cache_key, data_type="address"):
    """
    Get cached geocoding result from Redis (fastest - <10ms).

    Args:
        cache_key (str): Cache key (lat,lng for reverse geocoding or query for autocomplete)
        data_type (str): "address" for reverse geocoding, "autocomplete" for suggestions

    Returns:
        dict: Cached result or None
    """
    try:
        redis_conn = get_redis_connection()
        key = f"google_geo_cache:{data_type}:{cache_key}"

        cached_data = redis_conn.get_value(key)
        if cached_data:
            if isinstance(cached_data, str):
                return json.loads(cached_data)
            return cached_data
    except:
        pass

    return None


def set_cached_geo_result(cache_key, result, data_type="address"):
    """
    Cache geocoding result in Redis.

    Args:
        cache_key (str): Cache key
        result (dict): Result to cache
        data_type (str): "address" or "autocomplete"
    """
    try:
        redis_conn = get_redis_connection()
        key = f"google_geo_cache:{data_type}:{cache_key}"
        redis_conn.set_value(key, json.dumps(result))
        redis_conn.expire(key, GOOGLE_API_CACHE_EXPIRY)
    except:
        pass


def get_db_geo_cache(cache_key, data_type="address"):
    """
    Get geocoding result from database cache (~50-100ms).
    This provides persistent cache across server restarts.

    Args:
        cache_key (str): Cache key
        data_type (str): "address", "autocomplete", or "place_details"

    Returns:
        dict: Cached result or None
    """
    try:
        result = frappe.db.get_value(
            "Google Geo Cache",
            {"cache_key": cache_key, "data_type": data_type},
            ["cached_result", "hit_count", "last_hit_time"],
            as_dict=True
        )

        if result and result.get("cached_result"):
            # Update hit count and last access time
            try:
                frappe.db.set_value(
                    "Google Geo Cache",
                    {"cache_key": cache_key, "data_type": data_type},
                    {
                        "hit_count": (result.get("hit_count", 0) or 0) + 1,
                        "last_hit_time": frappe.utils.now()
                    },
                    update_modified=False
                )
            except:
                pass

            return json.loads(result["cached_result"])
    except:
        pass

    return None


def set_db_geo_cache(cache_key, result, data_type="address"):
    """
    Cache geocoding result in database for persistence.

    Args:
        cache_key (str): Cache key
        result (dict): Result to cache
        data_type (str): "address", "autocomplete", or "place_details"
    """
    try:
        existing = frappe.db.exists(
            "Google Geo Cache",
            {"cache_key": cache_key, "data_type": data_type}
        )

        if existing:
            frappe.db.set_value(
                "Google Geo Cache",
                {"cache_key": cache_key, "data_type": data_type},
                {
                    "cached_result": json.dumps(result),
                    "hit_count": 0,
                    "last_stored_time": frappe.utils.now()
                },
                update_modified=False
            )
        else:
            cache_doc = frappe.new_doc("Google Geo Cache")
            cache_doc.cache_key = cache_key
            cache_doc.data_type = data_type
            cache_doc.cached_result = json.dumps(result)
            cache_doc.hit_count = 0
            cache_doc.insert(ignore_permissions=True)

        frappe.db.commit()
    except:
        pass


def log_api_usage(api_type, cache_source, user_id, cost_units=1):
    """
    Log API usage for monitoring and billing.

    Args:
        api_type (str): "reverse_geocoding" or "place_autocomplete" or "place_details"
        cache_source (str): "google", "redis_cache", "db_cache"
        user_id (str): User identifier
        cost_units (int): Google API cost units (reverse_geocoding=5, autocomplete=2, details=1)
    """
    try:
        metric_doc = frappe.new_doc("Google Maps API Usage")
        metric_doc.api_type = api_type
        metric_doc.cache_source = cache_source
        metric_doc.user_id = user_id
        metric_doc.cost_units = cost_units if cache_source == "google" else 0
        metric_doc.insert(ignore_permissions=True)
        frappe.db.commit()
    except:
        pass


# ============================================
# Feature 1: Locate Me (Reverse Geocoding)
# ============================================

@frappe.whitelist(allow_guest=True)
def detect_address(lat, lng):
    """
    Detect full address from GPS coordinates (Reverse Geocoding)

    OPTIMIZED FLOW:
    1. Rate limiting check
    2. Redis cache check (instant)
    3. Database cache check (persistent)
    4. Google API call (fallback)
    5. Cache results for next time

    This is the "Locate Me" feature - when user clicks the button,
    their GPS coordinates are converted to a human-readable address.

    Args:
        lat (str/float): Latitude coordinate
        lng (str/float): Longitude coordinate

    Returns:
        dict: Contains formatted_address, address_components, and coordinates

    Example:
        Input: lat=28.6139, lng=77.2090
        Output: {"address": "New Delhi, Delhi, India", ...}
    """
    try:
        if not lat or not lng:
            return {
                "status": False,
                "message": "Latitude and Longitude are required"
            }

        # Step 0: Get user identifier for rate limiting
        user_id = get_user_identifier()

        # Step 1: Rate limiting check
        rate_limit_result = check_rate_limit(user_id, aggressive=False)
        if not rate_limit_result.get("allowed"):
            return {
                "status": False,
                "message": "Rate limit exceeded. Please try again later.",
                "data": {
                    "reset_in_seconds": rate_limit_result.get("reset_in_seconds")
                }
            }

        # Normalize coordinates
        lat = float(lat)
        lng = float(lng)

        # Create cache key
        cache_key = f"{lat:.6f},{lng:.6f}"

        # Step 2: Check Redis cache (fastest)
        cached_result = get_cached_geo_result(cache_key, data_type="address")
        if cached_result:
            log_api_usage("reverse_geocoding", "redis_cache", user_id, 0)
            return {
                "status": True,
                "message": "Address detected successfully (from cache)",
                "data": cached_result,
                "cache_source": "redis"
            }

        # Step 3: Check Database cache (persistent)
        db_cached_result = get_db_geo_cache(cache_key, data_type="address")
        if db_cached_result:
            # Also store in Redis for next time
            set_cached_geo_result(cache_key, db_cached_result, data_type="address")
            log_api_usage("reverse_geocoding", "db_cache", user_id, 0)
            return {
                "status": True,
                "message": "Address detected successfully (from cache)",
                "data": db_cached_result,
                "cache_source": "database"
            }

        # Step 4: Call Google API (last resort)
        api_key = get_google_maps_api_key()
        url = f"https://maps.googleapis.com/maps/api/geocode/json?latlng={lat},{lng}&key={api_key}"

        response = requests.get(url, timeout=10)
        data = response.json()

        if data.get("status") != "OK":
            return {
                "status": False,
                "message": f"Google API Error: {data.get('status')} - {data.get('error_message', 'Unknown error')}"
            }

        results = data.get("results", [])

        if not results:
            return {
                "status": False,
                "message": "No address found for the given coordinates"
            }

        # Get the most detailed result
        primary_result = results[0]

        # Parse address components for structured data
        address_components = {}
        for component in primary_result.get("address_components", []):
            types = component.get("types", [])
            if "street_number" in types:
                address_components["street_number"] = component["long_name"]
            elif "route" in types:
                address_components["street"] = component["long_name"]
            elif "sublocality_level_1" in types or "sublocality" in types:
                address_components["locality"] = component["long_name"]
            elif "locality" in types:
                address_components["city"] = component["long_name"]
            elif "administrative_area_level_2" in types:
                address_components["district"] = component["long_name"]
            elif "administrative_area_level_1" in types:
                address_components["state"] = component["long_name"]
            elif "country" in types:
                address_components["country"] = component["long_name"]
                address_components["country_code"] = component["short_name"]
            elif "postal_code" in types:
                address_components["postal_code"] = component["long_name"]

        result_data = {
            "formatted_address": primary_result.get("formatted_address"),
            "address_components": address_components,
            "place_id": primary_result.get("place_id"),
            "coordinates": {
                "lat": float(lat),
                "lng": float(lng)
            },
            "plus_code": primary_result.get("plus_code", {}).get("compound_code")
        }

        # Step 5: Cache the result for future requests
        set_cached_geo_result(cache_key, result_data, data_type="address")
        set_db_geo_cache(cache_key, result_data, data_type="address")

        # Log API usage
        log_api_usage("reverse_geocoding", "google", user_id, cost_units=5)

        return {
            "status": True,
            "message": "Address detected successfully",
            "data": result_data,
            "cache_source": "google"
        }

    except requests.exceptions.Timeout:
        return {
            "status": False,
            "message": "Request timeout. Please try again."
        }
    except requests.exceptions.RequestException as e:
        frappe.log_error(f"Detect Address API Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": "Failed to connect to location service"
        }
    except Exception as e:
        frappe.log_error(f"Detect Address Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": "An unexpected error occurred"
        }


# ============================================
# Feature 2: Address Autocomplete Suggestions
# ============================================

@frappe.whitelist(allow_guest=True)
def address_autocomplete(query, country_code="in", session_token=None):
    """
    Get address autocomplete suggestions as user types

    OPTIMIZED FLOW:
    1. Rate limiting check (aggressive - 10 per minute)
    2. Redis cache check (instant)
    3. Database cache check (persistent)
    4. Google API call (fallback)
    5. Cache results for next time

    This feature provides address suggestions similar to Google Maps search.
    User types "Del" and gets suggestions like "Delhi, India", "Delhi Cantt", etc.

    Args:
        query (str): The search query (partial address typed by user)
        country_code (str): Restrict results to specific country (default: "in" for India)
        session_token (str): Optional session token for billing optimization

    Returns:
        dict: List of address suggestions with place_id for further details

    Example:
        Input: query="Del"
        Output: [{"description": "Delhi, India", "place_id": "..."}, ...]
    """
    try:
        if not query or len(query.strip()) < 2:
            return {
                "status": False,
                "message": "Query must be at least 2 characters"
            }

        # Step 0: Get user identifier for rate limiting
        user_id = get_user_identifier()

        # Step 1: Rate limiting check (aggressive mode for autocomplete as user types)
        rate_limit_result = check_rate_limit(user_id, aggressive=True)
        if not rate_limit_result.get("allowed"):
            return {
                "status": False,
                "message": "Too many requests. Please slow down.",
                "data": {
                    "reset_in_seconds": rate_limit_result.get("reset_in_seconds")
                }
            }

        # Normalize query for cache key
        cache_key = f"{query.lower().strip()}:{country_code}"

        # Step 2: Check Redis cache (fastest)
        cached_result = get_cached_geo_result(cache_key, data_type="autocomplete")
        if cached_result:
            log_api_usage("place_autocomplete", "redis_cache", user_id, 0)
            return {
                "status": True,
                "message": "Suggestions fetched successfully (from cache)",
                "data": cached_result,
                "cache_source": "redis"
            }

        # Step 3: Check Database cache (persistent)
        db_cached_result = get_db_geo_cache(cache_key, data_type="autocomplete")
        if db_cached_result:
            # Also store in Redis for next time
            set_cached_geo_result(cache_key, db_cached_result, data_type="autocomplete")
            log_api_usage("place_autocomplete", "db_cache", user_id, 0)
            return {
                "status": True,
                "message": "Suggestions fetched successfully (from cache)",
                "data": db_cached_result,
                "cache_source": "database"
            }

        # Step 4: Call Google API (last resort)
        api_key = get_google_maps_api_key()

        url = "https://maps.googleapis.com/maps/api/place/autocomplete/json"
        params = {
            "input": query,
            "key": api_key,
            "components": f"country:{country_code}",
            "types": "geocode"  # Restrict to addresses
        }

        # Add session token if provided (helps reduce API costs)
        if session_token:
            params["sessiontoken"] = session_token

        response = requests.get(url, params=params, timeout=10)
        data = response.json()

        if data.get("status") not in ["OK", "ZERO_RESULTS"]:
            return {
                "status": False,
                "message": f"Google API Error: {data.get('status')} - {data.get('error_message', 'Unknown error')}"
            }

        suggestions = []
        for prediction in data.get("predictions", []):
            suggestions.append({
                "description": prediction.get("description"),
                "place_id": prediction.get("place_id"),
                "main_text": prediction.get("structured_formatting", {}).get("main_text"),
                "secondary_text": prediction.get("structured_formatting", {}).get("secondary_text"),
                "types": prediction.get("types", [])
            })

        result_data = {
            "suggestions": suggestions,
            "count": len(suggestions)
        }

        # Step 5: Cache the result for future requests
        set_cached_geo_result(cache_key, result_data, data_type="autocomplete")
        set_db_geo_cache(cache_key, result_data, data_type="autocomplete")

        # Log API usage
        log_api_usage("place_autocomplete", "google", user_id, cost_units=2)

        return {
            "status": True,
            "message": "Suggestions fetched successfully",
            "data": result_data,
            "cache_source": "google"
        }

    except requests.exceptions.Timeout:
        return {
            "status": False,
            "message": "Request timeout. Please try again."
        }
    except requests.exceptions.RequestException as e:
        frappe.log_error(f"Address Autocomplete API Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": "Failed to connect to location service"
        }
    except Exception as e:
        frappe.log_error(f"Address Autocomplete Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": "An unexpected error occurred"
        }


@frappe.whitelist(allow_guest=True)
def get_place_details(place_id, session_token=None):
    """
    Get detailed address information from place_id

    OPTIMIZED FLOW:
    1. Rate limiting check
    2. Redis cache check (instant)
    3. Database cache check (persistent)
    4. Google API call (fallback)
    5. Cache results for next time

    After user selects an address from autocomplete suggestions,
    this API fetches the complete address details including coordinates.

    Args:
        place_id (str): The place_id from autocomplete suggestions
        session_token (str): Optional session token (same as used in autocomplete)

    Returns:
        dict: Complete address details with coordinates
    """
    try:
        if not place_id:
            return {
                "status": False,
                "message": "Place ID is required"
            }

        # Step 0: Get user identifier for rate limiting
        user_id = get_user_identifier()

        # Step 1: Rate limiting check
        rate_limit_result = check_rate_limit(user_id, aggressive=False)
        if not rate_limit_result.get("allowed"):
            return {
                "status": False,
                "message": "Rate limit exceeded. Please try again later.",
                "data": {
                    "reset_in_seconds": rate_limit_result.get("reset_in_seconds")
                }
            }

        cache_key = place_id

        # Step 2: Check Redis cache (fastest)
        cached_result = get_cached_geo_result(cache_key, data_type="place_details")
        if cached_result:
            log_api_usage("place_details", "redis_cache", user_id, 0)
            return {
                "status": True,
                "message": "Place details fetched successfully (from cache)",
                "data": cached_result,
                "cache_source": "redis"
            }

        # Step 3: Check Database cache (persistent)
        db_cached_result = get_db_geo_cache(cache_key, data_type="place_details")
        if db_cached_result:
            # Also store in Redis for next time
            set_cached_geo_result(cache_key, db_cached_result, data_type="place_details")
            log_api_usage("place_details", "db_cache", user_id, 0)
            return {
                "status": True,
                "message": "Place details fetched successfully (from cache)",
                "data": db_cached_result,
                "cache_source": "database"
            }

        # Step 4: Call Google API (last resort)
        api_key = get_google_maps_api_key()

        url = "https://maps.googleapis.com/maps/api/place/details/json"
        params = {
            "place_id": place_id,
            "key": api_key,
            "fields": "formatted_address,geometry,address_components,name,plus_code"
        }

        if session_token:
            params["sessiontoken"] = session_token

        response = requests.get(url, params=params, timeout=10)
        data = response.json()

        if data.get("status") != "OK":
            return {
                "status": False,
                "message": f"Google API Error: {data.get('status')} - {data.get('error_message', 'Unknown error')}"
            }

        result = data.get("result", {})
        location = result.get("geometry", {}).get("location", {})

        # Parse address components
        address_components = {}
        for component in result.get("address_components", []):
            types = component.get("types", [])
            if "street_number" in types:
                address_components["street_number"] = component["long_name"]
            elif "route" in types:
                address_components["street"] = component["long_name"]
            elif "sublocality_level_1" in types or "sublocality" in types:
                address_components["locality"] = component["long_name"]
            elif "locality" in types:
                address_components["city"] = component["long_name"]
            elif "administrative_area_level_2" in types:
                address_components["district"] = component["long_name"]
            elif "administrative_area_level_1" in types:
                address_components["state"] = component["long_name"]
            elif "country" in types:
                address_components["country"] = component["long_name"]
                address_components["country_code"] = component["short_name"]
            elif "postal_code" in types:
                address_components["postal_code"] = component["long_name"]

        result_data = {
            "name": result.get("name"),
            "formatted_address": result.get("formatted_address"),
            "address_components": address_components,
            "coordinates": {
                "lat": location.get("lat"),
                "lng": location.get("lng")
            },
            "plus_code": result.get("plus_code", {}).get("compound_code"),
            "place_id": place_id
        }

        # Step 5: Cache the result for future requests
        set_cached_geo_result(cache_key, result_data, data_type="place_details")
        set_db_geo_cache(cache_key, result_data, data_type="place_details")

        # Log API usage
        log_api_usage("place_details", "google", user_id, cost_units=1)

        return {
            "status": True,
            "message": "Place details fetched successfully",
            "data": result_data,
            "cache_source": "google"
        }

    except requests.exceptions.Timeout:
        return {
            "status": False,
            "message": "Request timeout. Please try again."
        }
    except requests.exceptions.RequestException as e:
        frappe.log_error(f"Place Details API Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": "Failed to connect to location service"
        }
    except Exception as e:
        frappe.log_error(f"Place Details Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": "An unexpected error occurred"
        }


# ============================================
# Feature 3: Real-time Location Tracking
# ============================================

@frappe.whitelist(allow_guest=True)
def update_user_location(user, lat, lng, speed=None, heading=None, accuracy=None, tracking_type="delivery", order_id=None):
    """
    Update user's real-time location (Uber/Zomato-style tracking)
    
    OPTIMIZED ARCHITECTURE:
    =======================
    1. Redis → Store latest location (every call - ultra fast)
    2. WebSocket → Push to customers (every call - instant)
    3. Database → Store every 20 sec (periodic - reduced load)
    
    This reduces database load by ~90% while maintaining:
    - Instant real-time updates
    - Location history for analytics
    - Reconnection recovery
    
    Args:
        user (str): User ID or Driver ID being tracked
        lat (str/float): Latitude coordinate
        lng (str/float): Longitude coordinate
        speed (str/float): Speed in km/h (optional)
        heading (str/float): Direction of movement in degrees (optional)
        accuracy (str/float): GPS accuracy in meters (optional)
        tracking_type (str): Type of tracking - "delivery", "customer", "driver"
        order_id (str): Order ID for customer tracking (optional)
    
    Returns:
        dict: Success status with location info
    """
    try:
        if not user or not lat or not lng:
            return {
                "status": False,
                "message": "User, Latitude and Longitude are required"
            }
        
        # Validate coordinates are valid numbers
        try:
            lat = float(lat)
            lng = float(lng)
        except ValueError:
            return {
                "status": False,
                "message": "Invalid latitude or longitude values"
            }
        
        # Validate coordinate ranges
        if not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
            return {
                "status": False,
                "message": "Coordinates out of valid range"
            }
        
        current_time = time.time()
        
        # Prepare location data
        location_data = {
            "user": user,
            "lat": lat,
            "lng": lng,
            "speed": float(speed) if speed else None,
            "heading": float(heading) if heading else None,
            "accuracy": float(accuracy) if accuracy else None,
            "tracking_type": tracking_type,
            "order_id": order_id,
            "timestamp": current_time,
            "timestamp_str": frappe.utils.now()
        }
        
        # ========================================
        # Step 1: Store in Redis (every update)
        # ========================================
        set_live_location_redis(user, location_data)
        
        # ========================================
        # Step 2: Push via WebSocket (every update)
        # ========================================
        # Push to order-specific room (customers tracking this order)
        if order_id:
            frappe.publish_realtime(
                event="driver_location_update",
                message=location_data,
                room=f"order_{order_id}"
            )
        
        # Also push to user-specific room
        frappe.publish_realtime(
            event="location_update",
            message=location_data,
            room=f"track_{user}"
        )
        
        # ========================================
        # Step 3: Save to Database (every 20 sec)
        # ========================================
        location_id = None
        saved_to_db = False
        
        last_save_time = get_last_db_save_time(user)
        time_since_last_save = current_time - last_save_time
        
        if time_since_last_save >= DB_SAVE_INTERVAL:
            # Time to save to database
            try:
                # Ensure module is registered
                if hasattr(frappe.local, 'module_app') and 'sindhiapp' not in frappe.local.module_app:
                    frappe.local.module_app['sindhiapp'] = 'sindhiapp'
                
                doc = frappe.get_doc({
                    "doctype": "User Location",
                    "user": user,
                    "latitude": lat,
                    "longitude": lng,
                    "speed": float(speed) if speed else None,
                    "heading": float(heading) if heading else None,
                    "accuracy": float(accuracy) if accuracy else None,
                    "tracking_type": tracking_type
                })
                doc.insert(ignore_permissions=True)
                frappe.db.commit()
                
                location_id = doc.name
                saved_to_db = True
                
                # Update last save time
                set_last_db_save_time(user)
                
            except Exception as db_error:
                frappe.log_error(f"DB Save Error: {str(db_error)}", "Location API - DB Error")
                # Continue even if DB save fails - Redis has the data
        
        return {
            "status": True,
            "message": "Location updated successfully",
            "data": {
                "location_id": location_id,
                "saved_to_db": saved_to_db,
                "next_db_save_in": max(0, int(DB_SAVE_INTERVAL - time_since_last_save)) if not saved_to_db else DB_SAVE_INTERVAL,
                "timestamp": location_data["timestamp_str"],
                "coordinates": {
                    "lat": lat,
                    "lng": lng
                }
            }
        }
        
    except Exception as e:
        frappe.log_error(f"Update Location Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": f"Failed to update location: {str(e)}"
        }


@frappe.whitelist(allow_guest=True)
def get_live_location(user):
    """
    Get user's LIVE location from Redis (ultra fast)
    
    This is faster than database query - ideal for real-time tracking.
    Use this for customer map updates.
    
    Args:
        user (str): User ID to get location for
    
    Returns:
        dict: Live location data from Redis
    """
    try:
        if not user:
            return {
                "status": False,
                "message": "User is required"
            }
        
        location = get_live_location_redis(user)
        
        if not location:
            return {
                "status": False,
                "message": "No live location found. Driver may be offline.",
                "data": {
                    "is_online": False
                }
            }
        
        # Calculate how old the data is
        age_seconds = time.time() - location.get("timestamp", 0)
        
        return {
            "status": True,
            "message": "Live location fetched successfully",
            "data": {
                "user": user,
                "is_online": age_seconds < 30,  # Consider online if updated within 30 sec
                "age_seconds": round(age_seconds, 1),
                "coordinates": {
                    "lat": location.get("lat"),
                    "lng": location.get("lng")
                },
                "speed": location.get("speed"),
                "heading": location.get("heading"),
                "accuracy": location.get("accuracy"),
                "tracking_type": location.get("tracking_type"),
                "order_id": location.get("order_id"),
                "timestamp": location.get("timestamp_str")
            }
        }
        
    except Exception as e:
        frappe.log_error(f"Get Live Location Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": f"Failed to get live location: {str(e)}"
        }


@frappe.whitelist(allow_guest=True)
def get_user_location(user, limit=1, source="auto"):
    """
    Get user's latest location(s)
    
    Args:
        user (str): User ID to get location for
        limit (int): Number of recent locations to return (default: 1)
        source (str): "redis" for live only, "db" for database only, "auto" for Redis first then DB
    
    Returns:
        dict: Latest location(s) of the user
    """
    try:
        if not user:
            return {
                "status": False,
                "message": "User is required"
            }
        
        limit = int(limit) if limit else 1
        
        # Try Redis first (faster) for source="auto" or "redis"
        if source in ["auto", "redis"]:
            live_location = get_live_location_redis(user)
            if live_location:
                age_seconds = time.time() - live_location.get("timestamp", 0)
                return {
                    "status": True,
                    "message": "Live location fetched from cache",
                    "data": {
                        "user": user,
                        "source": "redis",
                        "is_online": age_seconds < 30,
                        "locations": [{
                            "location_id": None,
                            "coordinates": {
                                "lat": live_location.get("lat"),
                                "lng": live_location.get("lng")
                            },
                            "speed": live_location.get("speed"),
                            "heading": live_location.get("heading"),
                            "accuracy": live_location.get("accuracy"),
                            "tracking_type": live_location.get("tracking_type"),
                            "timestamp": live_location.get("timestamp_str")
                        }],
                        "latest": {
                            "coordinates": {
                                "lat": live_location.get("lat"),
                                "lng": live_location.get("lng")
                            },
                            "timestamp": live_location.get("timestamp_str")
                        }
                    }
                }
        
        # Fall back to database if Redis miss or source="db"
        if source in ["auto", "db"]:
            locations = frappe.get_all(
                "User Location",
                filters={"user": user},
                fields=["name", "latitude", "longitude", "speed", "heading", "accuracy", "tracking_type", "creation"],
                order_by="creation desc",
                limit=limit
            )
            
            if not locations:
                return {
                    "status": False,
                    "message": "No location found for user"
                }
            
            # Format response
            formatted_locations = []
            for loc in locations:
                formatted_locations.append({
                    "location_id": loc.name,
                    "coordinates": {
                        "lat": float(loc.latitude) if loc.latitude else None,
                        "lng": float(loc.longitude) if loc.longitude else None
                    },
                    "speed": float(loc.speed) if loc.speed else None,
                    "heading": float(loc.heading) if loc.heading else None,
                    "accuracy": float(loc.accuracy) if loc.accuracy else None,
                    "tracking_type": loc.tracking_type,
                    "timestamp": str(loc.creation)
                })
            
            return {
                "status": True,
                "message": "Location fetched from database",
                "data": {
                    "user": user,
                    "source": "database",
                    "is_online": False,
                    "locations": formatted_locations,
                    "latest": formatted_locations[0] if formatted_locations else None
                }
            }
        
        return {
            "status": False,
            "message": "No location found for user"
        }
        
    except Exception as e:
        frappe.log_error(f"Get User Location Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": f"Failed to get location: {str(e)}"
        }


@frappe.whitelist(allow_guest=True)
def get_multiple_live_locations(user_ids):
    """
    Get live locations for multiple users at once (e.g., show all drivers on map)
    
    Args:
        user_ids (str/list): Comma-separated user IDs or JSON array
    
    Returns:
        dict: Live locations for all requested users
    """
    try:
        # Parse user_ids
        if isinstance(user_ids, str):
            if user_ids.startswith("["):
                user_ids = json.loads(user_ids)
            else:
                user_ids = [u.strip() for u in user_ids.split(",")]
        
        if not user_ids:
            return {
                "status": False,
                "message": "User IDs are required"
            }
        
        locations = {}
        online_count = 0
        
        for user_id in user_ids:
            location = get_live_location_redis(user_id)
            if location:
                age_seconds = time.time() - location.get("timestamp", 0)
                is_online = age_seconds < 30
                
                if is_online:
                    online_count += 1
                
                locations[user_id] = {
                    "is_online": is_online,
                    "age_seconds": round(age_seconds, 1),
                    "coordinates": {
                        "lat": location.get("lat"),
                        "lng": location.get("lng")
                    },
                    "speed": location.get("speed"),
                    "heading": location.get("heading"),
                    "timestamp": location.get("timestamp_str")
                }
            else:
                locations[user_id] = {
                    "is_online": False,
                    "coordinates": None
                }
        
        return {
            "status": True,
            "message": f"Found {online_count} online users",
            "data": {
                "total_requested": len(user_ids),
                "online_count": online_count,
                "locations": locations
            }
        }
        
    except Exception as e:
        frappe.log_error(f"Get Multiple Live Locations Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": f"Failed to get locations: {str(e)}"
        }


@frappe.whitelist()
def get_tracking_history(user, start_date=None, end_date=None, tracking_type=None):
    """
    Get user's location tracking history for a date range
    
    Useful for viewing the path a delivery person took, or for analytics.
    
    Args:
        user (str): User ID to get history for
        start_date (str): Start date (YYYY-MM-DD format)
        end_date (str): End date (YYYY-MM-DD format)
        tracking_type (str): Filter by tracking type
    
    Returns:
        dict: List of locations with timestamps
    """
    try:
        if not user:
            return {
                "status": False,
                "message": "User is required"
            }
        
        filters = {"user": user}
        
        if tracking_type:
            filters["tracking_type"] = tracking_type
        
        if start_date:
            filters["creation"] = [">=", start_date]
        
        if end_date:
            if "creation" in filters:
                filters["creation"] = ["between", [start_date, end_date + " 23:59:59"]]
            else:
                filters["creation"] = ["<=", end_date + " 23:59:59"]
        
        locations = frappe.get_all(
            "User Location",
            filters=filters,
            fields=["name", "latitude", "longitude", "speed", "heading", "accuracy", "tracking_type", "creation"],
            order_by="creation asc"
        )
        
        # Format as path coordinates
        path = []
        for loc in locations:
            path.append({
                "lat": float(loc.latitude) if loc.latitude else None,
                "lng": float(loc.longitude) if loc.longitude else None,
                "timestamp": str(loc.creation),
                "speed": float(loc.speed) if loc.speed else None
            })
        
        return {
            "status": True,
            "message": "Tracking history fetched successfully",
            "data": {
                "user": user,
                "path": path,
                "total_points": len(path),
                "start_time": str(locations[0]['creation']) if locations else None,
                "end_time": str(locations[-1]['creation']) if locations else None
            }
        }
        
    except Exception as e:
        frappe.log_error(f"Get Tracking History Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": "Failed to get tracking history"
        }


@frappe.whitelist()
def subscribe_to_tracking(target_user, order_id=None):
    """
    Subscribe to real-time location updates of a user
    
    This allows a customer to receive real-time updates when a delivery person moves.
    The frontend should join the appropriate Socket.IO room to receive updates.
    
    Args:
        target_user (str): User ID to subscribe to (e.g., delivery person)
        order_id (str): Order ID for order-specific tracking (optional)
    
    Returns:
        dict: Subscription details with room names and current location
    """
    try:
        if not target_user:
            return {
                "status": False,
                "message": "Target user is required"
            }
        
        current_user = frappe.session.user
        
        # Room names for Socket.IO
        user_room = f"track_{target_user}"
        order_room = f"order_{order_id}" if order_id else None
        
        # Get current location from Redis
        current_location = get_live_location_redis(target_user)
        is_online = False
        
        if current_location:
            age_seconds = time.time() - current_location.get("timestamp", 0)
            is_online = age_seconds < 30
        
        return {
            "status": True,
            "message": "Subscribed to location updates",
            "data": {
                "target_user": target_user,
                "subscriber": current_user,
                "rooms": {
                    "user_room": user_room,
                    "order_room": order_room
                },
                "events": {
                    "location_update": "Listen for 'location_update' event",
                    "driver_location_update": "Listen for 'driver_location_update' event (if order_id)"
                },
                "current_location": {
                    "is_online": is_online,
                    "coordinates": {
                        "lat": current_location.get("lat"),
                        "lng": current_location.get("lng")
                    } if current_location else None,
                    "timestamp": current_location.get("timestamp_str") if current_location else None
                },
                "socketio_port": frappe.conf.get("socketio_port", 9001),
                "instructions": """
                    Frontend Socket.IO usage:
                    1. Connect to: https://<your-site-domain>:<socketio_port>
                    2. Join room: socket.emit('frappe.subscribe_doc', {doctype: 'User Location', room: '<room_name>'})
                    3. Listen: socket.on('location_update', (data) => { updateMarker(data) })
                    
                    Note: socketio_port is configured in common_site_config.json (default: 9001)
                """
            }
        }
        
    except Exception as e:
        frappe.log_error(f"Subscribe to Tracking Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": "Failed to subscribe"
        }


@frappe.whitelist(allow_guest=True)
def start_tracking_session(user, order_id=None, tracking_type="delivery"):
    """
    Start a new tracking session for a driver/delivery person
    
    Call this when driver starts a delivery. Initializes Redis keys.
    
    Args:
        user (str): Driver user ID
        order_id (str): Order ID being delivered
        tracking_type (str): Type of tracking
    
    Returns:
        dict: Session start confirmation
    """
    try:
        if not user:
            return {
                "status": False,
                "message": "User is required"
            }
        
        session_data = {
            "user": user,
            "order_id": order_id,
            "tracking_type": tracking_type,
            "started_at": frappe.utils.now(),
            "started_timestamp": time.time()
        }
        
        # Store session info in Redis
        redis_conn = get_redis_connection()
        session_key = f"tracking_session:{user}"
        redis_conn.set_value(session_key, json.dumps(session_data))
        redis_conn.expire(session_key, 86400)  # 24 hour expiry
        
        return {
            "status": True,
            "message": "Tracking session started",
            "data": {
                "session_key": session_key,
                "user": user,
                "order_id": order_id,
                "started_at": session_data["started_at"],
                "room_to_join": f"order_{order_id}" if order_id else f"track_{user}"
            }
        }
        
    except Exception as e:
        frappe.log_error(f"Start Tracking Session Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": f"Failed to start session: {str(e)}"
        }


@frappe.whitelist(allow_guest=True)
def stop_tracking_session(user, order_id=None):
    """
    Stop tracking session for a driver
    
    Call this when delivery is completed. Cleans up Redis keys.
    
    Args:
        user (str): Driver user ID
        order_id (str): Order ID (optional)
    
    Returns:
        dict: Session end confirmation with summary
    """
    try:
        if not user:
            return {
                "status": False,
                "message": "User is required"
            }
        
        redis_conn = get_redis_connection()
        
        # Get session info
        session_key = f"tracking_session:{user}"
        session_data = redis_conn.get_value(session_key)
        
        duration_minutes = None
        if session_data:
            if isinstance(session_data, str):
                session_data = json.loads(session_data)
            started_timestamp = session_data.get("started_timestamp", 0)
            duration_minutes = round((time.time() - started_timestamp) / 60, 2)
        
        # Get location history count from DB
        filters = {"user": user}
        if session_data:
            started_at = session_data.get("started_at")
            if started_at:
                filters["creation"] = [">=", started_at]
        
        location_count = frappe.db.count("User Location", filters)
        
        # Clean up Redis keys
        redis_conn.delete_value(f"driver_live_location:{user}")
        redis_conn.delete_value(f"driver_last_db_save:{user}")
        redis_conn.delete_value(session_key)
        
        # Notify subscribers that tracking ended
        if order_id:
            frappe.publish_realtime(
                event="tracking_ended",
                message={"user": user, "order_id": order_id},
                room=f"order_{order_id}"
            )
        
        return {
            "status": True,
            "message": "Tracking session ended",
            "data": {
                "user": user,
                "order_id": order_id,
                "duration_minutes": duration_minutes,
                "locations_saved": location_count
            }
        }
        
    except Exception as e:
        frappe.log_error(f"Stop Tracking Session Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": f"Failed to stop session: {str(e)}"
        }


# ============================================
# Utility APIs
# ============================================

@frappe.whitelist(allow_guest=True)
def calculate_distance(lat1, lng1, lat2, lng2, unit="km"):
    """
    Calculate distance between two coordinates using Haversine formula
    
    Args:
        lat1, lng1: First coordinate
        lat2, lng2: Second coordinate
        unit: "km" for kilometers, "m" for meters, "mi" for miles
    
    Returns:
        dict: Distance in specified unit
    """
    try:
        from math import radians, cos, sin, asin, sqrt
        
        lat1, lng1, lat2, lng2 = map(float, [lat1, lng1, lat2, lng2])
        
        # Convert to radians
        lat1, lng1, lat2, lng2 = map(radians, [lat1, lng1, lat2, lng2])
        
        # Haversine formula
        dlat = lat2 - lat1
        dlng = lng2 - lng1
        a = sin(dlat/2)**2 + cos(lat1) * cos(lat2) * sin(dlng/2)**2
        c = 2 * asin(sqrt(a))
        
        # Earth's radius in kilometers
        r = 6371
        
        distance_km = c * r
        
        if unit == "m":
            distance = distance_km * 1000
        elif unit == "mi":
            distance = distance_km * 0.621371
        else:
            distance = distance_km
        
        return {
            "status": True,
            "message": "Distance calculated successfully",
            "data": {
                "distance": round(distance, 2),
                "unit": unit,
                "from": {"lat": float(lat1), "lng": float(lng1)},
                "to": {"lat": float(lat2), "lng": float(lng2)}
            }
        }
        
    except Exception as e:
        frappe.log_error(f"Calculate Distance Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": "Failed to calculate distance"
        }


# ============================================
# Feature 4: User Saved Address APIs
# ============================================

def get_user_from_api_key():
    """
    Get the current user from API key authentication.
    Returns the user email/name from the Authorization header.
    """
    auth_header = frappe.request.headers.get("Authorization")
    if not auth_header:
        return None
    
    try:
        auth_type, credentials = auth_header.split(" ")
        if auth_type.lower() != "token":
            return None
        
        api_key, api_secret = credentials.split(":")
        user = frappe.db.get_value("User", {"api_key": api_key}, "name")
        
        if user:
            # Validate secret
            stored_secret = frappe.utils.password.get_decrypted_password("User", user, "api_secret")
            if stored_secret == api_secret:
                return user
        
        return None
    except:
        return None


def _forward_geocode_address(house_building_flat_no, city, state, country, locality=None, postal_code=None):
    """
    Validate address fields and return geocoded lat/lng.

    ROOT CAUSE OF PREVIOUS BUGS:
    Google Geocoding returns status "OK" for ANY query that contains a valid
    country name (e.g. "India"), even when the city/state are complete garbage —
    it silently falls back to the country centroid (lat 20.59, lng 78.96).
    Checking status == "OK" alone is therefore not enough.

    Strategy:
    After each geocode call, also verify that the result's `types` array contains
    the expected geographic level (e.g. administrative_area_level_1 for a state
    query, postal_code for a PIN query). A country-centroid fallback result has
    types = ["country", "political"] and will be rejected.

    Validation order:
      1. State alone             → must return administrative_area_level_1
      2. City + State (no PIN)   → must return city-level type (locality / admin2 / etc.)
         (excluding PIN prevents a real PIN from anchoring garbage city/state)
      3. Postal code alone       → must be 6 digits for India; must return postal_code type
      4. PIN ↔ State cross-check → state from PIN result must match submitted state
      5. Full address geocode    → for precise lat/lng
    """
    try:
        api_key = get_google_maps_api_key()
        country_str = country.strip() if country else "India"

        def _call_geocode(query):
            resp = requests.get(
                "https://maps.googleapis.com/maps/api/geocode/json",
                params={"address": query, "key": api_key},
                timeout=10
            )
            data = resp.json()
            return data.get("status"), data.get("results", [])

        def _result_types(result):
            return set(result.get("types", []))

        def _get_state_from_result(result):
            for comp in result.get("address_components", []):
                if "administrative_area_level_1" in comp.get("types", []):
                    return comp["long_name"].strip().lower()
            return ""

        def _names_match(a, b):
            a, b = a.strip().lower(), b.strip().lower()
            return a == b or a in b or b in a

        submitted_state   = state.strip()
        submitted_city    = city.strip()
        submitted_pincode = postal_code.strip() if postal_code else ""

        # ---- Step 1: Validate state ----------------------------------------
        # "Yffyfufufu, India" returns status OK (India centroid) — we MUST check
        # that the result type is administrative_area_level_1, not just "country".
        status_s, results_s = _call_geocode(f"{submitted_state}, {country_str}")
        if status_s != "OK" or not results_s:
            return {"success": False, "message": "Please write the correct 'state'"}
        if "administrative_area_level_1" not in _result_types(results_s[0]):
            return {"success": False, "message": "Please write the correct 'state'"}

        # ---- Step 2: Validate city + state (NO postal code) -----------------
        # Excluding PIN ensures a valid PIN cannot anchor Google into accepting
        # a garbage city name.
        status_cs, results_cs = _call_geocode(
            f"{submitted_city}, {submitted_state}, {country_str}"
        )
        if status_cs != "OK" or not results_cs:
            return {"success": False, "message": "Please write the correct 'city'"}

        city_types = _result_types(results_cs[0])
        # Recognized city-level types in Google's geocoding taxonomy
        city_level_types = {
            "locality", "administrative_area_level_2", "administrative_area_level_3",
            "administrative_area_level_4", "administrative_area_level_5",
            "sublocality", "sublocality_level_1", "neighborhood",
        }
        if not city_level_types.intersection(city_types):
            # Special case: union territories like Delhi where city == state
            # Google may return administrative_area_level_1 for "Delhi, Delhi, India"
            city_is_same_as_state = submitted_city.lower() == submitted_state.lower()
            if not (city_is_same_as_state and "administrative_area_level_1" in city_types):
                return {"success": False, "message": "Please write the correct 'city'"}

        # ---- Step 3: Validate postal code -----------------------------------
        results_pin = []
        if submitted_pincode:
            # Quick format check: Indian PINs must be exactly 6 digits
            if country_str.lower() == "india":
                if not (submitted_pincode.isdigit() and len(submitted_pincode) == 6):
                    return {"success": False, "message": "Please write the correct 'postal_code'"}

            status_p, results_pin = _call_geocode(f"{submitted_pincode}, {country_str}")
            if status_p != "OK" or not results_pin:
                return {"success": False, "message": "Please write the correct 'postal_code'"}
            # Verify Google recognized it as an actual postal code area
            if "postal_code" not in _result_types(results_pin[0]):
                return {"success": False, "message": "Please write the correct 'postal_code'"}

            # ---- Step 4: PIN ↔ State cross-check ----------------------------
            pin_state = _get_state_from_result(results_pin[0])
            if pin_state and not _names_match(submitted_state, pin_state):
                return {"success": False, "message": "Please write the correct 'state'"}

        # ---- Step 5: Geocode full address for precise lat/lng ---------------
        parts = [
            str(house_building_flat_no).strip(),
            locality.strip() if locality else None,
            submitted_city,
            submitted_state,
            submitted_pincode if submitted_pincode else None,
            country_str,
        ]
        full_query = ", ".join(p for p in parts if p)
        status_full, results_full = _call_geocode(full_query)

        if status_full == "OK" and results_full:
            loc = results_full[0]["geometry"]["location"]
            return {"success": True, "lat": loc["lat"], "lng": loc["lng"]}

        # Fall back to city-level coordinates
        loc = results_cs[0]["geometry"]["location"]
        return {"success": True, "lat": loc["lat"], "lng": loc["lng"]}

    except requests.exceptions.Timeout:
        return {"success": False, "message": "Address geocoding timed out. Please try again."}
    except Exception as e:
        frappe.log_error(f"Forward Geocoding Error: {str(e)}", "Location API Error")
        return {"success": False, "message": "Could not resolve address coordinates. Please try again."}


@frappe.whitelist(allow_guest=False)
def save_user_address(
    customer_id,
    formatted_address,
    house_building_flat_no,
    city,
    address_label="Home",
    address_type="Shipping",
    block_gali_tower=None,
    landmark=None,
    locality=None,
    state=None,
    postal_code=None,
    country="India",
    latitude=None,
    longitude=None,
    place_id=None,
    is_default=0,
    city_id=None,
    area_master=None,
    mobile_no=None
):
    """
    Save a new address for a customer (Google Maps address).

    This API saves address to the Address doctype in the same format as admin,
    with address ID as: customer_id-address_label-address_type

    Args:
        customer_id (str): Customer identifier - can be:
                          - Mobile number (e.g., "9876543210")
                          - Email (e.g., "user@gmail.com") for Gmail/Facebook login
                          - Customer ID (e.g., "CUST-21-03-26-001")
        formatted_address (str): Full formatted address from Google (required)
        house_building_flat_no (str): House/Building/Flat number (required)
        city (str): City name (required)
        address_label (str): Label like "Home", "Office", "Other" (default: "Home")
        address_type (str): Type like "Shipping", "Billing" (default: "Shipping")
        block_gali_tower (str): Block/Gali/Tower - maps to lane_number (optional)
        landmark (str): Nearby landmark - maps to address_line2 (optional)
        locality (str): Locality/Area name (optional)
        state (str): State name (required - use Google Places API to get this)
        postal_code (str): Postal/ZIP code - maps to pincode (optional)
        country (str): Country name (default: "India")
        latitude (float): GPS latitude coordinate (optional)
        longitude (float): GPS longitude coordinate (optional)
        place_id (str): Google Place ID for reference (optional)
        is_default (int): Set as default address - 1 or 0 (default: 0)
        city_id (str): City ID reference (optional)
        area_master (str): Area Master reference (optional)
        mobile_no (str): Mobile number to save with the address (optional)

    Returns:
        dict: Success status with saved address details

    Example Request:
        POST /api/method/sindhiapp.sindhiapp.location_api.save_user_address
        Headers: Authorization: token <api_key>:<api_secret>
        Body: {
            "customer_id": "9876543210",
            "formatted_address": "Mohan Garden, Uttam Nagar, New Delhi - 110059",
            "house_building_flat_no": "123",
            "city": "New Delhi",
            "address_label": "Home",
            "address_type": "Shipping",
            "locality": "Uttam Nagar",
            "postal_code": "110059",
            "latitude": 28.6139,
            "longitude": 77.2090,
            "is_default": 1
        }
    """
    from sindhiapp.utils.common_util import validate_mobile_no

    try:
        # Validate customer_id
        if not customer_id:
            return {
                "status": False,
                "message": "Customer ID is required"
            }

        # Validate and resolve customer_id (supports mobile number, email, or customer ID)
        resolved_customer_id = None
        cust = None

        # Case 1: Check if customer_id is a valid mobile number
        if validate_mobile_no(customer_id):
            cust = frappe.get_list('Customer', filters={'mobile_number': customer_id}, fields=['name', 'default_address', 'full_name'])
            if cust:
                resolved_customer_id = cust[0]['name']

        # Case 2: Check if customer_id is an email (for Gmail/Facebook login users)
        elif customer_id and '@' in customer_id:
            cust = frappe.get_list('Customer', filters={'email': customer_id}, fields=['name', 'default_address', 'full_name'])
            if cust:
                resolved_customer_id = cust[0]['name']

        # Case 3: Check if customer_id is a direct Customer ID (CUST-XXXX format)
        elif customer_id and frappe.db.exists('Customer', customer_id):
            cust = frappe.get_list('Customer', filters={'name': customer_id}, fields=['name', 'default_address', 'full_name'])
            if cust:
                resolved_customer_id = cust[0]['name']

        if not resolved_customer_id or not cust:
            return {
                "status": False,
                "message": "Customer not found"
            }

        # Validate required fields
        if not formatted_address or not formatted_address.strip():
            return {
                "status": False,
                "message": "Full address (formatted_address) is required"
            }

        if not house_building_flat_no or not str(house_building_flat_no).strip():
            return {
                "status": False,
                "message": "House/Building/Flat No is required"
            }

        if not city or not city.strip():
            return {
                "status": False,
                "message": "City is required"
            }

        # Validate state - REQUIRED field in Frappe Address doctype
        if not state or not state.strip():
            return {
                "status": False,
                "message": "State/Province is required"
            }

        # Validate coordinates if provided
        if latitude:
            try:
                latitude = float(latitude)
                if not (-90 <= latitude <= 90):
                    return {
                        "status": False,
                        "message": "Latitude must be between -90 and 90"
                    }
            except ValueError:
                return {
                    "status": False,
                    "message": "Invalid latitude value"
                }

        if longitude:
            try:
                longitude = float(longitude)
                if not (-180 <= longitude <= 180):
                    return {
                        "status": False,
                        "message": "Longitude must be between -180 and 180"
                    }
            except ValueError:
                return {
                    "status": False,
                    "message": "Invalid longitude value"
                }

        # Always validate address fields via forward geocoding regardless of whether
        # lat/lng were provided.  The app sends device GPS coords even on the
        # "Add Address Manually" screen, so checking only when lat/lng are absent
        # lets garbage city/state through when GPS is present.
        frappe.log_error(
            f"[save_user_address] Geocoding validation triggered. city={city!r} state={state!r} postal_code={postal_code!r} lat={latitude!r} lng={longitude!r}",
            "Address Geocoding Debug"
        )
        geo_result = _forward_geocode_address(
            house_building_flat_no=house_building_flat_no,
            city=city,
            state=state,
            country=country,
            locality=locality,
            postal_code=postal_code,
        )
        frappe.log_error(
            f"[save_user_address] Geocoding result: {geo_result}",
            "Address Geocoding Debug"
        )
        if not geo_result.get("success"):
            return {
                "status": False,
                "message": geo_result.get("message")
            }
        # Use app-provided lat/lng (GPS is more precise) if available,
        # otherwise fall back to the geocoded coordinates.
        if not latitude or not longitude:
            latitude = geo_result.get("lat")
            longitude = geo_result.get("lng")

        # Validate address_label
        valid_labels = ["Home", "Office", "Other"]
        if address_label not in valid_labels:
            address_label = "Other"

        # Validate address_type
        valid_types = ["Shipping", "Billing", "Office", "Personal", "Plant", "Postal", "Shop", "Subsidiary", "Warehouse", "Current", "Permanent", "Other"]
        if address_type not in valid_types:
            address_type = "Shipping"

        # Convert is_default to proper value
        is_default = 1 if str(is_default) in ["1", "true", "True", True] else 0

        # Check if this is the first address for the customer
        existing_addresses = frappe.get_list(
            'Address',
            filters=[['name', 'like', '%' + resolved_customer_id + '%'], ['is_delete', '=', 0]],
            fields=['name']
        )
        if len(existing_addresses) == 0:
            is_default = 1

        # Create the address document (same as admin's create_address)
        ad_new_doc = frappe.new_doc("Address")
        ad_new_doc.address_type = address_type
        ad_new_doc.address_title = resolved_customer_id  # This creates name as: customer_id-address_type
        ad_new_doc.address_line1 = formatted_address.strip()
        ad_new_doc.address_line2 = landmark.strip() if landmark else (address_label if address_label else "")
        ad_new_doc.flat_number = str(house_building_flat_no).strip()
        ad_new_doc.lane_number = block_gali_tower.strip() if block_gali_tower else ""
        ad_new_doc.city = city.strip()
        ad_new_doc.pincode = postal_code.strip() if postal_code else ""
        ad_new_doc.state = state.strip()
        ad_new_doc.country = country.strip() if country else "India"
        ad_new_doc.city_id = city_id if city_id else ""

        if mobile_no:
            ad_new_doc.mobile_no = str(mobile_no).strip()

        if latitude:
            ad_new_doc.latitude = latitude
        if longitude:
            ad_new_doc.longitude = longitude

        if area_master:
            ad_new_doc.area_master = area_master
        else:
            ad_new_doc.area_master = ""
            ad_new_doc.area_name = ""

        # Insert the address
        add_val = ad_new_doc.insert(ignore_permissions=True)
        address_name = add_val.name

        # Create Dynamic Link to Customer (same as admin's create_address)
        new_child = frappe.new_doc("Dynamic Link")
        new_child.link_doctype = "Customer"
        new_child.link_name = resolved_customer_id
        new_child.parent = address_name
        new_child.parenttype = "Address"
        new_child.parentfield = "links"
        new_child.link_title = resolved_customer_id
        new_child.insert(ignore_permissions=True)

        # Set as default address if requested or if first address
        if is_default:
            cust_doc = frappe.get_doc('Customer', resolved_customer_id)
            cust_doc.default_address = address_name
            cust_doc.save(ignore_permissions=True)
        else:
            # If no default address exists, set this as default
            cust_doc = frappe.get_doc('Customer', resolved_customer_id)
            if not cust_doc.default_address:
                cust_doc.default_address = address_name
                cust_doc.save(ignore_permissions=True)

        frappe.db.commit()

        return {
            "status": True,
            "message": "Address saved successfully",
            "data": {
                "address_id": address_name,
                "name": address_name,
                "customer_id": resolved_customer_id,
                "address_type": ad_new_doc.address_type,
                "address_title": ad_new_doc.address_title,
                "address_line1": ad_new_doc.address_line1,
                "address_line2": ad_new_doc.address_line2,
                "flat_number": ad_new_doc.flat_number,
                "lane_number": ad_new_doc.lane_number,
                "city": ad_new_doc.city,
                "state": ad_new_doc.state,
                "country": ad_new_doc.country,
                "pincode": ad_new_doc.pincode,
                "city_id": ad_new_doc.city_id,
                "area_master": ad_new_doc.area_master,
                "mobile_no": ad_new_doc.mobile_no or "",
                "latitude": ad_new_doc.latitude,
                "longitude": ad_new_doc.longitude,
                "is_default": is_default,
                "default_address": is_default,
                "created_at": str(ad_new_doc.creation)
            }
        }

    except frappe.exceptions.DuplicateEntryError:
        return {
            "status": False,
            "message": "Address already exists"
        }
    except Exception as e:
        frappe.log_error(f"Save User Address Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": f"Failed to save address: {str(e)}"
        }


@frappe.whitelist(allow_guest=False)
def get_user_addresses(customer_id=None):
    """
    Get all saved addresses for a customer.

    This API retrieves the list of saved addresses for a customer
    to display on the "Select Address" screen.

    Args:
        customer_id (str): Customer identifier - can be:
                          - Mobile number (e.g., "9876543210")
                          - Email (e.g., "user@gmail.com") for Gmail/Facebook login
                          - Customer ID (e.g., "CUST-21-03-26-001")

    Returns:
        dict: List of saved addresses with their details

    Example Request:
        POST /api/method/sindhiapp.sindhiapp.location_api.get_user_addresses
        Headers: Authorization: token <api_key>:<api_secret>
        Body: {"customer_id": "9876543210"}

    Example Response:
        {
            "status": true,
            "message": "Addresses fetched successfully",
            "data": {
                "addresses": [...],
                "total_count": 3,
                "default_address": {...}
            }
        }
    """
    from sindhiapp.utils.common_util import validate_mobile_no

    try:
        if not customer_id:
            return {
                "status": False,
                "message": "Customer ID is required"
            }

        # Validate and resolve customer_id (supports mobile number, email, or customer ID)
        resolved_customer_id = None
        cust = None

        # Case 1: Check if customer_id is a valid mobile number
        if validate_mobile_no(customer_id):
            cust = frappe.get_list('Customer', filters={'mobile_number': customer_id}, fields=['name', 'default_address', 'mobile_number'])
            if cust:
                resolved_customer_id = cust[0]['name']

        # Case 2: Check if customer_id is an email (for Gmail/Facebook login users)
        elif customer_id and '@' in customer_id:
            cust = frappe.get_list('Customer', filters={'email': customer_id}, fields=['name', 'default_address', 'mobile_number'])
            if cust:
                resolved_customer_id = cust[0]['name']

        # Case 3: Check if customer_id is a direct Customer ID (CUST-XXXX format)
        elif customer_id and frappe.db.exists('Customer', customer_id):
            cust = frappe.get_list('Customer', filters={'name': customer_id}, fields=['name', 'default_address', 'mobile_number'])
            if cust:
                resolved_customer_id = cust[0]['name']

        if not resolved_customer_id or not cust:
            return {
                "status": False,
                "message": "Customer not found"
            }

        default_addr_name = cust[0].get('default_address') if cust else None

        # Get mobile number for searching addresses saved with mobile format
        mobile_number = cust[0].get('mobile_number') if cust else None
        if not mobile_number:
            # Fetch mobile number from Customer
            mobile_number = frappe.db.get_value('Customer', resolved_customer_id, 'mobile_number')

        # Fetch all addresses for the customer from Address doctype
        # Search by BOTH customer ID and mobile number to find all addresses
        address_filters = [['is_delete', '=', 0]]

        # Build OR condition: name contains customer_id OR name contains mobile_number
        addresses = []

        # Search by customer ID
        addresses_by_cust_id = frappe.get_list(
            'Address',
            filters=[['name', 'like', '%' + resolved_customer_id + '%'], ['is_delete', '=', 0]],
            fields=[
                'name',
                'address_type',
                'address_title',
                'address_line1',
                'address_line2',
                'flat_number',
                'lane_number',
                'city',
                'state',
                'country',
                'pincode',
                'area_master',
                'area_name',
                'city_id',
                'latitude',
                'longitude',
                'mobile_no',
                'creation',
                'modified'
            ],
            order_by='creation desc'
        )
        addresses.extend(addresses_by_cust_id)

        # Also search by mobile number if available
        if mobile_number and mobile_number != resolved_customer_id:
            addresses_by_mobile = frappe.get_list(
                'Address',
                filters=[['name', 'like', '%' + mobile_number + '%'], ['is_delete', '=', 0]],
                fields=[
                    'name',
                    'address_type',
                    'address_title',
                    'address_line1',
                    'address_line2',
                    'flat_number',
                    'lane_number',
                    'city',
                    'state',
                    'country',
                    'pincode',
                    'area_master',
                    'area_name',
                    'city_id',
                    'latitude',
                    'longitude',
                    'mobile_no',
                    'creation',
                    'modified'
                ],
                order_by='creation desc'
            )
            # Add only unique addresses (avoid duplicates)
            existing_names = [a['name'] for a in addresses]
            for addr in addresses_by_mobile:
                if addr['name'] not in existing_names:
                    addresses.append(addr)

        # Format the addresses
        formatted_addresses = []
        default_address = None

        for addr in addresses:
            is_default = 1 if addr['name'] == default_addr_name else 0

            address_data = {
                "address_id": addr['name'],
                "name": addr['name'],
                "address_type": addr['address_type'],
                "address_title": addr['address_title'],
                "address_line1": addr['address_line1'],
                "address_line2": addr['address_line2'],
                "flat_number": addr['flat_number'],
                "lane_number": addr['lane_number'],
                "city": addr['city'],
                "state": addr['state'],
                "country": addr['country'],
                "pincode": addr['pincode'],
                "area_master": addr['area_master'],
                "area_name": addr['area_name'],
                "city_id": addr['city_id'],
                "mobile_no": addr.get('mobile_no') or "",
                "coordinates": {
                    "lat": float(addr['latitude']) if addr.get('latitude') else None,
                    "lng": float(addr['longitude']) if addr.get('longitude') else None
                },
                "is_default": is_default,
                "default_address": is_default,
                "created_at": str(addr['creation']),
                "updated_at": str(addr['modified'])
            }

            formatted_addresses.append(address_data)

            if is_default:
                default_address = address_data

        return {
            "status": True,
            "message": "Addresses fetched successfully",
            "data": {
                "customer_id": resolved_customer_id,
                "addresses": formatted_addresses,
                "total_count": len(formatted_addresses),
                "default_address": default_address
            }
        }

    except Exception as e:
        frappe.log_error(f"Get User Addresses Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": f"Failed to get addresses: {str(e)}"
        }


def build_display_address(addr):
    """
    Build a user-friendly display address string from address components.
    
    Args:
        addr: Address record with all fields
    
    Returns:
        str: Formatted display address
    """
    parts = []
    
    if addr.house_building_flat_no:
        parts.append(f"House No. {addr.house_building_flat_no}")
    
    if addr.block_gali_tower:
        parts.append(addr.block_gali_tower)
    
    if addr.locality:
        parts.append(addr.locality)
    
    if addr.landmark:
        parts.append(f"Near {addr.landmark}")
    
    if addr.city:
        parts.append(addr.city)
    
    if addr.postal_code:
        parts.append(f"- {addr.postal_code}")
    
    return ", ".join(parts)


@frappe.whitelist(allow_guest=False)
def update_user_address(
    address_id,
    formatted_address=None,
    house_building_flat_no=None,
    city=None,
    address_label=None,
    block_gali_tower=None,
    landmark=None,
    locality=None,
    state=None,
    postal_code=None,
    country=None,
    latitude=None,
    longitude=None,
    place_id=None,
    is_default=None
):
    """
    Update an existing saved address.

    Args:
        address_id (str): The address ID to update (required)
        ... (same fields as save_user_address, all optional)

    Returns:
        dict: Success status with updated address details
    """
    try:
        current_user = frappe.session.user

        if current_user == "Guest":
            return {
                "status": False,
                "message": "Authentication required"
            }

        if not address_id:
            return {
                "status": False,
                "message": "Address ID is required"
            }

        # Check if address exists in Address doctype
        if not frappe.db.exists("Address", address_id):
            return {
                "status": False,
                "message": "Address not found"
            }

        address_doc = frappe.get_doc("Address", address_id)

        # Get the customer linked to this address
        customer_id = None
        links = frappe.get_all("Dynamic Link", filters={"parent": address_id, "link_doctype": "Customer"}, fields=["link_name"])
        if links:
            customer_id = links[0]['link_name']

        # Update only provided fields - map to Address doctype fields
        if formatted_address is not None:
            address_doc.address_line1 = formatted_address.strip()

        if house_building_flat_no is not None:
            address_doc.flat_number = str(house_building_flat_no).strip()

        if city is not None:
            address_doc.city = city.strip()

        if address_label is not None:
            address_doc.address_line2 = address_label

        if block_gali_tower is not None:
            address_doc.lane_number = block_gali_tower.strip() if block_gali_tower else ""

        if landmark is not None:
            address_doc.address_line2 = landmark.strip() if landmark else ""

        if state is not None:
            address_doc.state = state.strip() if state else ""

        if postal_code is not None:
            address_doc.pincode = postal_code.strip() if postal_code else ""

        if country is not None:
            address_doc.country = country.strip() if country else "India"

        if latitude is not None:
            address_doc.latitude = float(latitude) if latitude else None

        if longitude is not None:
            address_doc.longitude = float(longitude) if longitude else None

        address_doc.save(ignore_permissions=True)
        frappe.db.commit()

        # Handle default address on Customer
        if is_default is not None and customer_id:
            is_default_val = 1 if str(is_default) in ["1", "true", "True", True] else 0
            if is_default_val:
                cust_doc = frappe.get_doc('Customer', customer_id)
                cust_doc.default_address = address_id
                cust_doc.save(ignore_permissions=True)
                frappe.db.commit()

        return {
            "status": True,
            "message": "Address updated successfully",
            "data": {
                "address_id": address_doc.name,
                "user": customer_id,
                "address_label": address_doc.address_line2,
                "formatted_address": address_doc.address_line1,
                "house_building_flat_no": address_doc.flat_number,
                "block_gali_tower": address_doc.lane_number,
                "landmark": address_doc.address_line2,
                "locality": address_doc.address_line2,
                "city": address_doc.city,
                "state": address_doc.state,
                "postal_code": address_doc.pincode,
                "country": address_doc.country,
                "latitude": address_doc.latitude,
                "longitude": address_doc.longitude,
                "is_default": 1 if (customer_id and frappe.db.get_value('Customer', customer_id, 'default_address') == address_id) else 0,
                "updated_at": str(address_doc.modified)
            }
        }

    except Exception as e:
        frappe.log_error(f"Update User Address Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": f"Failed to update address: {str(e)}"
        }


@frappe.whitelist(allow_guest=False)
def delete_user_address(address_id):
    """
    Delete a saved address.

    Args:
        address_id (str): The address ID to delete

    Returns:
        dict: Success status
    """
    try:
        current_user = frappe.session.user

        if current_user == "Guest":
            return {
                "status": False,
                "message": "Authentication required"
            }

        if not address_id:
            return {
                "status": False,
                "message": "Address ID is required"
            }

        # Check if address exists in Address doctype
        if not frappe.db.exists("Address", address_id):
            return {
                "status": False,
                "message": "Address not found"
            }

        address_doc = frappe.get_doc("Address", address_id)

        # Get the customer linked to this address
        customer_id = None
        links = frappe.get_all("Dynamic Link", filters={"parent": address_id, "link_doctype": "Customer"}, fields=["link_name"])
        if links:
            customer_id = links[0]['link_name']

        # Check if this was the default address
        was_default = False
        if customer_id:
            default_addr = frappe.db.get_value('Customer', customer_id, 'default_address')
            was_default = (default_addr == address_id)

        # Soft delete by setting is_delete flag (same as custom_api.address_delete)
        address_doc.is_delete = 1
        address_doc.save(ignore_permissions=True)
        frappe.db.commit()

        # If deleted address was default, clear it and set another
        if was_default and customer_id:
            # Clear the default address first
            cust_doc = frappe.get_doc('Customer', customer_id)
            cust_doc.default_address = ""
            cust_doc.save(ignore_permissions=True)

            # Find another address to set as default
            remaining = frappe.get_list(
                "Address",
                filters=[['name', 'like', '%' + customer_id + '%'], ['is_delete', '=', 0]],
                fields=["name"],
                order_by="creation desc",
                limit=1
            )

            if remaining:
                cust_doc.default_address = remaining[0]['name']
                cust_doc.save(ignore_permissions=True)

            frappe.db.commit()

        return {
            "status": True,
            "message": "Address deleted successfully",
            "data": {
                "deleted_address_id": address_id
            }
        }

    except Exception as e:
        frappe.log_error(f"Delete User Address Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": f"Failed to delete address: {str(e)}"
        }


@frappe.whitelist(allow_guest=False)
def set_default_address(address_id):
    """
    Set an address as the default address for the user.

    Args:
        address_id (str): The address ID to set as default

    Returns:
        dict: Success status with updated address
    """
    try:
        current_user = frappe.session.user

        if current_user == "Guest":
            return {
                "status": False,
                "message": "Authentication required"
            }

        if not address_id:
            return {
                "status": False,
                "message": "Address ID is required"
            }

        # Check if address exists in Address doctype
        if not frappe.db.exists("Address", address_id):
            return {
                "status": False,
                "message": "Address not found"
            }

        address_doc = frappe.get_doc("Address", address_id)

        # Get the customer linked to this address
        customer_id = None
        links = frappe.get_all("Dynamic Link", filters={"parent": address_id, "link_doctype": "Customer"}, fields=["link_name"])
        if links:
            customer_id = links[0]['link_name']

        if not customer_id:
            return {
                "status": False,
                "message": "Address is not linked to any customer"
            }

        # Set this address as default on Customer doctype
        cust_doc = frappe.get_doc('Customer', customer_id)
        cust_doc.default_address = address_id
        cust_doc.save(ignore_permissions=True)
        frappe.db.commit()

        return {
            "status": True,
            "message": "Default address updated successfully",
            "data": {
                "address_id": address_doc.name,
                "address_label": address_doc.address_line2,
                "formatted_address": address_doc.address_line1,
                "is_default": 1
            }
        }

    except Exception as e:
        frappe.log_error(f"Set Default Address Error: {str(e)}", "Location API Error")
        return {
            "status": False,
            "message": f"Failed to set default address: {str(e)}"
        }
