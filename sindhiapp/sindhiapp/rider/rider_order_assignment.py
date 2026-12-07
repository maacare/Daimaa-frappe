"""
Rider-Based Order Assignment Flow
Handles order assignment to riders and real-time order management from rider app
"""

import frappe
import json
import math
import random
import string
import requests
from datetime import datetime, timedelta
from frappe import enqueue
from frappe.utils import now_datetime
import pytz
from sindhiapp.utils.api_response import api_response
from sindhiapp.utils.validate_request import validate_request
from sindhiapp.location_api import get_google_maps_api_key, get_live_location_redis
from sindhiapp.rider import multi_order as _mo


# =====================================================
# UTILITY: Update rider_workflow column on Rider table
# =====================================================

def _update_rider_workflow(rider_id, workflow_state):
	"""
	Update rider.rider_workflow to reflect the current order workflow state.
	Called in parallel whenever order.workflow_state changes via a rider action.
	"""
	try:
		if rider_id and frappe.db.exists("Rider", rider_id):
			frappe.db.set_value("Rider", rider_id, "rider_workflow", workflow_state, update_modified=False)
			frappe.db.commit()
	except Exception as e:
		try:
			frappe.log_error(message=str(e), title="Update Rider Workflow Error")
		except Exception:
			pass


# =====================================================
# UTILITY: Haversine distance between two GPS points
# =====================================================

def haversine_km(lat1, lng1, lat2, lng2):
	"""
	Calculate straight-line distance between two GPS coordinates in km.
	Uses Haversine formula — accurate for small to medium distances.
	"""
	R = 6371.0  # Earth radius in km
	phi1, phi2 = math.radians(lat1), math.radians(lat2)
	dphi    = math.radians(lat2 - lat1)
	dlambda = math.radians(lng2 - lng1)
	a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
	return round(2 * R * math.asin(math.sqrt(a)), 6)


def _ensure_delivery_history_distance_columns():
	"""
	One-time migration: add actual distance/time columns to tabDelivery_History.
	Safe to call repeatedly — silently skips if columns already exist.
	"""
	cols = [
		("actual_forward_distance",  "DECIMAL(10,3) NOT NULL DEFAULT 0"),
		("actual_backward_distance", "DECIMAL(10,3) NOT NULL DEFAULT 0"),
		("actual_forward_time",      "INT NOT NULL DEFAULT 0"),
		("actual_backward_time",     "INT NOT NULL DEFAULT 0"),
	]
	for col, defn in cols:
		try:
			frappe.db.sql(f"ALTER TABLE `tabDelivery_History` ADD COLUMN `{col}` {defn}")
			frappe.db.commit()
		except Exception:
			pass  # column already exists — ignore


# =====================================================
# UTILITY: Generate and Create Delivery Records
# =====================================================

def generate_delivery_code():
	"""
	Generate a unique delivery code like DEL000001, DEL000002, etc.
	Queries tabDelivery_History directly — no dependency on Delivery DocType.
	"""
	try:
		# Query tabDelivery_History directly (source of truth)
		result = frappe.db.sql("""
			SELECT `name` FROM `tabDelivery_History`
			WHERE `name` LIKE 'DEL%'
			ORDER BY `creation` DESC
			LIMIT 1
		""")

		if result and result[0][0]:
			last_code = result[0][0]
			if last_code.startswith("DEL"):
				try:
					last_num = int(last_code[3:])
					next_num = last_num + 1
				except:
					next_num = 1
			else:
				next_num = 1
		else:
			next_num = 1

		delivery_code = f"DEL{str(next_num).zfill(6)}"

		# Safety: if this code already exists, increment until unique
		max_tries = 100
		while max_tries > 0:
			exists = frappe.db.sql(
				"SELECT COUNT(*) FROM `tabDelivery_History` WHERE `name` = %s",
				delivery_code
			)
			if exists[0][0] == 0:
				break
			next_num += 1
			delivery_code = f"DEL{str(next_num).zfill(6)}"
			max_tries -= 1

		return delivery_code
	except:
		# Fallback: use microsecond timestamp (more unique than seconds)
		import time
		return f"DEL{int(time.time() * 1000) % 10000000:07d}"


def create_delivery_record(order_id, rider_id):
	"""
	Create a Delivery record when rider marks order as "Picked Up"

	Copies relevant data from Order table and saves in Delivery table
	for admin dashboard and analytics.

	Args:
		order_id: Order ID
		rider_id: Rider ID

	Returns:
		dict: {"status": bool, "delivery_code": str, "message": str}
	"""
	try:
		# ✅ Fetch order details
		order = frappe.get_doc("Order", order_id)

		# ✅ Get customer details
		customer_id = order.customer_id if hasattr(order, 'customer_id') else None
		if not customer_id:
			# Try to find customer by mobile number
			cust_list = frappe.db.get_list(
				"Customer",
				filters={"mobile_number": order.customer_mob_no},
				fields=["name"],
				limit=1,
				ignore_permissions=True
			)
			if cust_list:
				customer_id = cust_list[0]["name"]

		# ✅ Generate unique delivery code
		delivery_code = generate_delivery_code()

		# ✅ Get coordinates for distance calculation
		distance_km = "TBD"
		estimated_delivery_time_minutes = "TBD"

		try:
			from sindhiapp.rider.rider_order_assignment import get_order_delivery_coordinates, get_rider_live_or_cached_location, get_distance_and_time

			coord_result = get_order_delivery_coordinates(order_id, order)
			if coord_result.get("status"):
				rider_location = get_rider_live_or_cached_location(rider_id)
				if rider_location:
					dist_result = get_distance_and_time(
						rider_location.get("lat"),
						rider_location.get("lng"),
						coord_result.get("lat"),
						coord_result.get("lng"),
						mode="driving"
					)
					if dist_result.get("status"):
						# Extract numeric distance
						dist_str = dist_result.get("distance", "")
						if isinstance(dist_str, str) and " km" in dist_str:
							distance_km = float(dist_str.replace(" km", ""))
						else:
							distance_km = dist_result.get("distance_km", "TBD")

						# Extract numeric time
						time_str = dist_result.get("estimated_time", "")
						if isinstance(time_str, str) and " mins" in time_str:
							estimated_delivery_time_minutes = int(time_str.replace(" mins", ""))
						else:
							estimated_delivery_time_minutes = dist_result.get("estimated_time_minutes", "TBD")
		except:
			pass

		# ✅ Build delivery location string
		delivery_location = ""
		address_parts = []
		if order.address_line1:
			address_parts.append(order.address_line1)
		if order.flat_number:
			address_parts.append(f"Flat {order.flat_number}")
		if order.lane_number:
			address_parts.append(f"Lane {order.lane_number}")
		if order.area:
			address_parts.append(order.area)
		if order.city:
			address_parts.append(order.city)

		delivery_location = ", ".join(address_parts)

		# ✅ Prepare values for direct SQL INSERT (bypasses DocType validation)
		current_time = now_datetime()
		distance_val = distance_km if isinstance(distance_km, (int, float)) else 0
		time_val = estimated_delivery_time_minutes if isinstance(estimated_delivery_time_minutes, int) else 0

		# ✅ Direct SQL INSERT into tabDelivery_History
		frappe.db.sql("""
			INSERT INTO `tabDelivery_History` (
				`name`, `creation`, `modified`, `modified_by`, `owner`, `docstatus`,
				`idx`, `delivery_code`, `order_id`, `rider_id`, `customer_id`,
				`pickup_location`, `delivery_location`, `distance_km`,
				`estimated_delivery_time_minutes`, `date_time_delivery`,
				`order_value`, `payment_status`, `address_line1`, `flat_number`,
				`lane_number`, `area`, `city`, `state`, `pincode`,
				`status`, `created_at`
			) VALUES (
				%(name)s, %(creation)s, %(modified)s, %(modified_by)s, %(owner)s, 0,
				0, %(delivery_code)s, %(order_id)s, %(rider_id)s, %(customer_id)s,
				%(pickup_location)s, %(delivery_location)s, %(distance_km)s,
				%(estimated_delivery_time_minutes)s, %(date_time_delivery)s,
				%(order_value)s, %(payment_status)s, %(address_line1)s, %(flat_number)s,
				%(lane_number)s, %(area)s, %(city)s, %(state)s, %(pincode)s,
				%(status)s, %(created_at)s
			)
		""", {
			"name": delivery_code,
			"creation": current_time,
			"modified": current_time,
			"modified_by": frappe.session.user,
			"owner": frappe.session.user,
			"delivery_code": delivery_code,
			"order_id": order_id,
			"rider_id": rider_id,
			"customer_id": customer_id,
			"pickup_location": "Store",
			"delivery_location": delivery_location,
			"distance_km": distance_val,
			"estimated_delivery_time_minutes": time_val,
			"date_time_delivery": current_time,
			"order_value": order.total_amount_payable or 0,
			"payment_status": order.payment_status or "Pending",
			"address_line1": order.address_line1 or "",
			"flat_number": order.flat_number or "",
			"lane_number": order.lane_number or "",
			"area": order.area or "",
			"city": order.city or "",
			"state": order.state or "",
			"pincode": order.pincode or "",
			"status": "Pickup",
			"created_at": current_time
		})

		frappe.db.commit()

		# ✅ Log successful insert
		try:
			frappe.logger().info(f"✅ Delivery record inserted: {delivery_code} for Order {order_id}, Rider {rider_id}")
		except:
			pass

		return {
			"status": True,
			"delivery_code": delivery_code,
			"message": f"Delivery record created: {delivery_code}"
		}

	except frappe.exceptions.DuplicateEntryError:
		# If delivery code somehow already exists (very rare), try again
		return create_delivery_record(order_id, rider_id)
	except Exception as e:
		try:
			frappe.log_error(
				title="Delivery Record Creation Error",
				message=f"Failed to create delivery record for {order_id}: {str(e)}"
			)
		except:
			pass
		return {
			"status": False,
			"delivery_code": None,
			"message": f"Error creating delivery record: {str(e)}"
		}

def get_rider_live_or_cached_location(rider_id):
	"""
	Get rider location with smart fallback strategy (OPTIMIZED)

	Priority:
	1. Redis live location (real-time, <1ms)
	2. Database User Location (most recent, ~50ms)
	3. Rider's last_location field (stored, ~10ms)
	4. None if nothing available

	Args:
		rider_id (str): Rider ID

	Returns:
		dict: {"lat": float, "lng": float} or None
	"""
	try:
		# ===== TIER 1: Redis (Live Location) =====
		live_location = get_live_location_redis(rider_id)
		if live_location and live_location.get("lat") and live_location.get("lng"):
			return {"lat": live_location.get("lat"), "lng": live_location.get("lng")}

		# ===== TIER 2: Database (Most Recent Location) =====
		try:
			recent_location = frappe.db.get_list(
				"User Location",
				filters={"user": rider_id},
				fields=["latitude", "longitude"],
				order_by="creation desc",
				limit=1,
				ignore_permissions=True
			)

			if recent_location and recent_location[0].get("latitude") and recent_location[0].get("longitude"):
				return {
					"lat": float(recent_location[0].get("latitude")),
					"lng": float(recent_location[0].get("longitude"))
				}
		except:
			pass

		# ===== TIER 3: Rider's Stored Location Field =====
		try:
			rider_doc = frappe.get_doc("Rider", rider_id)
			if hasattr(rider_doc, 'last_lat') and hasattr(rider_doc, 'last_lng'):
				if rider_doc.last_lat and rider_doc.last_lng:
					return {"lat": float(rider_doc.last_lat), "lng": float(rider_doc.last_lng)}
		except:
			pass

		# No location found
		return None

	except Exception as e:
		return None


# =====================================================
# UTILITY: Calculate Distance & Estimated Time (Google Maps API)
# =====================================================

def get_distance_and_time(origin_lat, origin_lng, destination_lat, destination_lng, mode="driving"):
	"""
	Calculate distance and estimated time between two locations using Google Maps Distance Matrix API

	Args:
		origin_lat (float): Starting point latitude (rider location)
		origin_lng (float): Starting point longitude (rider location)
		destination_lat (float): Ending point latitude (delivery address)
		destination_lng (float): Ending point longitude (delivery address)
		mode (str): Travel mode - "driving", "bicycling", "transit", "walking" (default: "driving")

	Returns:
		dict: {
			"distance": "2.5 km",
			"distance_km": 2.5,
			"distance_meters": 2500,
			"estimated_time": "12 mins",
			"estimated_time_seconds": 720,
			"estimated_time_minutes": 12,
			"status": true/false,
			"error": error message if any
		}
	"""
	try:
		# Get Google Maps API key
		api_key = get_google_maps_api_key()

		# Build Distance Matrix API request
		url = "https://maps.googleapis.com/maps/api/distancematrix/json"

		params = {
			"origins": f"{origin_lat},{origin_lng}",
			"destinations": f"{destination_lat},{destination_lng}",
			"mode": mode,  # driving for delivery (can be overridden to bicycling)
			"key": api_key,
			"units": "metric"  # Use kilometers
		}

		response = requests.get(url, params=params, timeout=10)
		data = response.json()

		if data.get("status") != "OK":
			return {
				"status": False,
				"error": f"Google Maps API Error: {data.get('status')}",
				"distance": "TBD",
				"estimated_time": "TBD"
			}

		# Extract distance and duration from response
		rows = data.get("rows", [])
		if not rows or len(rows) == 0:
			return {
				"status": False,
				"error": "No route found",
				"distance": "TBD",
				"estimated_time": "TBD"
			}

		elements = rows[0].get("elements", [])
		if not elements or len(elements) == 0:
			return {
				"status": False,
				"error": "No route found between points",
				"distance": "TBD",
				"estimated_time": "TBD"
			}

		element = elements[0]
		if element.get("status") != "OK":
			return {
				"status": False,
				"error": f"Route calculation error: {element.get('status')}",
				"distance": "TBD",
				"estimated_time": "TBD"
			}

		# Extract distance and duration
		distance_meters = element.get("distance", {}).get("value", 0)
		duration_seconds = element.get("duration", {}).get("value", 0)

		distance_km = distance_meters / 1000
		duration_minutes = duration_seconds / 60

		# Format for display
		if distance_km < 1:
			distance_display = f"{distance_meters:.0f} m"
		else:
			distance_display = f"{distance_km:.1f} km"

		if duration_minutes < 1:
			time_display = f"{duration_seconds:.0f} secs"
		else:
			time_display = f"{int(round(duration_minutes))} mins"

		return {
			"status": True,
			"distance": distance_display,
			"distance_km": round(distance_km, 2),
			"distance_meters": distance_meters,
			"estimated_time": time_display,
			"estimated_time_seconds": duration_seconds,
			"estimated_time_minutes": int(round(duration_minutes))
		}

	except requests.exceptions.Timeout:
		frappe.logger().warning("Google Maps API timeout, returning TBD")
		return {
			"status": False,
			"error": "Distance calculation timeout",
			"distance": "TBD",
			"estimated_time": "TBD"
		}
	except Exception as e:
		try:
			frappe.log_error(f"Distance calculation error: {str(e)}", "Distance Matrix API Error")
		except:
			pass  # Silently skip if logging fails

		return {
			"status": False,
			"error": str(e),
			"distance": "TBD",
			"estimated_time": "TBD"
		}


def get_rider_and_order_location(rider_id, order_id, rider_lat=None, rider_lng=None):
	"""
	Get rider location and order delivery address for distance calculation

	Args:
		rider_id (str): Rider ID
		order_id (str): Order ID
		rider_lat (float): Optional - rider latitude (if already known)
		rider_lng (float): Optional - rider longitude (if already known)

	Returns:
		dict: {
			"rider_location": {"lat": float, "lng": float},
			"order_location": {"lat": float, "lng": float},
			"status": true/false,
			"error": error message if any
		}
	"""
	try:
		# Get rider location
		if rider_lat and rider_lng:
			rider_location = {"lat": float(rider_lat), "lng": float(rider_lng)}
		else:
			# Try to get from live location Redis
			live_location = get_live_location_redis(rider_id)
			if live_location:
				rider_location = {"lat": live_location.get("lat"), "lng": live_location.get("lng")}
			else:
				# No rider location available
				return {
					"status": False,
					"error": "Rider location not available. Rider must be online.",
					"rider_location": None,
					"order_location": None
				}

		# Get order delivery address
		try:
			order = frappe.get_doc("Order", order_id)
		except frappe.DoesNotExistError:
			return {
				"status": False,
				"error": "Order not found",
				"rider_location": None,
				"order_location": None
			}

		# Get order address coordinates
		# Try to get from saved address if available
		order_location = None

		if order.delivered_address_id:
			# Try to get address coordinates
			try:
				addr = frappe.get_doc("Address", order.delivered_address_id)
				if addr.latitude and addr.longitude:
					order_location = {"lat": float(addr.latitude), "lng": float(addr.longitude)}
			except:
				pass

		# Fallback: Use customer's default address if order address not found
		if not order_location and order.customer:
			try:
				customer = frappe.get_doc("Customer", order.customer)
				if customer.default_address:
					addr = frappe.get_doc("Address", customer.default_address)
					if addr.latitude and addr.longitude:
						order_location = {"lat": float(addr.latitude), "lng": float(addr.longitude)}
			except:
				pass

		# If still no address with coordinates, we can't calculate
		if not order_location:
			return {
				"status": False,
				"error": "Order delivery address coordinates not available",
				"rider_location": rider_location,
				"order_location": None
			}

		return {
			"status": True,
			"rider_location": rider_location,
			"order_location": order_location
		}

	except Exception as e:
		try:
			frappe.log_error(f"Get locations error: {str(e)}", "Location Retrieval Error")
		except:
			pass

		return {
			"status": False,
			"error": str(e),
			"rider_location": None,
			"order_location": None
		}


def get_coordinates_from_address(address_string, city="", state="", country="India"):
	"""
	Convert address string to lat/lng using Google Geocoding API

	Args:
		address_string (str): Full address or partial address
		city (str): City name (optional, helps accuracy)
		state (str): State name (optional)
		country (str): Country name (default: India)

	Returns:
		dict: {"lat": float, "lng": float, "status": True/False}
	"""
	try:
		if not address_string:
			return {"status": False, "error": "Address string required"}

		api_key = get_google_maps_api_key()

		# Build full address for geocoding
		full_address = address_string
		if city:
			full_address += f", {city}"
		if state:
			full_address += f", {state}"
		if country:
			full_address += f", {country}"

		url = "https://maps.googleapis.com/maps/api/geocode/json"
		params = {
			"address": full_address,
			"key": api_key
		}

		response = requests.get(url, params=params, timeout=10)
		data = response.json()

		if data.get("status") != "OK":
			return {
				"status": False,
				"error": f"Geocoding failed: {data.get('status')}",
				"lat": None,
				"lng": None
			}

		results = data.get("results", [])
		if not results:
			return {
				"status": False,
				"error": "No address found",
				"lat": None,
				"lng": None
			}

		location = results[0].get("geometry", {}).get("location", {})
		lat = location.get("lat")
		lng = location.get("lng")

		if lat and lng:
			return {
				"status": True,
				"lat": lat,
				"lng": lng,
				"formatted_address": results[0].get("formatted_address")
			}
		else:
			return {
				"status": False,
				"error": "Could not extract coordinates",
				"lat": None,
				"lng": None
			}

	except Exception as e:
		try:
			frappe.log_error(f"Geocoding error: {str(e)}", "Address Geocoding Error")
		except:
			pass  # Silently skip if logging fails

		return {
			"status": False,
			"error": str(e),
			"lat": None,
			"lng": None
		}


def build_order_delivery_address(order):
	"""
	Build complete delivery address string from Order columns

	Combines all available address fields from Order table to create
	a comprehensive address string for accurate geocoding.

	Priority order:
	1. Combine: address_line1 + flat_number + lane_number + area + address_line2
	2. Add city, state, pincode for context
	3. Fallback to just city+pincode if street address missing

	Args:
		order (Order doc): Order document with address fields

	Returns:
		dict: {
			"address_string": str (full address for geocoding),
			"components": dict (breakdown of address fields)
		}
	"""
	try:
		# Start with most specific fields
		parts = []

		# ⚠️ Filter out non-address data (like customer IDs that end up in address_line1)
		# If address_line1 looks like a customer ID, skip it
		addr_line1 = (order.address_line1 or "").strip()
		if addr_line1 and not addr_line1.startswith("CUST-") and len(addr_line1) > 5:
			parts.append(addr_line1)

		if order.flat_number and order.flat_number.strip():
			parts.append(f"Flat {order.flat_number}".strip())

		if order.lane_number and order.lane_number.strip():
			parts.append(order.lane_number.strip())

		if order.area and order.area.strip():
			parts.append(order.area.strip())

		if order.address_line2 and order.address_line2.strip():
			parts.append(order.address_line2.strip())

		# Build main address
		main_address = ", ".join(filter(None, parts))

		# Build full address with city, state for accuracy
		full_parts = [main_address] if main_address else []

		if order.city and order.city.strip():
			full_parts.append(order.city.strip())

		if order.state and order.state.strip():
			full_parts.append(order.state.strip())

		if order.pincode and order.pincode.strip():
			full_parts.append(order.pincode.strip())

		full_address = ", ".join(filter(None, full_parts))

		# Return with metadata
		return {
			"address_string": full_address,
			"components": {
				"address_line1": addr_line1,
				"flat_number": order.flat_number or "",
				"lane_number": order.lane_number or "",
				"area": order.area or "",
				"address_line2": order.address_line2 or "",
				"city": order.city or "",
				"state": order.state or "",
				"pincode": order.pincode or ""
			}
		}

	except Exception as e:
		try:
			frappe.log_error(f"Build order address error: {str(e)}", "Order Address Builder")
		except:
			pass  # Silently skip if logging fails

		return {
			"address_string": "",
			"components": {}
		}


def get_order_delivery_coordinates(order_id, order=None):
	"""
	Get delivery address coordinates for order with smart fallback & caching

	Optimization Strategy:
	1. Check if already geocoded (would use cache if added to Order DocType future)
	2. Primary: Build address from Order columns → Geocode → Cache locally
	3. Fallback 1: Try Order.delivered_address_id (Address DocType)
	4. Fallback 2: Try Customer default address
	5. Fail gracefully with error message

	This eliminates redundant geocoding calls for same order.

	Args:
		order_id (str): Order ID
		order (Order doc): Optional - to avoid re-fetching document

	Returns:
		dict: {
			"status": True/False,
			"lat": float or None,
			"lng": float or None,
			"source": str (where coordinates came from),
			"error": str (if status=False)
		}
	"""
	try:
		if not order:
			order = frappe.get_doc("Order", order_id)

		# ===== PRIMARY: Order Columns =====
		address_data = build_order_delivery_address(order)
		address_string = address_data.get("address_string", "")

		if address_string:
			try:
				frappe.logger().info(f"🔍 Geocoding from Order columns: {address_string[:80]}")
			except:
				pass

			geo_result = get_coordinates_from_address(
				address_string,
				city=order.city or "",
				state=order.state or "",
				country="India"
			)

			if geo_result.get("status"):
				try:
					frappe.logger().info(f"✅ Got coordinates from Order fields: lat={geo_result.get('lat')}, lng={geo_result.get('lng')}")
				except:
					pass

				return {
					"status": True,
					"lat": geo_result.get("lat"),
					"lng": geo_result.get("lng"),
					"source": "order_columns"
				}
			else:
				try:
					frappe.logger().warning(f"⚠️ Geocoding from Order columns failed: {geo_result.get('error')}")
				except:
					pass

		# ===== FALLBACK 1: Order.delivered_address_id (Address DocType) =====
		if hasattr(order, 'delivered_address_id') and order.delivered_address_id:
			try:
				addr = frappe.get_doc("Address", order.delivered_address_id)

				# Check if Address already has coordinates
				if addr.latitude and addr.longitude:
					try:
						frappe.logger().info(f"✅ Got coordinates from Address DocType: {order.delivered_address_id}")
					except:
						pass

					return {
						"status": True,
						"lat": float(addr.latitude),
						"lng": float(addr.longitude),
						"source": "address_doctype"
					}

				# Try geocoding Address DocType fields
				address_string = addr.address_line1 or ""
				if address_string:
					try:
						frappe.logger().info(f"🔍 Geocoding from Address DocType: {address_string[:80]}")
					except:
						pass

					geo_result = get_coordinates_from_address(
						address_string,
						city=addr.city or "",
						state=addr.state or ""
					)
					if geo_result.get("status"):
						try:
							frappe.logger().info(f"✅ Got coordinates from Address DocType via geocoding")
						except:
							pass

						return {
							"status": True,
							"lat": geo_result.get("lat"),
							"lng": geo_result.get("lng"),
							"source": "address_doctype_geocoded"
						}
			except Exception as e:
				try:
					frappe.logger().warning(f"Fallback 1 failed (Address DocType): {str(e)}")
				except:
					pass

		# ===== FALLBACK 2: Customer default address =====
		if order.customer:
			try:
				customer = frappe.get_doc("Customer", order.customer)
				if customer.default_address:
					addr = frappe.get_doc("Address", customer.default_address)

					# Check if has coordinates
					if addr.latitude and addr.longitude:
						try:
							frappe.logger().info(f"✅ Got coordinates from Customer default address")
						except:
							pass

						return {
							"status": True,
							"lat": float(addr.latitude),
							"lng": float(addr.longitude),
							"source": "customer_address"
						}
			except Exception as e:
				try:
					frappe.logger().warning(f"Fallback 2 failed (Customer address): {str(e)}")
				except:
					pass

		# All options exhausted
		try:
			frappe.logger().warning(f"❌ Could not determine delivery address coordinates for {order_id}")
		except:
			pass

		return {
			"status": False,
			"error": "Could not determine delivery address coordinates",
			"lat": None,
			"lng": None,
			"source": "none"
		}

	except frappe.DoesNotExistError:
		return {
			"status": False,
			"error": "Order not found",
			"lat": None,
			"lng": None,
			"source": "error"
		}
	except Exception as e:
		try:
			frappe.log_error(f"Get order delivery coordinates error: {str(e)}", "Order Geocoding")
		except:
			pass  # Silently skip if logging fails (e.g., permission denied on demo server)

		return {
			"status": False,
			"error": str(e),
			"lat": None,
			"lng": None,
			"source": "error"
		}


# =====================================================
# 0. WORKFLOW INTEGRATION
# =====================================================

def handle_workflow_action(doc, action, from_state, to_state):
    """
    Hook called by Frappe when workflow action is executed.
    This intercepts the "Alert to Rider" action and handles it.

    Flow: Workflow → this function → Show popup via JS
    """
    # Post-delivery states must never be persisted to the Order.
    # Frappe saves the new state before this hook fires, so we revert it here.
    _POST_DELIVERY = {"Return to Store", "Awaiting New Order", "Arrived at store"}
    if to_state in _POST_DELIVERY:
        try:
            frappe.db.set_value(
                "Order", doc.name, "workflow_state", from_state,
                update_modified=False
            )
            frappe.db.commit()
            try:
                frappe.logger().info(
                    f"[handle_workflow_action] Reverted Order {doc.name} "
                    f"from post-delivery state '{to_state}' back to '{from_state}'"
                )
            except Exception:
                pass
        except Exception as _e:
            frappe.log_error(message=str(_e), title="Revert Post-Delivery State Error")
        return

    if action == "Alert to Rider":
        try:
            frappe.logger().info(f"🚀 Workflow action intercepted: {action} for Order {doc.name}")
        except:
            pass
        # Note: The actual popup is shown in JS via before_workflow_action hook
        # This function just logs/validates
        return True


# =====================================================
# 1. ADMIN APIs - Alert to Rider
# =====================================================

@frappe.whitelist()
def alert_to_rider(order_id=None, rider_selection_type="all", rider_id=None):
    """
    Alert riders for order assignment after "Order In Process"

    Accepts calls from:
    - Desk UI (with frappe session)
    - Mobile app (with Authorization token)

    Args:
        order_id: Order to assign
        rider_selection_type: "all", "by_name", "by_id"
        rider_id: Specific rider ID (if not "all")

    Returns:
        {
            "status": bool or "success"/"error",
            "message": str,
            "data": { "order_id", "riders_alerted", "riders_list" } or error details
        }
    """
    try:

        if not order_id:
            return {
                "status": False,
                "message": "order_id is required",
                "exc": "MISSING_ORDER_ID",
                "data": None
            }

        # ✅ Only validate token for MOBILE calls (Authorization header)
        # Desk calls (session-based) skip token validation
        is_mobile_call = False
        try:
            if frappe.request and frappe.request.headers and frappe.request.headers.get('Authorization'):
                is_mobile_call = True
                # Mobile call - validate token
                check_header = validate_request()
                if check_header['status'] != True:
                    return api_response(
                        check_header['status'],
                        check_header['message'],
                        [],
                        check_header["error_type"],
                        status_code=check_header['status_code']
                    )
        except:
            is_mobile_call = False
            # Desk call - session auth already verified by @frappe.whitelist()

        # ✅ Validate order exists and status is "Order In Process"
        try:
            order = frappe.get_doc("Order", order_id)
        except frappe.DoesNotExistError:
            error_msg = f"Order {order_id} not found"
            if is_mobile_call:
                return api_response(False, error_msg, [], "ORDER_NOT_FOUND", 404)
            else:
                return {"status": False, "message": error_msg, "exc": error_msg}

        # ✅ Check workflow state
        if order.workflow_state != "Rider Alert Sent":
            error_msg = f"Order must be in 'Order In Process' state. Current state: {order.workflow_state}"
            if is_mobile_call:
                return api_response(False, error_msg, [], "INVALID_ORDER_STATE", 400)
            else:
                return {"status": False, "message": error_msg, "exc": error_msg}

        # ✅ Check if already assigned
        if order.assigned_rider:
            error_msg = f"Order already assigned to rider: {order.assigned_rider}"
            if is_mobile_call:
                return api_response(False, error_msg, [], "ORDER_ALREADY_ASSIGNED", 400)
            else:
                return {"status": False, "message": error_msg, "exc": error_msg}

        # ✅ Get riders to alert based on selection type
        riders_to_alert = []

        if rider_selection_type == "all":
            # Alert EVERY eligible rider at the same moment (first accept wins).
            # Eligible = toggle ON, account OK, FCM token, at store, below the order
            # cap and the cash cap (see multi_order.check_rider_eligibility).
            riders_to_alert = _mo.get_eligible_riders(order)

        elif rider_selection_type == "by_id":
            # Alert specific rider by ID
            if not rider_id:
                error_msg = "Rider ID required"
                if is_mobile_call:
                    return api_response(False, error_msg, [], "MISSING_RIDER_ID", 400)
                else:
                    return {"status": False, "message": error_msg, "exc": error_msg}

            _riders = _mo.get_eligible_riders(order, rider_id=rider_id)
            if _riders:
                riders_to_alert = [_riders[0]]
            else:
                error_msg = "Rider not found, toggle is off, has no FCM token, is not at the store, or has reached the order/cash limit"
                if is_mobile_call:
                    return api_response(False, error_msg, [], "RIDER_NOT_FOUND", 404)
                else:
                    return {"status": False, "message": error_msg, "exc": error_msg}

        elif rider_selection_type == "by_name":
            # Alert specific rider by name (search in first_name or last_name)
            if not rider_id:
                error_msg = "Rider name required"
                if is_mobile_call:
                    return api_response(False, error_msg, [], "MISSING_RIDER_NAME", 400)
                else:
                    return {"status": False, "message": error_msg, "exc": error_msg}

            # Search by first_name or last_name
            _riders = _mo.get_eligible_riders(order, name_like=rider_id)
            if _riders:
                riders_to_alert = [_riders[0]]
            else:
                error_msg = f"Rider '{rider_id}' not found, toggle is off, has no FCM token, is not at the store, or has reached the order/cash limit"
                if is_mobile_call:
                    return api_response(False, error_msg, [], "RIDER_NOT_FOUND", 404)
                else:
                    return {"status": False, "message": error_msg, "exc": error_msg}

        if len(riders_to_alert) == 0:
            error_msg = "No eligible riders available (toggle on, at store, below order and cash limit)"
            if is_mobile_call:
                return api_response(False, error_msg, [], "NO_RIDERS_AVAILABLE", 404)
            else:
                return {"status": False, "message": error_msg, "exc": error_msg}

        # ✅ Prepare notification payload
        order_items = frappe.db.get_list(
            "Order Item",
            filters={"parent": order_id},
            fields=["product_id", "product_quantity", "product_name"],
            ignore_permissions=True
        )

        item_list = [
            {
                "product_id": item.get("product_id"),
                "product_name": item.get("product_name"),
                "quantity": item.get("product_quantity")
            }
            for item in order_items
        ]

        # Fetch store address (pickup) — match by order pincode, fallback to first enabled store
        pickup_address = ""
        try:
            store_loc = None
            if order.pincode:
                store_loc = frappe.db.get_value(
                    "Store Location",
                    {"pincode": order.pincode, "enable": 1},
                    "store_address"
                )
            if not store_loc:
                # fallback: first enabled store
                store_loc = frappe.db.get_value(
                    "Store Location",
                    {"enable": 1},
                    "store_address"
                )
            pickup_address = store_loc or ""
        except Exception:
            pass

        # Build readable drop address from Address doctype (order.address is the Address doc name)
        drop_address = ""
        try:
            if order.address:
                addr = frappe.get_doc("Address", order.address)
                parts = []
                if addr.address_line1:
                    parts.append(addr.address_line1)
                if getattr(addr, "flat_number", None):
                    parts.append(addr.flat_number)
                if getattr(addr, "lane_number", None):
                    parts.append(addr.lane_number)
                if addr.city:
                    parts.append(addr.city)
                if addr.state:
                    parts.append(addr.state)
                if addr.pincode:
                    parts.append(addr.pincode)
                drop_address = ", ".join(filter(None, parts))
        except Exception:
            pass

        # total_amount_payable is already NET of any wallet deduction
        # (see wallet_referral_events.handle_order_wallet_referral). Do NOT
        # subtract the wallet again — that double-counts it and shows the
        # rider a wrongly-reduced amount.
        _amount_due = max(0.0, float(order.total_amount_payable or 0))
        notification_payload = {
            "order_id": order_id,
            "pickup_address": pickup_address,
            "drop_address": drop_address,
            "drop_lat": "",
            "drop_lng": "",
            "amount": str(_amount_due),
            "items": item_list
        }

        # ✅ Get delivery address coordinates (with smart fallback)
        distance_data = None
        coord_result = get_order_delivery_coordinates(order_id, order)

        if coord_result.get("status"):
            distance_data = {
                "status": True,
                "order_lat": coord_result.get("lat"),
                "order_lng": coord_result.get("lng"),
                "source": coord_result.get("source")
            }
            notification_payload["drop_lat"] = str(coord_result.get("lat") or "")
            notification_payload["drop_lng"] = str(coord_result.get("lng") or "")
            try:
                frappe.logger().info(f"📍 [ALERT] Coordinates for {order_id}: lat={distance_data['order_lat']}, lng={distance_data['order_lng']} (from {distance_data['source']})")
            except:
                pass
        else:
            # ⚠️ CRITICAL: No coordinates found - THIS IS FAILURE POINT 1
            try:
                frappe.logger().warning(f"❌ [ALERT] FAILURE POINT 1: Could not get coordinates for {order_id}: {coord_result.get('error')}")
            except:
                pass

        # ✅ Send FCM notifications
        rider_ids_alerted = []
        for rider in riders_to_alert:
            # ✅ Calculate distance and time for this rider (DYNAMIC)
            rider_notification_payload = notification_payload.copy()

            # Set default fallback values
            rider_notification_payload["distance"] = "TBD"
            rider_notification_payload["estimated_time"] = "TBD"

            if distance_data and distance_data.get("status"):
                # Try to get rider's live location (with fallback strategy)
                rider_location = get_rider_live_or_cached_location(rider.get("name"))

                if rider_location:
                    try:
                        frappe.logger().info(f"✅ [ALERT] Rider {rider.get('name')} location found: lat={rider_location.get('lat')}, lng={rider_location.get('lng')}")
                    except:
                        pass

                    try:
                        distance_result = get_distance_and_time(
                            rider_location.get("lat"),
                            rider_location.get("lng"),
                            distance_data.get("order_lat"),
                            distance_data.get("order_lng"),
                            mode="driving"  # Use driving mode (works for all distances)
                        )
                        if distance_result.get("status"):
                            rider_notification_payload["distance"] = distance_result.get("distance")
                            rider_notification_payload["estimated_time"] = distance_result.get("estimated_time")
                            try:
                                frappe.logger().info(f"✅ [ALERT] SUCCESS: Distance={distance_result.get('distance')}, Time={distance_result.get('estimated_time')} for {rider.get('name')}")
                            except:
                                pass
                        else:
                            try:
                                frappe.logger().warning(f"❌ [ALERT] FAILURE POINT 3: Distance API failed for {rider.get('name')}: {distance_result.get('error')}")
                            except:
                                pass
                    except Exception as e:
                        try:
                            frappe.logger().warning(f"❌ [ALERT] FAILURE POINT 3 (Exception): Distance calc error for rider {rider.get('name')}: {str(e)}")
                        except:
                            pass
                else:
                    try:
                        frappe.logger().warning(f"❌ [ALERT] FAILURE POINT 2: Rider {rider.get('name')} has NO location found in any tier (Redis/DB/Stored)")
                    except:
                        pass
            else:
                try:
                    frappe.logger().warning(f"❌ [ALERT] FAILURE POINT 1: Order {order_id} coordinates not available - distance_data status False or None")
                except:
                    pass

            # Log the alert action
            frappe.get_doc({
                "doctype": "Order Rider Logs",
                "order_id": order_id,
                "rider_id": rider.get("name"),
                "action": "alerted",
                "timestamp": now_datetime(),
                "notes": f"Alerted via FCM - Distance: {rider_notification_payload.get('distance')}"
            }).insert(ignore_permissions=True)

            rider_ids_alerted.append(rider.get("name"))

            # ✅ Send FCM notification
            if rider.get("fcm_token"):
                enqueue(
                    method="sindhiapp.rider.rider_order_assignment.send_fcm_notification",
                    queue="default",
                    timeout=300,
                    **{
                        "rider_id": rider.get("name"),
                        "fcm_token": rider.get("fcm_token"),
                        "title": "New Order Assignment",
                        "message": f"New order {order_id} available - {rider_notification_payload.get('distance')} away",
                        "order_payload": json.dumps(rider_notification_payload)
                    }
                )
            else:
                try:
                    frappe.logger().warning(f"Rider {rider.get('name')} has no FCM token. Notification not sent.")
                except:
                    pass

        # ✅ Log alert in order
        order.order_alert_sent_at = now_datetime()
        order.order_alert_sent_to_riders = ",".join(rider_ids_alerted)
        order.save(ignore_permissions=True)

        frappe.db.commit()

        # ✅ Return response based on call type
        if is_mobile_call:
            return api_response(
                True,
                f"Alert sent to {len(rider_ids_alerted)} rider(s)",
                {
                    "order_id": order_id,
                    "riders_alerted": len(rider_ids_alerted),
                    "riders_list": rider_ids_alerted
                }
            )
        else:
            # Desk call - return simple dict
            return {
                "status": True,
                "message": f"Alert sent to {len(rider_ids_alerted)} rider(s)",
                "exc": None,
                "data": {
                    "order_id": order_id,
                    "riders_alerted": len(rider_ids_alerted),
                    "riders_list": rider_ids_alerted
                }
            }

    except Exception as e:
        try:
            frappe.log_error(message=str(e), title="Alert to Rider Error")
        except:
            pass  # Silently skip if logging fails

        error_str = str(e)
        return {
            "status": False,
            "message": error_str,
            "exc": error_str,
            "data": None
        }


# =====================================================
# 2. RIDER APIs - Accept / Reject Order
# =====================================================

def _pickup_order(order_id, rider_id):
	"""
	Core pickup logic shared by respond_to_order (single) and pickup_orders (bulk).

	Generates the 4-digit OTP, moves the order to "Out For Delivery", SMSes the OTP to
	the customer and logs it. Returns a plain dict (never an HTTP response):
		{"ok": bool, "code": str, "message": str, "http": int, "data": dict|None}
	"""
	def _fail(code, message, http=400):
		return {"ok": False, "code": code, "message": message, "http": http, "data": None}

	try:
		order = frappe.get_doc("Order", order_id)
	except frappe.DoesNotExistError:
		return _fail("ORDER_NOT_FOUND", "Order not found", 404)

	if not order.assigned_rider:
		return _fail("ORDER_NOT_ASSIGNED", "Order is not assigned to any rider yet. Use accept_reject_order first.")

	if order.workflow_state != "Rider Assigned":
		return _fail("INVALID_ORDER_STATE", f"Order cannot be picked up. Current status: {order.workflow_state}")

	if order.assigned_rider != rider_id:
		return _fail("UNAUTHORIZED_RIDER", f"Order is assigned to {order.assigned_rider}, not you", 403)

	# If OTP already exists, just return it (don't regenerate)
	if order.delivery_otp:
		return {
			"ok": True, "code": None, "message": "OTP already generated", "http": 200,
			"data": {"order_id": order_id, "delivery_otp": order.delivery_otp, "assigned_rider": rider_id}
		}

	otp = ''.join(random.choices(string.digits, k=4))

	order.delivery_otp = otp
	order.workflow_state = "Out For Delivery"
	order.save(ignore_permissions=True)
	_mo.sync_rider_workflow(rider_id, "Out For Delivery")

	try:
		send_delivery_otp_notification(order_id, otp)
	except Exception as e:
		frappe.log_error(message=str(e), title="OTP Notification Error")

	# Log OTP generation (use "accepted" since this confirms pickup)
	frappe.get_doc({
		"doctype": "Order Rider Logs",
		"order_id": order_id,
		"rider_id": rider_id,
		"action": "accepted",
		"timestamp": now_datetime(),
		"notes": f"Order picked up - OTP generated: {otp}"
	}).insert(ignore_permissions=True)

	frappe.db.commit()

	return {
		"ok": True, "code": None, "message": "OTP generated and sent to customer", "http": 200,
		"data": {"order_id": order_id, "delivery_otp": otp, "assigned_rider": rider_id}
	}


@frappe.whitelist(allow_guest=False)
def respond_to_order(order_id, rider_id):
	"""
	Generate OTP for an already-locked order (called from Order Details screen)

	Use Case: After rider accepts order from notification, they see Order Details
	         and click "Mark as Picked Up" button → this API generates and sends OTP

	Args:
		order_id: Order to generate OTP for
		rider_id: Rider ID (verification only)

	Returns:
		{
			"status": bool,
			"message": str,
			"data": {
				"order_id": str,
				"delivery_otp": str,
				"assigned_rider": str
			}
		}
	"""
	try:
		res = _pickup_order(order_id, rider_id)
		if not res["ok"]:
			return api_response(False, res["message"], [], res["code"], res["http"])
		return api_response(True, res["message"], res["data"])

	except Exception as e:
		try:
			frappe.log_error(message=str(e), title="Respond to Order Error")
		except:
			pass
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


@frappe.whitelist(allow_guest=False)
def pickup_orders(rider_id, order_ids=None):
	"""
	Pick up several accepted orders from the store in one call.

	Args:
		rider_id:  Rider ID
		order_ids: list / JSON list / comma separated string of order ids.
		           Omit to pick up every order currently in "Rider Assigned" for this rider.

	Returns data:
		{
			"picked_up": [{order_id, delivery_otp}],
			"failed":    [{order_id, code, message}],
			"route":     [ordered stops, same shape as get_rider_active_orders.orders]
		}
	Status is true when at least one order was picked up.
	"""
	try:
		if not rider_id or not frappe.db.exists("Rider", rider_id):
			return api_response(False, "Rider not found", [], "RIDER_NOT_FOUND", 404)

		ids = order_ids
		if isinstance(ids, str):
			try:
				ids = json.loads(ids)
			except Exception:
				ids = [x.strip() for x in ids.split(",") if x.strip()]
		if not ids:
			ids = frappe.get_all(
				"Order",
				filters={"assigned_rider": rider_id, "workflow_state": "Rider Assigned"},
				pluck="name",
				order_by="rider_accepted_at asc"
			)
		if not ids:
			return api_response(False, "No orders to pick up", [], "NO_ORDERS", 400)

		picked, failed = [], []
		for oid in ids:
			try:
				res = _pickup_order(oid, rider_id)
			except Exception as _e:
				frappe.db.rollback()
				failed.append({"order_id": oid, "code": "SERVER_ERROR", "message": str(_e)})
				continue
			if res["ok"]:
				picked.append({"order_id": oid, "delivery_otp": res["data"]["delivery_otp"]})
			else:
				failed.append({"order_id": oid, "code": res["code"], "message": res["message"]})

		try:
			route = _mo.build_route(rider_id)
		except Exception as _re:
			route = []
			frappe.log_error(message=str(_re), title="Pickup Orders Route Error")

		data = {"picked_up": picked, "failed": failed, "route": route}
		if not picked:
			return api_response(False, "No orders were picked up", data, "PICKUP_FAILED", 400)
		return api_response(
			True,
			f"{len(picked)} order(s) picked up" + (f", {len(failed)} failed" if failed else ""),
			data
		)

	except Exception as e:
		try:
			frappe.log_error(message=str(e), title="Pickup Orders Error")
		except Exception:
			pass
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


# =====================================================
# 2B. RIDER APIs - Accept/Reject from Notification (NEW)
# =====================================================

@frappe.whitelist(allow_guest=False)
def accept_reject_order(order_id, rider_id, action):
	"""
	Rider accepts or rejects order from notification popup.
	Locks order to rider and returns order details for next page.

	Use Case: Notification with Accept/Reject buttons

	Args:
		order_id: Order to respond to
		rider_id: Rider ID
		action: "accept" or "reject"

	Returns:
		{
			"status": bool,
			"message": str,
			"data": {
				"order_id": str,
				"action": str,
				"order_details": { ... } (if accept),
				"locked_to_rider": str (if accept)
			}
		}
	"""
	_locks = None
	try:
		# ✅ Validate action
		if action not in ["accept", "reject"]:
			return api_response(False, "Action must be 'accept' or 'reject'", [], "INVALID_ACTION", 400)

		# ✅ Fetch order
		try:
			order = frappe.get_doc("Order", order_id)
		except frappe.DoesNotExistError:
			return api_response(False, "Order not found", [], "ORDER_NOT_FOUND", 404)

		# ✅ Check order status
		if order.workflow_state != "Rider Alert Sent":
			return api_response(
				False,
				f"Order not available. Status: {order.workflow_state}",
				[],
				"INVALID_ORDER_STATE",
				400
			)

		# ✅ Check if already locked
		if order.assigned_rider:
			return api_response(
				False,
				f"Order already assigned to {order.assigned_rider}",
				[],
				"ORDER_ALREADY_ASSIGNED",
				400
			)

		if action == "reject":
			# ✅ Just log rejection, don't lock
			frappe.get_doc({
				"doctype": "Order Rider Logs",
				"order_id": order_id,
				"rider_id": rider_id,
				"action": "rejected",
				"timestamp": now_datetime(),
				"notes": "Rejected from notification"
			}).insert(ignore_permissions=True)
			frappe.db.commit()

			# ✅ Check if ALL alerted riders have now rejected → set Rider Not Assigned
			try:
				alerted_riders_str = order.order_alert_sent_to_riders or ""
				alerted_riders = [r.strip() for r in alerted_riders_str.split(",") if r.strip()]
				if alerted_riders:
					# Only count rejections from the latest alert round (orders can be re-alerted)
					_rej_filters = {"order_id": order_id, "action": "rejected"}
					if order.order_alert_sent_at:
						_rej_filters["timestamp"] = [">=", order.order_alert_sent_at]
					rejection_count = frappe.db.count("Order Rider Logs", _rej_filters)
					if rejection_count >= len(alerted_riders):
						frappe.db.set_value("Order", order_id, "workflow_state", "Rider Not Assigned", update_modified=True)
						frappe.db.commit()
			except Exception as _rej_err:
				try:
					frappe.log_error(message=str(_rej_err), title="Rider Not Assigned State Error")
				except Exception:
					pass

			return api_response(
				True,
				"Order rejected",
				{"order_id": order_id, "action": "reject"}
			)

		elif action == "accept":
			# ✅ Serialise concurrent accepts (same order / same rider)
			_locks = _mo.acquire_accept_locks(order_id, rider_id)
			if _locks is None:
				return api_response(False, "Server is busy, please try again", [], "BUSY", 409)

			# ✅ Re-read after taking the locks, then double-check race condition
			order.reload()
			if order.assigned_rider or order.workflow_state != "Rider Alert Sent":
				return api_response(
					False,
					"Order was just assigned to another rider",
					[],
					"ORDER_LOCKED",
					409
				)

			# ✅ Rider must have toggle ON, be at the store, and be under the order/cash cap
			_ok, _code, _msg = _mo.check_rider_eligibility(rider_id, order)
			if not _ok:
				return api_response(False, _msg, [], _code, 400)

			# ✅ LOCK ORDER NOW
			order.assigned_rider = rider_id
			# Sync rider_name onto the Order (rider_name column) when the rider accepts.
			try:
				_rf = frappe.db.get_value(
					"Rider", rider_id, ["full_name", "first_name", "last_name"], as_dict=True
				) or {}
				_rname = (_rf.get("full_name") or "").strip()
				if not _rname:
					_rname = " ".join(
						p for p in [(_rf.get("first_name") or "").strip(),
									(_rf.get("last_name") or "").strip()] if p
					)
				if _rname:
					order.rider_name = _rname
			except Exception:
				frappe.log_error(message=f"Could not sync rider_name for {rider_id} on {order_id}",
								 title="Rider Name Sync Failed")
			order.order_locked_at = now_datetime()
			order.rider_accepted_at = now_datetime()
			order.workflow_state = "Rider Assigned"
			order.save(ignore_permissions=True)
			_mo.sync_rider_workflow(rider_id, "Rider Assigned")

			# ✅ Log accept action
			frappe.get_doc({
				"doctype": "Order Rider Logs",
				"order_id": order_id,
				"rider_id": rider_id,
				"action": "accepted",
				"timestamp": now_datetime(),
				"notes": "Accepted from notification popup"
			}).insert(ignore_permissions=True)

			# ✅ CREATE DELIVERY RECORD (when rider accepts order)
			delivery_result = create_delivery_record(order_id, rider_id)
			delivery_code = delivery_result.get("delivery_code") if delivery_result.get("status") else None

			frappe.db.commit()

			# ✅ Fetch order details for next screen
			order_items = frappe.db.get_list(
				"Order Item",
				filters={"parent": order_id},
				fields=["product_id", "product_name", "product_quantity", "product_sale_price"],
				ignore_permissions=True
			)

			items = [
				{
					"product_id": item.get("product_id"),
					"product_name": item.get("product_name"),
					"quantity": int(item.get("product_quantity") or 0),
					"price": float(item.get("product_sale_price") or 0)
				}
				for item in order_items
			]

			_drop_addr = ""
			try:
				if order.address:
					_addr = frappe.get_doc("Address", order.address)
					_parts = []
					if _addr.address_line1: _parts.append(_addr.address_line1)
					if getattr(_addr, "flat_number", None): _parts.append(_addr.flat_number)
					if getattr(_addr, "lane_number", None): _parts.append(_addr.lane_number)
					if _addr.city: _parts.append(_addr.city)
					if _addr.state: _parts.append(_addr.state)
					if _addr.pincode: _parts.append(_addr.pincode)
					_drop_addr = ", ".join(filter(None, _parts))
			except Exception:
				pass

			_pickup_addr = ""
			try:
				_store = None
				if order.pincode:
					_store = frappe.db.get_value("Store Location", {"pincode": order.pincode, "enable": 1}, "store_address")
				if not _store:
					_store = frappe.db.get_value("Store Location", {"enable": 1}, "store_address")
				_pickup_addr = _store or ""
			except Exception:
				pass

			# total_amount_payable is already NET of any wallet deduction — do
			# NOT subtract the wallet again (that double-counts it).
			_amount_due = max(0.0, float(order.total_amount_payable or 0))
			order_details = {
				"order_id": order_id,
				"customer_name": order.customer_name or "",
				"customer_mobile": order.customer_mob_no or "",
				"pickup_address": _pickup_addr,
				"delivery_address": _drop_addr,
				"items": items,
				"total_amount": _amount_due
			}

			# ✅ Set default fallback values
			order_details["distance"] = "TBD"
			order_details["estimated_time"] = "TBD"
			order_details["drop_lat"] = ""
			order_details["drop_lng"] = ""
			order_details["store_lat"] = ""
			order_details["store_lng"] = ""

			# ✅ Geocode store address → store_lat, store_lng
			try:
				if _pickup_addr:
					api_key = get_google_maps_api_key()
					geo_url = "https://maps.googleapis.com/maps/api/geocode/json"
					geo_resp = requests.get(geo_url, params={"address": _pickup_addr, "key": api_key}, timeout=10)
					geo_data = geo_resp.json()
					if geo_data.get("status") == "OK" and geo_data.get("results"):
						loc = geo_data["results"][0]["geometry"]["location"]
						order_details["store_lat"] = str(loc.get("lat", ""))
						order_details["store_lng"] = str(loc.get("lng", ""))
			except Exception:
				pass

			# ✅ Calculate dynamic distance and time for rider
			try:
				coord_result = get_order_delivery_coordinates(order_id, order)
				if coord_result.get("status"):
					order_details["drop_lat"] = str(coord_result.get("lat") or "")
					order_details["drop_lng"] = str(coord_result.get("lng") or "")
					# Get rider's live or cached location for distance calculation only
					rider_location = get_rider_live_or_cached_location(rider_id)
					if rider_location:
						dist_result = get_distance_and_time(
							rider_location.get("lat"),
							rider_location.get("lng"),
							coord_result.get("lat"),
							coord_result.get("lng"),
							mode="driving"
						)
						if dist_result.get("status"):
							order_details["distance"] = dist_result.get("distance")
							order_details["estimated_time"] = dist_result.get("estimated_time")
					else:
						try:
							frappe.logger().warning(f"Rider {rider_id} has no cached location")
						except:
							pass
				else:
					try:
						frappe.logger().warning(f"Could not get coordinates for {order_id}: {coord_result.get('error')}")
					except:
						pass
			except Exception as e:
				try:
					frappe.logger().warning(f"Distance calculation failed: {str(e)}")
				except:
					pass

			# ✅ Cache store+drop coords for route map generation at arrived_at_store.
			# Geocoding is already done above — persist the result so
			# _generate_and_save_route_map can use it without re-geocoding.
			try:
				_s_lat = order_details.get("store_lat")
				_s_lng = order_details.get("store_lng")
				_d_lat = order_details.get("drop_lat")
				_d_lng = order_details.get("drop_lng")
				if _s_lat and _s_lng and _d_lat and _d_lng:
					import redis as _rcache, json as _jcache
					_rc = _rcache.Redis.from_url(frappe.conf.get("redis_cache") or "redis://localhost:6379")
					_rc.setex(
						f"rider_route_coords:{rider_id}:{order_id}",
						43200,
						_jcache.dumps({
							"store_lat": float(_s_lat),
							"store_lng": float(_s_lng),
							"drop_lat":  float(_d_lat),
							"drop_lng":  float(_d_lng),
						})
					)
			except Exception:
				pass

			return api_response(
				True,
				"Order locked to you successfully",
				{
					"order_id": order_id,
					"action": "accept",
					"locked_to_rider": rider_id,
					"delivery_code": delivery_code,
					"delivery_created": delivery_result.get("status"),
					"order_details": order_details
				}
			)

	except Exception as e:
		try:
			frappe.log_error(message=str(e), title="Accept/Reject Order Error")
		except:
			pass
		return api_response(False, str(e), [], "SERVER_ERROR", 500)
	finally:
		_mo.release_accept_locks(_locks)


# =====================================================
# 3. RIDER APIs - Get Order Details
# =====================================================

@frappe.whitelist(allow_guest=False)
def get_order_details(order_id):
    """
    Get full order details for rider after accepting

    Args:
        order_id: Order to fetch

    Returns:
        {
            "status": bool,
            "message": str,
            "data": {
                "order_id": str,
                "customer_name": str,
                "customer_mobile": str,
                "delivery_address": str,
                "items": [],
                "total_amount": float,
                "delivery_otp": str,
                "estimated_delivery": str
            }
        }
    """
    try:
        order = frappe.get_doc("Order", order_id)

        order_items = frappe.db.get_list(
            "Order Item",
            filters={"parent": order_id},
            fields=["product_id", "product_name", "product_quantity", "product_sale_price"],
            ignore_permissions=True
        )

        items_list = [
            {
                "product_id": item.get("product_id"),
                "product_name": item.get("product_name"),
                "quantity": item.get("product_quantity"),
                "price": item.get("product_sale_price")
            }
            for item in order_items
        ]

        _drop_addr2 = ""
        try:
            if order.address:
                _addr2 = frappe.get_doc("Address", order.address)
                _parts2 = []
                if _addr2.address_line1: _parts2.append(_addr2.address_line1)
                if getattr(_addr2, "flat_number", None): _parts2.append(_addr2.flat_number)
                if getattr(_addr2, "lane_number", None): _parts2.append(_addr2.lane_number)
                if _addr2.city: _parts2.append(_addr2.city)
                if _addr2.state: _parts2.append(_addr2.state)
                if _addr2.pincode: _parts2.append(_addr2.pincode)
                _drop_addr2 = ", ".join(filter(None, _parts2))
        except Exception:
            pass

        # total_amount_payable is already NET of any wallet deduction — do NOT
        # subtract the wallet again (that double-counts it).
        _amount_due2 = max(0.0, float(order.total_amount_payable or 0))
        return api_response(
            True,
            "Order details fetched",
            {
                "order_id": order_id,
                "customer_name": order.customer_name or "N/A",
                "customer_mobile": order.customer_mob_no or "N/A",
                "delivery_address": _drop_addr2,
                "items": items_list,
                "total_amount": _amount_due2,
                "delivery_otp": order.delivery_otp or "",
                "estimated_delivery": order.delivery_date or "TBD"
            }
        )

    except frappe.DoesNotExistError:
        return api_response(False, "Order not found", [], "ORDER_NOT_FOUND", 404)
    except Exception as e:
        try:
            frappe.log_error(message=str(e), title="Get Order Details Error")
        except:
            pass
        return api_response(False, str(e), [], "SERVER_ERROR", 500)


# =====================================================
# 4. RIDER APIs - Mark Order Completed (with OTP verification)
# =====================================================

@frappe.whitelist(allow_guest=False)
def complete_order(order_id, rider_id, otp):
    """
    Rider verifies OTP and marks order as delivered

    Args:
        order_id: Order being completed
        rider_id: Rider completing order
        otp: 4-digit delivery OTP

    Returns:
        {
            "status": bool,
            "message": str,
            "data": {
                "order_id": str,
                "status": "Delivered",
                "completed_at": str
            }
        }
    """
    try:
        # ✅ Fetch order
        order = frappe.get_doc("Order", order_id)

        # ✅ Verify order is awaiting customer (rider has arrived)
        if order.workflow_state != "Awaiting customer":
            return api_response(
                False,
                f"Order cannot be completed yet. Current status: {order.workflow_state}",
                [],
                "INVALID_ORDER_STATE",
                400
            )

        # ✅ Verify rider is assigned
        if order.assigned_rider != rider_id:
            return api_response(
                False,
                "This order is not assigned to you",
                [],
                "UNAUTHORIZED_RIDER",
                403
            )

        # ✅ Verify OTP
        if order.delivery_otp != str(otp):
            return api_response(
                False,
                "Incorrect OTP",
                [],
                "INVALID_OTP",
                400
            )

        # ✅ Update order status to Delivered
        order.workflow_state = "Delivered"
        order.delivery_completed_at = now_datetime()
        order.save(ignore_permissions=True)
        # Multi-order: stays on the next open order's state until the last one is delivered
        _mo.sync_rider_workflow(rider_id, "Delivered")

        # ✅ Log completion (use "accepted" since it's part of acceptance workflow)
        frappe.get_doc({
            "doctype": "Order Rider Logs",
            "order_id": order_id,
            "rider_id": rider_id,
            "action": "accepted",
            "timestamp": now_datetime(),
            "notes": "Order delivered successfully with OTP verification"
        }).insert(ignore_permissions=True)

        frappe.db.commit()

        # ✅ Update Delivery History status to Delivered and set week_no
        try:
            # --- Resolve week_no using custom payout week calculator ---
            _week_no = None
            try:
                from sindhiapp.sindhiapp.utils.payout_week_calculator import (
                    get_payout_week_for_datetime as _gpwd,
                )
                _week_no = _gpwd(order.delivery_completed_at)['week_number']
            except Exception as _we:
                try:
                    frappe.log_error(message=str(_we), title="Delivery History week_no Calculation Error")
                except:
                    pass
            # --- End week_no resolution ---

            frappe.db.sql("""
                UPDATE `tabDelivery_History`
                SET status = 'Delivered',
                    completed_at = %s,
                    date_time_delivery = %s,
                    modified = %s,
                    week_no = %s
                WHERE order_id = %s AND rider_id = %s
            """, (order.delivery_completed_at, order.delivery_completed_at, now_datetime(), _week_no, order_id, rider_id))
            frappe.db.commit()
        except Exception as _dh_err:
            try:
                frappe.log_error(message=str(_dh_err), title="Delivery History Status Update Error")
            except:
                pass

        # ✅ Auto-create or refresh Rider Earnings record for this rider
        # The Rider Earnings DocType has autoname RDR-{rider_id}-{YYYY}-{MM}-W{week_no}.
        # One record per rider per week. before_save filters all queries by week_no.
        try:
            _rider_full_name = frappe.db.get_value("Rider", rider_id, "full_name") or ""

            # Use _week_no already computed above (payout week number from delivery time)
            # Do NOT re-fetch via frappe.db.get_value — wrong doctype name and redundant
            _delivery_week_no = _week_no or 0

            if not _delivery_week_no:
                # Cannot create week-wise record without a valid week_no — skip
                frappe.log_error(
                    f"Skipping Rider Earnings creation: week_no could not be determined for rider {rider_id}, order {order_id}",
                    "Rider Earnings Auto-Update"
                )
            else:
                _existing_re = frappe.db.get_value(
                    "Rider Earnings",
                    {"rider_id": rider_id, "week_no": _delivery_week_no},
                    "name"
                )

                if _existing_re:
                    # Record already exists — re-save to trigger before_save recalculation
                    _re_doc = frappe.get_doc("Rider Earnings", _existing_re)
                    _re_doc.save(ignore_permissions=True)
                else:
                    # Create fresh record — before_save will populate all fields
                    _re_doc = frappe.get_doc({
                        "doctype": "Rider Earnings",
                        "rider_id": rider_id,
                        "name_field": _rider_full_name,
                        "week_no": _delivery_week_no,
                    })
                    _re_doc.insert(ignore_permissions=True)

                frappe.db.commit()
        except Exception as _re_err:
            try:
                frappe.log_error(message=str(_re_err), title="Rider Earnings Auto-Update Error")
            except:
                pass

        # ✅ Notify customer
        try:
            send_delivery_completion_notification(order_id)
        except Exception as e:
            try:
                frappe.log_error(message=str(e), title="Delivery Notification Error")
            except:
                pass

        # ✅ Notify rider - order delivered successfully
        try:
            rider_fcm = frappe.db.get_value("Rider", rider_id, "fcm_token")
            if rider_fcm:
                enqueue(
                    method="sindhiapp.rider.rider_order_assignment.send_fcm_notification",
                    queue="default",
                    timeout=300,
                    rider_id=rider_id,
                    fcm_token=rider_fcm,
                    title="Order Delivered",
                    message="Order has been delivered successfully.",
                    order_payload=json.dumps({"type": "order_delivered", "order_id": order_id, "sent_at": str(now_datetime())})
                )
        except Exception as _e:
            try:
                frappe.log_error(message=str(_e), title="Rider Delivery Notification Error")
            except:
                pass

        return api_response(
            True,
            "Order delivered successfully",
            {
                "order_id": order_id,
                "status": "Delivered",
                "completed_at": str(order.delivery_completed_at)
            }
        )

    except frappe.DoesNotExistError:
        return api_response(False, "Order not found", [], "ORDER_NOT_FOUND", 404)
    except Exception as e:
        try:
            frappe.log_error(message=str(e), title="Complete Order Error")
        except:
            pass
        return api_response(False, str(e), [], "SERVER_ERROR", 500)


# =====================================================
# 4B. RIDER APIs - Back to Store (start backward ride)
# =====================================================

@frappe.whitelist(allow_guest=False)
def back_to_store(order_id, rider_id, lat=None, lng=None,
		store_lat=None, store_lng=None, pickup_address=None):
	"""
	Called by rider immediately after completing (delivering) an order.
	Signals the start of the backward ride (customer → store).

	The app already knows store_lat, store_lng, pickup_address (it sends them
	during forward ride via rider_location_details), so those are accepted as
	inputs here. After calling this, the rider app continues sending location
	updates via rider_location_details with ride_status="backward_ride".
	The admin map page shows the backward ride on the same view automatically.

	Args:
		order_id: The delivered order ID
		rider_id: Rider ID
		lat: Rider's current latitude (app sends this)
		lng: Rider's current longitude (app sends this)
		store_lat: Store latitude (app already has this from forward ride)
		store_lng: Store longitude (app already has this from forward ride)
		pickup_address: Store address string (app already has this)
	"""
	try:
		# ✅ Fetch order
		try:
			order = frappe.get_doc("Order", order_id)
		except frappe.DoesNotExistError:
			return api_response(False, "Order not found", [], "ORDER_NOT_FOUND", 404)

		# ✅ Verify rider is assigned
		if order.assigned_rider != rider_id:
			return api_response(
				False,
				"This order is not assigned to you",
				[],
				"UNAUTHORIZED_RIDER",
				403
			)

		# ✅ Order must be Delivered OR already in Return to Store (repeated location pings)
		if order.workflow_state not in ("Delivered", "Return to Store","Order Cancelled"):
			return api_response(
				False,
				f"Order must be Delivered before returning to store. Current status: {order.workflow_state}",
				[],
				"INVALID_ORDER_STATE",
				400
			)

		# ✅ Multi-order: rider still has other open orders -> NOT heading back yet.
		# Don't start the backward ride / backward distance tracking; tell the app the next stop.
		if _mo.count_open_orders(rider_id) > 0:
			_next_stop = None
			try:
				_route = _mo.build_route(rider_id)
				_next_stop = _route[0] if _route else None
			except Exception:
				pass
			return api_response(
				True,
				"More deliveries pending. Continue to the next stop.",
				{
					"order_id": order_id,
					"ride_status": "forward_ride",
					"workflow_state": frappe.db.get_value("Rider", rider_id, "rider_workflow"),
					"remaining_orders": _mo.count_open_orders(rider_id),
					"next_stop": _next_stop
				}
			)

		# ✅ Publish backward ride location to admin map (same realtime channel as forward ride)
		try:
			frappe.publish_realtime(
				"rider_location_update",
				{
					"rider_id": rider_id,
					"order_id": order_id,
					"lat": float(lat) if lat else None,
					"lng": float(lng) if lng else None,
					"ride_status": "backward_ride",
					"store_lat": store_lat or "",
					"store_lng": store_lng or "",
					"pickup_address": pickup_address or "",
					"drop_address": "",
					"timestamp": str(now_datetime())
				}
			)
		except Exception:
			pass

		# ✅ Update rider workflow only — Order stays "Delivered" permanently.
		# Never write post-delivery states back to Order.workflow_state.
		if order.workflow_state in ("Delivered", "Return to Store"):
			_mo.sync_rider_workflow(rider_id, "Return to Store")
			frappe.db.commit()

		# ✅ Mark backward ride start time in Redis + accumulate backward distance + flush to DB
		try:
			import redis as _redis
			import json as _json
			import time as _time
			_redis_client = _redis.Redis.from_url(frappe.conf.get("redis_cache") or "redis://localhost:6379")
			_TTL = 43200
			_bwd_start_key  = f"rider_bwd_start:{rider_id}:{order_id}"
			_bwd_dist_key   = f"rider_bwd_dist:{rider_id}:{order_id}"
			_prev_loc_key   = f"rider_prev_loc:{rider_id}:{order_id}"
			# Record start time only on first backward call
			if not _redis_client.get(_bwd_start_key):
				_redis_client.setex(_bwd_start_key, _TTL, str(_time.time()))
			# Update live location + accumulate distance (same logic as rider_location_details)
			if lat and lng:
				_lat_f = float(lat)
				_lng_f = float(lng)
				# ✅ Haversine accumulation from previous GPS point
				_prev_raw = _redis_client.get(_prev_loc_key)
				if _prev_raw:
					_prev = _json.loads(_prev_raw)
					_seg_km = haversine_km(_prev["lat"], _prev["lng"], _lat_f, _lng_f)
					_cur_bwd = float(_redis_client.get(_bwd_dist_key) or 0)
					_redis_client.setex(_bwd_dist_key, _TTL, str(round(_cur_bwd + _seg_km, 6)))
				# Always update previous location with current position
				_redis_client.setex(_prev_loc_key, _TTL, _json.dumps({"lat": _lat_f, "lng": _lng_f}))
				# Update live location cache
				_redis_client.setex(
					f"rider_location:{rider_id}",
					300,
					_json.dumps({"lat": _lat_f, "lng": _lng_f, "order_id": order_id, "ride_status": "backward_ride"})
				)

			# ✅ Flush running backward distance + elapsed time to DB on every call
			# (Do NOT rely on arrived_at_store being called — this ensures data is always saved)
			_bwd_dist_final   = round(float(_redis_client.get(_bwd_dist_key) or 0), 3)
			_bwd_start_raw    = _redis_client.get(_bwd_start_key)
			_bwd_time_elapsed = int((_time.time() - float(_bwd_start_raw)) / 60) if _bwd_start_raw else 0
			if _bwd_dist_final > 0 or _bwd_time_elapsed > 0:
				frappe.db.sql("""
					UPDATE `tabDelivery_History`
					SET actual_backward_distance = %s,
					    actual_backward_time     = %s,
					    modified                 = %s
					WHERE order_id = %s AND rider_id = %s
				""", (_bwd_dist_final, _bwd_time_elapsed, now_datetime(), order_id, rider_id))
				frappe.db.commit()
		except Exception:
			pass

		return api_response(
			True,
			"Backward ride started. Navigate to store.",
			{
				"order_id": order_id,
				"ride_status": "backward_ride",
				"workflow_state": "Return to Store"
			}
		)

	except Exception as e:
		try:
			frappe.log_error(message=str(e), title="Back to Store Error")
		except Exception:
			pass
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


# =====================================================
# 5. UTILITY FUNCTIONS
# =====================================================

def send_fcm_notification(rider_id, fcm_token, title, message, order_payload):
	"""Send FCM notification to rider using Firebase Cloud Messaging v1 API"""
	try:
		import requests
		import os
		import json
		from google.oauth2 import service_account
		import google.auth.transport.requests

		# ✅ Get Firebase service account JSON path
		service_account_path = os.path.join(
			frappe.get_app_path('sindhiapp'),
			'service.json'
		)

		# ✅ Check if service.json exists
		if not os.path.exists(service_account_path):
			frappe.log_error(
				message="Firebase service.json not found",
				title="FCM Configuration Error"
			)
			return False

		# ✅ Load service.json and extract project_id
		with open(service_account_path) as f:
			service_account_json = json.load(f)
			project_id = service_account_json.get('project_id')

		if not project_id:
			frappe.log_error(
				message="project_id not found in service.json",
				title="FCM Configuration Error"
			)
			return False

		# ✅ Generate fresh Bearer token from service account (AUTOMATED)
		try:
			creds = service_account.Credentials.from_service_account_file(
				service_account_path,
				scopes=['https://www.googleapis.com/auth/firebase.messaging']
			)
			creds.refresh(google.auth.transport.requests.Request())
			bearer_token = creds.token
		except Exception as e:
			frappe.log_error(
				message=f"Failed to generate Bearer token: {str(e)}",
				title="FCM Token Generation Error"
			)
			return False

		if not bearer_token:
			frappe.log_error(
				message="Bearer token is empty after refresh",
				title="FCM Token Error"
			)
			return False

		# ✅ Firebase Cloud Messaging v1 API endpoint
		fcm_url = f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"

		# ✅ Build request payload (same as working curl)
		payload = {
			"message": {
				"token": fcm_token,
				"notification": {
					"title": title,
					"body": message
				},
				"data": {
					"order_payload": order_payload
				},
				"android": {
					"priority": "high"
				}
			}
		}

		# ✅ Send request with fresh Bearer token
		headers = {
			"Authorization": f"Bearer {bearer_token}",
			"Content-Type": "application/json"
		}

		response = requests.post(fcm_url, json=payload, headers=headers)

		if response.status_code == 200:
			frappe.logger().info(f"✅ FCM v1 notification sent to rider {rider_id}")
			return True
		else:
			frappe.log_error(
				message=f"FCM Error ({response.status_code}): {response.text}",
				title="FCM Send Notification Error"
			)
			return False

	except Exception as e:
		frappe.log_error(message=str(e), title="Send FCM Notification Error")
		return False


def send_delivery_otp_notification(order_id, otp):
    """Send delivery OTP to customer (SMS/Email)"""
    try:
        order = frappe.get_doc("Order", order_id)

        # ✅ Send SMS (via SMS API if configured)
        message = f"Your delivery OTP is: {otp}. Share this with delivery partner to confirm delivery."

        if order.customer_mob_no:
            # You can integrate SMS API here
            frappe.logger().info(f"Delivery OTP {otp} sent to {order.customer_mob_no}")

        return True

    except Exception as e:
        frappe.log_error(message=str(e), title="Send OTP Notification Error")
        return False


def send_delivery_completion_notification(order_id):
    """Send delivery completion notification to customer"""
    try:
        order = frappe.get_doc("Order", order_id)

        if order.customer_mob_no:
            message = f"Your order {order_id} has been delivered successfully."
            # SMS API integration
            frappe.logger().info(f"Delivery completion notification sent to {order.customer_mob_no}")

        return True

    except Exception as e:
        frappe.log_error(message=str(e), title="Send Completion Notification Error")
        return False


# =====================================================
# 6. UTILITY: Get Available Riders (for admin dropdown)
# =====================================================

@frappe.whitelist()
def get_available_riders():
    """Get list of active riders for admin selection"""
    try:
        riders = frappe.db.get_list(
            "Rider",
            filters={"is_active": 1},
            fields=["name", "rider_name", "mobile_number"],
            order_by="rider_name",
            ignore_permissions=True
        )

        return api_response(
            True,
            f"Found {len(riders)} active rider(s)",
            {"riders": riders}
        )

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Available Riders Error")
        return api_response(False, str(e), [], "SERVER_ERROR", 500)


# =====================================================
# 7. RIDER APIs - Mark Order Arrived (NEW)
# =====================================================

@frappe.whitelist(allow_guest=False)
def mark_order_arrived(order_id, rider_id, latitude=None, longitude=None):
	"""
	Mark order as arrived at delivery location

	Use Case: Rider on route to delivery, clicks "Mark as Arrived" button
	          Updates order status and records arrival time + location

	Args:
		order_id: Order ID
		rider_id: Rider ID (verification)
		latitude: Optional - rider's current latitude
		longitude: Optional - rider's current longitude

	Returns:
		{
			"status": bool,
			"message": str,
			"data": {
				"order_id": str,
				"arrived_at": str (timestamp),
				"status": "Arrived"
			}
		}
	"""
	try:
		# ✅ Fetch order
		try:
			order = frappe.get_doc("Order", order_id)
		except frappe.DoesNotExistError:
			return api_response(False, "Order not found", [], "ORDER_NOT_FOUND", 404)

		# ✅ Verify rider is assigned to this order
		if order.assigned_rider != rider_id:
			return api_response(
				False,
				f"This order is assigned to {order.assigned_rider}, not you",
				[],
				"UNAUTHORIZED_RIDER",
				403
			)

		# ✅ Check if order is out for delivery
		if order.workflow_state != "Out For Delivery":
			return api_response(
				False,
				f"Order must be in 'Out For Delivery' state. Current state: {order.workflow_state}",
				[],
				"INVALID_ORDER_STATE",
				400
			)

		# ✅ Check if already arrived
		if hasattr(order, 'arrived_at') and order.arrived_at:
			return api_response(
				True,
				"Order already marked as arrived",
				{
					"order_id": order_id,
					"arrived_at": str(order.arrived_at),
					"status": "Awaiting customer"
				}
			)

		# ✅ Mark arrived with timestamp and location
		order.arrived_at = now_datetime()
		order.workflow_state = "Awaiting customer"

		# Optional: Save location if provided
		if latitude and longitude:
			order.arrival_latitude = float(latitude)
			order.arrival_longitude = float(longitude)

		order.save(ignore_permissions=True)
		_mo.sync_rider_workflow(rider_id, "Awaiting customer")

		# ✅ Log arrival action (use "accepted" as allowed action type)
		frappe.get_doc({
			"doctype": "Order Rider Logs",
			"order_id": order_id,
			"rider_id": rider_id,
			"action": "accepted",
			"timestamp": now_datetime(),
			"notes": f"Rider arrived at delivery location. Lat: {latitude}, Lng: {longitude}"
		}).insert(ignore_permissions=True)

		frappe.db.commit()

		# ✅ Save final actual distances + times to Delivery History on arrival
		try:
			import redis as _redis
			import json as _json
			import time as _time

			_redis_client = _redis.Redis.from_url(frappe.conf.get("redis_cache") or "redis://localhost:6379")

			_fwd_dist = round(float(_redis_client.get(f"rider_fwd_dist:{rider_id}:{order_id}") or 0), 3)
			_bwd_dist = round(float(_redis_client.get(f"rider_bwd_dist:{rider_id}:{order_id}") or 0), 3)

			_fwd_start = _redis_client.get(f"rider_fwd_start:{rider_id}:{order_id}")
			_bwd_start = _redis_client.get(f"rider_bwd_start:{rider_id}:{order_id}")
			_fwd_time = int((_time.time() - float(_fwd_start)) / 60) if _fwd_start else 0
			_bwd_time = int((_time.time() - float(_bwd_start)) / 60) if _bwd_start else 0

			frappe.db.sql("""
				UPDATE `tabDelivery_History`
				SET actual_forward_distance  = %s,
				    actual_backward_distance = %s,
				    actual_forward_time      = %s,
				    actual_backward_time     = %s,
				    completed_at             = %s,
				    modified                 = %s
				WHERE order_id = %s AND rider_id = %s
			""", (_fwd_dist, _bwd_dist, _fwd_time, _bwd_time,
			      now_datetime(), now_datetime(), order_id, rider_id))
			frappe.db.commit()
		except Exception as _dist_err:
			try:
				frappe.log_error(message=str(_dist_err), title="Delivery History Final Distance Error")
			except Exception:
				pass

		return api_response(
			True,
			"Order marked as arrived",
			{
				"order_id": order_id,
				"arrived_at": str(order.arrived_at),
				"status": "Awaiting customer"
			}
		)

	except Exception as e:
		frappe.log_error(message=str(e), title="Mark Order Arrived Error")
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


# =====================================================
# RIDER LIVE LOCATION TRACKING APIs
# =====================================================

@frappe.whitelist()
def get_maps_api_key():
	"""Return Google Maps API key for admin pages."""
	return get_google_maps_api_key()

@frappe.whitelist(allow_guest=False)
def rider_location(rider_id, order_id, lat, lng, ride_status="forward_ride"):
	"""
	Real-time location update from rider app (called every 30-40 meters).
	Updates rider's live location in Redis/DB and stores a tracking record.

	Args:
		rider_id: Rider document name
		order_id: Active order being delivered
		lat: Current latitude
		lng: Current longitude
		ride_status: "forward_ride" (pickup → customer) or "backward_ride" (customer → store)

	Returns:
		{ status, message }
	"""
	try:
		validate_request()

		if not rider_id or not order_id or lat is None or lng is None:
			return api_response(False, "rider_id, order_id, lat and lng are required", [], "MISSING_PARAMS", 400)

		lat = float(lat)
		lng = float(lng)

		# ✅ Update rider's live location in Redis (reuse existing mechanism)
		try:
			import redis
			redis_client = redis.Redis.from_url(frappe.conf.get("redis_cache") or "redis://localhost:6379")
			import json as _json
			redis_client.setex(
				f"rider_location:{rider_id}",
				300,  # 5 min TTL
				_json.dumps({"lat": lat, "lng": lng, "order_id": order_id, "ride_status": ride_status})
			)
		except Exception:
			pass

		# ✅ Also update location on Rider doc
		try:
			frappe.db.set_value("Rider", rider_id, {
				"current_latitude": lat,
				"current_longitude": lng
			}, update_modified=False)
		except Exception:
			pass

		frappe.db.commit()

		# ✅ Reverse geocode rider's current lat/lng via Google Maps API
		current_address = ""
		try:
			api_key = get_google_maps_api_key()
			rev_resp = requests.get(
				"https://maps.googleapis.com/maps/api/geocode/json",
				params={"latlng": f"{lat},{lng}", "key": api_key},
				timeout=10
			)
			rev_data = rev_resp.json()
			if rev_data.get("status") == "OK" and rev_data.get("results"):
				current_address = rev_data["results"][0].get("formatted_address", "")
		except Exception:
			pass

		# ✅ Push to admin live tracking map via WebSocket
		frappe.publish_realtime(
			"rider_location_update",
			{
				"rider_id": rider_id,
				"order_id": order_id,
				"lat": lat,
				"lng": lng,
				"ride_status": ride_status,
				"current_address": current_address,
				"timestamp": str(now_datetime())
			}
		)

		return api_response(True, "Location updated", {
			"rider_id": rider_id,
			"lat": lat,
			"lng": lng,
			"current_address": current_address
		})

	except Exception as e:
		try:
			frappe.log_error(message=str(e), title="Rider Location Update Error")
		except Exception:
			pass
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


@frappe.whitelist(allow_guest=False)
def rider_location_details(rider_id, order_id, lat, lng, ride_status="forward_ride",
		date=None, time=None, distance_from_last=None, pickup_address=None, drop_address=None,
		store_lat=None, store_lng=None, drop_lat=None, drop_lng=None):
	"""
	Store detailed tracking record in Riders Rides table.
	All fields come from the app — backend just saves and publishes to admin map.

	Args:
		rider_id: Rider document name
		order_id: Active order being delivered
		lat: Current latitude
		lng: Current longitude
		ride_status: "forward_ride" or "backward_ride"
		date: Date from app (YYYY-MM-DD)
		time: Time from app (HH:MM:SS)
		distance_from_last: Distance from last hit sent by app (e.g. "120 m")
		pickup_address: Store/pickup address sent by app
		drop_address: Customer delivery address sent by app
	"""
	try:
		validate_request()

		if not rider_id or not order_id or lat is None or lng is None:
			return api_response(False, "rider_id, order_id, lat and lng are required", [], "MISSING_PARAMS", 400)

		lat = float(lat)
		lng = float(lng)

		from frappe.utils import nowdate, nowtime
		import redis as _redis
		import json as _json
		import time as _time

		record_date = date or nowdate()
		record_time = time or nowtime()
		record_distance = distance_from_last or ""
		record_pickup = pickup_address or ""
		record_drop = drop_address or ""

		# ✅ STEP 1: Write latest location to Redis (every 5s call)
		try:
			_redis_client = _redis.Redis.from_url(frappe.conf.get("redis_cache") or "redis://localhost:6379")
			_redis_client.setex(
				f"rider_location:{rider_id}",
				300,  # 5-min TTL
				_json.dumps({"lat": lat, "lng": lng, "order_id": order_id, "ride_status": ride_status})
			)
			# Cache pickup/drop coords for route map generation (write once per order on first forward ping)
			if ride_status == "forward_ride" and store_lat and store_lng and drop_lat and drop_lng:
				_coords_key = f"rider_route_coords:{rider_id}:{order_id}"
				if not _redis_client.get(_coords_key):
					_redis_client.setex(_coords_key, 43200, _json.dumps({
						"store_lat": float(store_lat),
						"store_lng": float(store_lng),
						"drop_lat":  float(drop_lat),
						"drop_lng":  float(drop_lng),
					}))
		except Exception:
			pass

		# ✅ STEP 1B: Haversine distance from previous GPS point → accumulate per direction
		_TTL = 43200  # 12-hour TTL for all distance/time keys
		_prev_key      = f"rider_prev_loc:{rider_id}:{order_id}"
		_fwd_dist_key  = f"rider_fwd_dist:{rider_id}:{order_id}"
		_bwd_dist_key  = f"rider_bwd_dist:{rider_id}:{order_id}"
		_fwd_start_key = f"rider_fwd_start:{rider_id}:{order_id}"
		_bwd_start_key = f"rider_bwd_start:{rider_id}:{order_id}"

		try:
			_prev_raw = _redis_client.get(_prev_key)
			if _prev_raw:
				_prev = _json.loads(_prev_raw)
				_seg_km = haversine_km(_prev["lat"], _prev["lng"], lat, lng)
			else:
				_seg_km = 0.0

			# Always update previous point
			_redis_client.setex(_prev_key, _TTL, _json.dumps({"lat": lat, "lng": lng}))

			if ride_status == "forward_ride":
				_cur_fwd = float(_redis_client.get(_fwd_dist_key) or 0)
				_redis_client.setex(_fwd_dist_key, _TTL, str(round(_cur_fwd + _seg_km, 6)))
				# Record start time only on first forward ping
				if not _redis_client.get(_fwd_start_key):
					_redis_client.setex(_fwd_start_key, _TTL, str(_time.time()))
			else:  # backward_ride
				_cur_bwd = float(_redis_client.get(_bwd_dist_key) or 0)
				_redis_client.setex(_bwd_dist_key, _TTL, str(round(_cur_bwd + _seg_km, 6)))
				# Record start time only on first backward ping
				if not _redis_client.get(_bwd_start_key):
					_redis_client.setex(_bwd_start_key, _TTL, str(_time.time()))
		except Exception:
			pass

		# ✅ STEP 2: Read from Redis — single source of truth for live location
		redis_location = get_live_location_redis(rider_id)
		publish_lat = redis_location.get("lat", lat) if redis_location else lat
		publish_lng = redis_location.get("lng", lng) if redis_location else lng

		# ✅ STEP 3: Push to admin map via WebSocket (every 5s — realtime)
		frappe.publish_realtime(
			"rider_location_update",
			{
				"rider_id": rider_id,
				"order_id": order_id,
				"lat": publish_lat,
				"lng": publish_lng,
				"ride_status": ride_status,
				"distance_from_last": record_distance,
				"pickup_address": record_pickup,
				"drop_address": record_drop,
				"store_lat": store_lat or "",
				"store_lng": store_lng or "",
				"drop_lat": drop_lat or "",
				"drop_lng": drop_lng or "",
				"timestamp": str(now_datetime())
			}
		)

		# ✅ STEP 4: Insert to DB only every 30 seconds (not every 5s call)
		# Uses Redis key "rider_location_last_db_save:{rider_id}" to track last save time
		should_save_db = False
		try:
			_last_save_key = f"rider_location_last_db_save:{rider_id}"
			_last_save = _redis_client.get(_last_save_key)
			if _last_save is None:
				# Never saved before — save now
				should_save_db = True
			else:
				_elapsed = _time.time() - float(_last_save)
				if _elapsed >= 30:
					should_save_db = True
		except Exception:
			# If Redis check fails, fall back to always saving
			should_save_db = True

		if should_save_db:
			try:
				frappe.get_doc({
					"doctype": "Riders Rides",
					"rider_id": rider_id,
					"order_id": order_id,
					"lat": publish_lat,
					"lng": publish_lng,
					"ride_status": ride_status,
					"timestamp": now_datetime(),
					"date": record_date,
					"time": record_time,
					"pickup_address": record_pickup,
					"drop_address": record_drop,
					"distance_from_last": record_distance
				}).insert(ignore_permissions=True)
				frappe.db.commit()

				# Update last DB save timestamp in Redis
				_redis_client.setex(_last_save_key, 3600, str(_time.time()))  # 1hr TTL
			except Exception as _db_err:
				try:
					frappe.log_error(message=str(_db_err), title="Rider Rides DB Save Error")
				except Exception:
					pass

		return api_response(True, "Location updated", {
			"rider_id": rider_id,
			"order_id": order_id,
			"lat": publish_lat,
			"lng": publish_lng,
			"ride_status": ride_status,
			"date": record_date,
			"time": record_time,
			"distance_from_last": record_distance,
			"pickup_address": record_pickup,
			"drop_address": record_drop,
			"saved_to_db": should_save_db
		})

	except Exception as e:
		try:
			frappe.log_error(message=str(e), title="Rider Location Details Error")
		except Exception:
			pass
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


# =====================================================
# RIDER APIs - Submit Help / Cancellation Reason
# =====================================================

@frappe.whitelist(allow_guest=False)
def submit_help_reason(order_id, rider_id, cancellation_reason):
	"""
	Rider submits a help reason from the Help dialog.
	Saves the selected reason into the Order's cancellation_reason column.

	Args:
		order_id           : The order the rider is raising help for
		rider_id           : Rider submitting the request
		cancellation_reason: The selected help option title

	Returns:
		{
			"status": bool,
			"message": str,
			"data": {
				"order_id": str,
				"cancellation_reason": str
			}
		}
	"""
	try:
		if not order_id or not rider_id or not cancellation_reason:
			return api_response(False, "order_id, rider_id and cancellation_reason are required", [], "MISSING_PARAMS", 400)

		# Verify order exists
		try:
			order = frappe.get_doc("Order", order_id)
		except frappe.DoesNotExistError:
			return api_response(False, "Order not found", [], "ORDER_NOT_FOUND", 404)

		# Verify this rider is assigned to the order
		if order.assigned_rider != rider_id:
			return api_response(False, "This order is not assigned to you", [], "UNAUTHORIZED_RIDER", 403)

		# Save the cancellation reason
		order.cancellation_reason = cancellation_reason

		# If order is active (Out For Delivery or Awaiting customer), cancel it
		# and set rider workflow back to Return to Store
		workflow_updated = False
		if order.workflow_state in ("Out For Delivery", "Awaiting customer"):
			order.workflow_state = "Order Cancelled"
			order.save(ignore_permissions=True)
			_mo.sync_rider_workflow(rider_id, "Return to Store")
			workflow_updated = True
		else:
			# For any other state, just save the reason without touching workflow
			order.save(ignore_permissions=True)

		frappe.db.commit()

		# Notify rider when their help request results in order cancellation
		if workflow_updated:
			try:
				rider_fcm = frappe.db.get_value("Rider", rider_id, "fcm_token")
				if rider_fcm:
					enqueue(
						method="sindhiapp.rider.rider_order_assignment.send_fcm_notification",
						queue="default",
						timeout=300,
						rider_id=rider_id,
						fcm_token=rider_fcm,
						title="Order Cancelled",
						message=f"Order has been marked as canceled. Reason: {cancellation_reason}.",
						order_payload=json.dumps({"type": "order_cancelled", "order_id": order_id, "reason": cancellation_reason, "sent_at": str(now_datetime())})
					)
			except Exception:
				pass

		return api_response(
			True,
			"Help reason saved successfully",
			{
				"order_id": order_id,
				"cancellation_reason": cancellation_reason,
				"workflow_state": order.workflow_state,
				"workflow_updated": workflow_updated
			}
		)

	except Exception as e:
		try:
			frappe.log_error(message=str(e), title="Submit Help Reason Error")
		except Exception:
			pass
		return api_response(False, str(e), [], "SERVER_ERROR", 500)


# =====================================================
# UTILITY: Generate delivery route map snapshot
# =====================================================

def _generate_and_save_route_map(rider_id, order_id):
	"""
	Fetch store/drop coords (from Redis if available, else look them up from DB),
	call Google Maps Directions API to get the encoded route polyline, build a
	Static Maps URL, and persist it to tabDelivery_History.route_map_url.

	Called once from arrived_at_store — failure is non-fatal (logged only).
	"""
	import redis as _r
	import json as _j
	import requests as _req
	from urllib.parse import quote as _quote

	_redis_client = _r.Redis.from_url(frappe.conf.get("redis_cache") or "redis://localhost:6379")
	_coords_raw = _redis_client.get(f"rider_route_coords:{rider_id}:{order_id}")

	if _coords_raw:
		# Fast path: coords were sent by app during location pings
		_coords    = _j.loads(_coords_raw)
		_store_lat = _coords.get("store_lat")
		_store_lng = _coords.get("store_lng")
		_drop_lat  = _coords.get("drop_lat")
		_drop_lng  = _coords.get("drop_lng")
	else:
		# Fallback: app didn't send coords in pings — look them up from DB
		_store_lat = _store_lng = _drop_lat = _drop_lng = None
		try:
			_order = frappe.get_doc("Order", order_id)

			# Store address → coords (same logic as lock_order)
			_store_address = None
			if getattr(_order, "pincode", None):
				_store_address = frappe.db.get_value(
					"Store Location", {"pincode": _order.pincode, "enable": 1}, "store_address"
				)
			if not _store_address:
				_store_address = frappe.db.get_value("Store Location", {"enable": 1}, "store_address")

			if _store_address:
				_api_key_tmp = get_google_maps_api_key()
				_sgeo = _req.get(
					"https://maps.googleapis.com/maps/api/geocode/json",
					params={"address": _store_address, "key": _api_key_tmp},
					timeout=10,
				)
				_sgeo_data = _sgeo.json()
				if _sgeo_data.get("status") == "OK" and _sgeo_data.get("results"):
					_sloc = _sgeo_data["results"][0]["geometry"]["location"]
					_store_lat = _sloc.get("lat")
					_store_lng = _sloc.get("lng")

			# Drop coords from delivery address
			_coord_result = get_order_delivery_coordinates(order_id, _order)
			if _coord_result.get("status"):
				_drop_lat = _coord_result.get("lat")
				_drop_lng = _coord_result.get("lng")
		except Exception as _lookup_err:
			frappe.log_error(message=str(_lookup_err), title="Route Map Coord Lookup Error")

	if not all([_store_lat, _store_lng, _drop_lat, _drop_lng]):
		return

	_api_key = get_google_maps_api_key()
	if not _api_key:
		return

	# Step 1: Directions API → encoded overview polyline (road-accurate route)
	_poly = None
	try:
		_dir_resp = _req.get(
			"https://maps.googleapis.com/maps/api/directions/json",
			params={
				"origin":      f"{_store_lat},{_store_lng}",
				"destination": f"{_drop_lat},{_drop_lng}",
				"mode":        "driving",
				"key":         _api_key,
			},
			timeout=10
		)
		_dir_data = _dir_resp.json()
		if _dir_data.get("status") == "OK":
			_poly = _dir_data["routes"][0]["overview_polyline"]["points"]
	except Exception:
		pass  # Fall through to straight-line fallback

	# Step 2: Build Static Maps URL (800×450 px, @2x for crisp Retina)
	_static_url = (
		"https://maps.googleapis.com/maps/api/staticmap"
		"?size=800x450&scale=2&maptype=roadmap"
		f"&markers=color:green%7Clabel:S%7C{_store_lat},{_store_lng}"
		f"&markers=color:red%7Clabel:D%7C{_drop_lat},{_drop_lng}"
	)
	if _poly:
		_static_url += f"&path=color:0x1A73E8FF%7Cweight:5%7Cenc:{_quote(_poly)}"
	else:
		# Fallback: straight blue line when Directions API fails
		_static_url += (
			f"&path=color:0x1A73E8FF%7Cweight:4"
			f"%7C{_store_lat},{_store_lng}%7C{_drop_lat},{_drop_lng}"
		)
	_static_url += f"&key={_api_key}"

	# Step 3: Persist to DB
	frappe.db.sql("""
		UPDATE `tabDelivery_History`
		SET route_map_url = %s,
		    pickup_lat    = %s,
		    pickup_lng    = %s,
		    drop_lat      = %s,
		    drop_lng      = %s,
		    modified      = %s
		WHERE order_id = %s AND rider_id = %s
	""", (_static_url, _store_lat, _store_lng, _drop_lat, _drop_lng,
	      now_datetime(), order_id, rider_id))
	frappe.db.commit()


@frappe.whitelist(allow_guest=False)
def arrived_at_store(rider_id, order_id=None):
        """
        Called when rider physically arrives back at the store after a return.
        Sets rider workflow state to "Arrived at store".

        Args:
                rider_id  (str): Rider document name (required)
                order_id  (str): Optional — if provided, logs the arrival against this order

        Returns:
                api_response with updated workflow state
        """
        try:
                if not rider_id:
                        return api_response(False, "rider_id is required", [], "MISSING_PARAMS", 400)

                if not frappe.db.exists("Rider", rider_id):
                        return api_response(False, "Rider not found", [], "RIDER_NOT_FOUND", 404)

                # Back at the store: rider is available again (no QR return scan needed).
                # Not reset while the rider still holds open orders (multi-order).
                _store_wf = _mo.sync_rider_workflow(rider_id, "Awaiting New Order")
                if _store_wf == "Awaiting New Order":
                        _mo.queue_realert()

                # ✅ Save final backward distance + time to Delivery History
                if order_id:
                        try:
                                import redis as _redis
                                import time as _time

                                _redis_client = _redis.Redis.from_url(
                                        frappe.conf.get("redis_cache") or "redis://localhost:6379"
                                )

                                _bwd_dist_raw  = _redis_client.get(f"rider_bwd_dist:{rider_id}:{order_id}")
                                _bwd_start_raw = _redis_client.get(f"rider_bwd_start:{rider_id}:{order_id}")

                                _bwd_dist = round(float(_bwd_dist_raw or 0), 3)
                                _bwd_time = int((_time.time() - float(_bwd_start_raw)) / 60) if _bwd_start_raw else 0

                                if _bwd_dist > 0 or _bwd_time > 0:
                                        frappe.db.sql("""
                                                UPDATE `tabDelivery_History`
                                                SET actual_backward_distance = %s,
                                                    actual_backward_time     = %s,
                                                    modified                 = %s
                                                WHERE order_id = %s AND rider_id = %s
                                        """, (_bwd_dist, _bwd_time, now_datetime(), order_id, rider_id))
                                        frappe.db.commit()

                                # Clean up Redis keys for this order
                                for _key in [
                                        f"rider_bwd_dist:{rider_id}:{order_id}",
                                        f"rider_bwd_start:{rider_id}:{order_id}",
                                        f"rider_fwd_dist:{rider_id}:{order_id}",
                                        f"rider_fwd_start:{rider_id}:{order_id}",
                                        f"rider_prev_loc:{rider_id}:{order_id}",
                                ]:
                                        try:
                                                _redis_client.delete(_key)
                                        except Exception:
                                                pass

                        except Exception as _bwd_err:
                                try:
                                        frappe.log_error(message=str(_bwd_err), title="Backward Distance Save Error")
                                except Exception:
                                        pass

                # ✅ Generate and save route map snapshot for this delivery
                if order_id:
                        try:
                                _generate_and_save_route_map(rider_id, order_id)
                        except Exception as _map_err:
                                try:
                                        frappe.log_error(message=str(_map_err), title="Route Map Generation Error")
                                except Exception:
                                        pass

                # Optionally log against the order
                if order_id and frappe.db.exists("Order", order_id):
                        try:
                                frappe.get_doc({
                                        "doctype": "Order Rider Logs",
                                        "order": order_id,
                                        "rider": rider_id,
                                        "action": "Arrived at store",
                                        "timestamp": frappe.utils.now()
                                }).insert(ignore_permissions=True)
                                frappe.db.commit()
                        except Exception:
                                pass  # Log failure should not block the response

                frappe.db.commit()

                return api_response(
                        True,
                        "Arrived at store status updated",
                        {
                                "rider_id": rider_id,
                                "order_id": order_id or "",
                                "rider_workflow": _store_wf or "Awaiting New Order"
                        }
                )

        except Exception as e:
                try:
                        frappe.log_error(message=str(e), title="Arrived At Store Error")
                except Exception:
                        pass
                return api_response(False, str(e), [], "SERVER_ERROR", 500)


@frappe.whitelist(allow_guest=False)
def get_delivery_route_map(delivery_name):
	"""
	Return the route_map_url for a Delivery_History record.
	Used by the Delivery_History form to render the route snapshot image.

	Args:
		delivery_name (str): Delivery_History document name (e.g. DEL000001)

	Returns:
		str: Google Maps Static API URL, or "" if not yet generated
	"""
	if not delivery_name:
		return ""
	# Direct SQL so the field works even before it appears in the doctype meta
	result = frappe.db.sql(
		"SELECT route_map_url FROM `tabDelivery_History` WHERE name = %s",
		delivery_name, as_dict=True
	)
	if result:
		return result[0].get("route_map_url") or ""
	return ""


@frappe.whitelist(allow_guest=False)
def collect_cash(order_id, rider_id):
        """
        Called when rider taps "Collect Cash" on the app.
        Sets payment_status = "Cash Collected" and payment_received = 1
        on the given order.

        Args:
                order_id (str): Order document name (required)
                rider_id (str): Rider document name (required) — used to verify assignment

        Returns:
                api_response with updated payment fields
        """
        try:
                if not order_id or not rider_id:
                        return api_response(False, "order_id and rider_id are required", [], "MISSING_PARAMS", 400)

                if not frappe.db.exists("Order", order_id):
                        return api_response(False, "Order not found", [], "ORDER_NOT_FOUND", 404)

                order = frappe.get_doc("Order", order_id)

                if order.assigned_rider != rider_id:
                        return api_response(False, "This order is not assigned to you", [], "UNAUTHORIZED_RIDER", 403)

                order.payment_status = "Cash Collected"
                order.payment_received = 1
                order.save(ignore_permissions=True)
                frappe.db.commit()

                return api_response(
                        True,
                        "Cash collected successfully",
                        {
                                "order_id": order_id,
                                "payment_status": "Cash Collected",
                                "payment_received": 1
                        }
                )

        except Exception as e:
                try:
                        frappe.log_error(message=str(e), title="Collect Cash Error")
                except Exception:
                        pass
                return api_response(False, str(e), [], "SERVER_ERROR", 500)


@frappe.whitelist(allow_guest=False)
def get_order_payment_status(order_id):
        """
        Returns payment_mode, payment_status, and payment_received for a given order.

        Args:
                order_id (str): Order document name (required)

        Returns:
                {
                    "status": true,
                    "data": {
                        "order_id": "Order-40888",
                        "payment_mode": "Cash On Delivery",
                        "payment_status": "Cash Collected",
                        "payment_received": 1
                    }
                }
        """
        try:
                if not order_id:
                        return api_response(False, "order_id is required", [], "MISSING_PARAMS", 400)

                order = frappe.db.get_value(
                        "Order",
                        order_id,
                        ["payment_mode", "payment_status", "payment_received"],
                        as_dict=True
                )

                if not order:
                        return api_response(False, "Order not found", [], "ORDER_NOT_FOUND", 404)

                return api_response(
                        True,
                        "Payment details fetched successfully",
                        {
                                "order_id": order_id,
                                "payment_mode": order.payment_mode or "",
                                "payment_status": order.payment_status or "",
                                "payment_received": int(order.payment_received or 0)
                        }
                )

        except Exception as e:
                try:
                        frappe.log_error(message=str(e), title="Get Order Payment Status Error")
                except Exception:
                        pass
                return api_response(False, str(e), [], "SERVER_ERROR", 500)