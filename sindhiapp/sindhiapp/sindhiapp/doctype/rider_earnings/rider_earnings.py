# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from datetime import datetime, date, timedelta
from frappe.utils import flt, getdate, nowdate, get_first_day_of_week, get_last_day_of_week


class RiderEarnings(Document):
	"""
	Rider Earnings tracking document
	Tracks all earnings, bonuses, and deductions for riders
	Dynamically calculates from tabRider Pay Settings and tabDelivery_History
	"""
	
	def before_save(self):
		"""Calculate all earnings before saving"""
		# Initialize all bonus and deduction fields to 0 if not set
		self.incentives = flt(self.incentives, 2) or 0
		self.ontime_bonus = flt(self.ontime_bonus, 2) or 0
		self.shift_bonus = flt(self.shift_bonus, 2) or 0
		self.rating_bonus = flt(self.rating_bonus, 2) or 0
		self.refer_earn = flt(self.refer_earn, 2) or 0
		self.deductions = flt(self.deductions, 2) or 0
		
		# Calculate earnings
		self.fetch_fixed_amount_from_settings()
		self.calculate_deliveries_and_distance()
		self.shift_bonus = self.calculate_shift_bonus_from_deliveries()
		self.calculate_today_and_week_earnings()
		self.calculate_total_earnings()
		self.last_updated = datetime.now()
	
	def fetch_fixed_amount_from_settings(self):
		"""Fetch fixed_weekly_pay from active Rider Pay Settings"""
		try:
			# Get active pay settings
			pay_settings = frappe.db.get_value(
				"Rider Pay Settings",
				{"is_active": 1},
				["fixed_weekly_pay", "base_pay_per_km"],
				as_dict=True
			)
			
			if pay_settings:
				self.fixed_amount = flt(pay_settings.fixed_weekly_pay, 2)
				self.period_month = frappe.utils.nowdate()
				self.period_year = frappe.utils.nowdate()
			else:
				# Fallback to default if no active settings
				self.fixed_amount = 2250.00
				self.period_month = frappe.utils.nowdate()
				self.period_year = frappe.utils.nowdate()
				
		except Exception as e:
			frappe.log_error(f"Error fetching pay settings: {str(e)}", "Rider Earnings - Fetch Settings")
			self.fixed_amount = 2250.00
	
	def calculate_deliveries_and_distance(self):
		"""Calculate total deliveries and distance from tabDelivery_History"""
		if not self.rider_id:
			return
		
		try:
			# Count total delivered orders from tabDelivery_History
			# Use actual_forward_distance (real GPS) when available, fall back to estimated distance_km
			delivery_data = frappe.db.sql("""
				SELECT 
					COUNT(*) as total_deliveries,
					COALESCE(SUM(actual_forward_distance), 0) as total_distance,
					GROUP_CONCAT(name) as delivery_ids
				FROM `tabDelivery_History`
				WHERE rider_id = %s 
				AND status = 'Delivered'
				AND week_no = %s
			""", (self.rider_id, self.week_no or 0), as_dict=True)
			
			if delivery_data and len(delivery_data) > 0:
				self.total_deliveries = delivery_data[0].total_deliveries or 0
				total_distance = flt(delivery_data[0].total_distance, 2)
				
				# Get base pay per km from tabRider Pay Settings
				base_pay_per_km = self.get_base_pay_per_km()
				
				# Calculate distance earnings
				self.distance_earnings = flt(total_distance * base_pay_per_km, 2)
				
				# Auto-calculate ontime_bonus from delivery history
				self.ontime_bonus = self.calculate_ontime_bonus_from_deliveries()
			else:
				self.total_deliveries = 0
				self.distance_earnings = 0
				self.ontime_bonus = 0
				
		except Exception as e:
			frappe.log_error(f"Error calculating deliveries: {str(e)}", "Rider Earnings - Deliveries")
			self.total_deliveries = 0
			self.distance_earnings = 0
	
	def calculate_today_and_week_earnings(self):
		"""Calculate today's and this week's distance-based earnings from tabDelivery_History"""
		if not self.rider_id:
			return
		
		try:
			base_pay_per_km = self.get_base_pay_per_km()
			today = getdate()
			
			# Today's earnings from tabDelivery_History
			# Use actual_forward_distance (real GPS) when available, fall back to estimated distance_km
			today_data = frappe.db.sql("""
				SELECT COALESCE(SUM(actual_forward_distance), 0) as distance
				FROM `tabDelivery_History`
				WHERE rider_id = %s 
				AND status = 'Delivered'
				AND week_no = %s
				AND DATE(date_time_delivery) = %s
			""", (self.rider_id, self.week_no or 0, today), as_dict=True)
			
			today_distance = flt(today_data[0].distance if today_data else 0, 2)
			self.today_deliveries = flt(today_distance * base_pay_per_km, 2)
			
			# This week's total earnings (all deliveries for this week_no) from tabDelivery_History
			week_data = frappe.db.sql("""
				SELECT COALESCE(SUM(actual_forward_distance), 0) as distance
				FROM `tabDelivery_History`
				WHERE rider_id = %s 
				AND status = 'Delivered'
				AND week_no = %s
			""", (self.rider_id, self.week_no or 0), as_dict=True)
			
			week_distance = flt(week_data[0].distance if week_data else 0, 2)
			self.this_week_deliveries = flt(week_distance * base_pay_per_km, 2)
			
		except Exception as e:
			frappe.log_error(f"Error calculating period earnings: {str(e)}", "Rider Earnings - Period Calc")
			self.today_deliveries = 0
			self.this_week_deliveries = 0
	
	def calculate_ontime_bonus_from_deliveries(self):
		"""Sum ontime bonus from all qualifying delivered orders in tabDelivery_History"""
		try:
			ontime_settings = frappe.db.get_value(
				"Rider Ontime Bonus Settings",
				{"is_active": 1, "is_enabled": 1},
				["bonus_per_delivery", "time_limit_minutes", "max_distance_km"],
				as_dict=True
			)
			if not ontime_settings:
				return flt(self.ontime_bonus, 2) or 0
			
			bonus_per_delivery = flt(ontime_settings.get('bonus_per_delivery', 0), 2)
			time_limit = flt(ontime_settings.get('time_limit_minutes', 30), 2)
			max_distance = flt(ontime_settings.get('max_distance_km', 10), 2)
			
			if bonus_per_delivery <= 0:
				return 0
			
			result = frappe.db.sql("""
				SELECT COUNT(*) as qualifying
				FROM `tabDelivery_History`
				WHERE rider_id = %s
					AND status = 'Delivered'
					AND week_no = %s
					AND IFNULL(actual_forward_distance, 0) <= %s
					AND actual_forward_time <= %s
					AND actual_forward_time > 0
			""", (self.rider_id, self.week_no or 0, max_distance, time_limit), as_dict=True)
			
			qualifying_count = result[0].qualifying if result else 0
			return flt(qualifying_count * bonus_per_delivery, 2)
		except Exception as e:
			frappe.log_error(f"Error calculating ontime bonus: {str(e)}", "Rider Earnings - Ontime Bonus")
			return flt(self.ontime_bonus, 2) or 0

	def calculate_shift_bonus_from_deliveries(self):
		"""Calculate shift bonus by matching date_time_delivery against tabRider Shift Bonus schedules"""
		try:
			active_shifts = frappe.db.sql("""
				SELECT shift_name, start_time, end_time, bonus_per_hour
				FROM `tabRider Shift Bonus`
				WHERE is_active = 1
				ORDER BY start_time ASC
			""", as_dict=True)
			if not active_shifts:
				return flt(self.shift_bonus, 2) or 0

			def _fmt_time(t):
				if hasattr(t, 'total_seconds'):
					secs = int(t.total_seconds())
					return f"{secs // 3600:02d}:{(secs % 3600) // 60:02d}:00"
				return str(t)[:8] if len(str(t)) >= 8 else str(t) + ":00"

			total_shift_bonus = 0.0
			for shift in active_shifts:
				st = _fmt_time(shift['start_time'])
				et = _fmt_time(shift['end_time'])
				bph = flt(shift['bonus_per_hour'], 2)

				result = frappe.db.sql("""
					SELECT COALESCE(SUM(actual_forward_time), 0) AS total_mins
					FROM `tabDelivery_History`
					WHERE rider_id = %s
					  AND status = 'Delivered'
					  AND week_no = %s
					  AND actual_forward_time > 0
					  AND TIME(date_time_delivery) BETWEEN %s AND %s
				""", (self.rider_id, self.week_no or 0, st, et), as_dict=True)

				total_mins = flt(result[0]['total_mins'] if result else 0, 2)
				total_hours = round(total_mins / 60, 4)
				total_shift_bonus += round(total_hours * bph, 2)

			return round(total_shift_bonus, 2)
		except Exception as e:
			frappe.log_error(f"Error calculating shift bonus: {str(e)}", "Rider Earnings - Shift Bonus")
			return flt(self.shift_bonus, 2) or 0

	def get_base_pay_per_km(self):
		"""Get base pay per km from active settings"""
		try:
			base_pay = frappe.db.get_value(
				"Rider Pay Settings",
				{"is_active": 1},
				"base_pay_per_km"
			)
			return flt(base_pay, 2) if base_pay else 5.00
		except:
			return 5.00
	
	def calculate_total_earnings(self):
		"""Calculate total earnings from all components"""
		# Base earnings
		fixed = flt(self.fixed_amount, 2) or 0
		incentives = flt(self.incentives, 2) or 0
		distance = flt(self.distance_earnings, 2) or 0
		
		# Bonuses
		ontime = flt(self.ontime_bonus, 2) or 0
		shift = flt(self.shift_bonus, 2) or 0
		rating = flt(self.rating_bonus, 2) or 0
		referral = flt(self.refer_earn, 2) or 0
		
		# Deductions
		deductions = flt(self.deductions, 2) or 0
		
		# Total earnings (before deductions) - includes distance earnings
		self.total_earnings = fixed + incentives + distance + ontime + shift + rating + referral
		
		# Net payable (after deductions)
		self.net_payable = self.total_earnings - deductions
	
	def update_delivery_counts(self):
		"""Update delivery counts from orders - kept for backward compatibility"""
		self.calculate_deliveries_and_distance()
		self.calculate_today_and_week_earnings()

	def sync_week_no_from_delivery_history(self):
		"""Sync week_no from the most recent Delivered delivery in tabDelivery_History"""
		if not self.rider_id:
			return
		try:
			result = frappe.db.sql("""
				SELECT week_no
				FROM `tabDelivery_History`
				WHERE rider_id = %s
				  AND status = 'Delivered'
				  AND week_no IS NOT NULL
				  AND week_no > 0
				ORDER BY COALESCE(completed_at, created_at) DESC
				LIMIT 1
			""", (self.rider_id,), as_dict=True)
			if result:
				self.week_no = result[0]['week_no']
		except Exception as e:
			frappe.log_error(f"Error syncing week_no: {str(e)}", "Rider Earnings - Sync Week No")


@frappe.whitelist()
def get_detailed_earnings_breakdown(rider_earnings_name):
	"""
	Get detailed earnings breakdown for a rider when clicking on the record
	Shows precise calculations and formulas used
	
	Args:
		rider_earnings_name: Name of the Rider Earnings document
		
	Returns:
		dict: Detailed breakdown with all calculations
	"""
	try:
		# Get the Rider Earnings document
		doc = frappe.get_doc("Rider Earnings", rider_earnings_name)
		
		if not doc:
			return {
				"success": False,
				"message": "Rider Earnings record not found"
			}
		
		# Get rider details from tabRider
		rider = frappe.db.get_value(
			"Rider",
			doc.rider_id,
			["name", "full_name", "city", "status", "joining_date"],
			as_dict=True
		)
		
		# Get pay settings from tabRider Pay Settings
		pay_settings = frappe.db.get_value(
			"Rider Pay Settings",
			{"is_active": 1},
			["fixed_weekly_pay", "base_pay_per_km", "name"],
			as_dict=True
		) or {}
		
		# Get delivery statistics from tabDelivery_History
		# Use actual_forward_distance (real GPS) when available, fall back to estimated distance_km
		delivery_stats = frappe.db.sql("""
			SELECT 
				COUNT(*) as total_count,
				COALESCE(SUM(actual_forward_distance), 0) as total_distance,
				COALESCE(AVG(actual_forward_distance), 0) as avg_distance
			FROM `tabDelivery_History`
			WHERE rider_id = %s AND status = 'Delivered'
		""", (doc.rider_id,), as_dict=True)[0]
		
		# Today's deliveries
		today = getdate()
		today_stats = frappe.db.sql("""
			SELECT 
				COUNT(*) as count,
				COALESCE(SUM(actual_forward_distance), 0) as distance
			FROM `tabDelivery_History`
			WHERE rider_id = %s 
			AND status = 'Delivered'
			AND DATE(COALESCE(completed_at, created_at)) = %s
		""", (doc.rider_id, today), as_dict=True)[0]
		
		# This week's deliveries
		week_start = get_first_day_of_week(today)
		week_end = get_last_day_of_week(today)
		week_stats = frappe.db.sql("""
			SELECT 
				COUNT(*) as count,
				COALESCE(SUM(actual_forward_distance), 0) as distance
			FROM `tabDelivery_History`
			WHERE rider_id = %s 
			AND status = 'Delivered'
			AND DATE(COALESCE(completed_at, created_at)) BETWEEN %s AND %s
		""", (doc.rider_id, week_start, week_end), as_dict=True)[0]
		
		# Calculate earnings with formulas
		base_pay_per_km = flt(pay_settings.get('base_pay_per_km', 5), 2)
		fixed_weekly = flt(pay_settings.get('fixed_weekly_pay', 2250), 2)
		
		total_distance = flt(delivery_stats['total_distance'], 2)
		distance_earnings = flt(total_distance * base_pay_per_km, 2)
		
		today_distance = flt(today_stats['distance'], 2)
		today_earnings = flt(today_distance * base_pay_per_km, 2)
		
		week_distance = flt(week_stats['distance'], 2)
		week_earnings = flt(week_distance * base_pay_per_km, 2)
		
		# Build response with formulas
		return {
			"success": True,
			"data": {
				"rider_info": {
					"rider_id": doc.rider_id,
					"name": rider.get('full_name') if rider else doc.name_field,
					"city": rider.get('city') if rider else "",
					"status": rider.get('status') if rider else "Active",
					"joining_date": rider.get('joining_date') if rider else None
				},
				"earnings_summary": {
					"total_earnings": flt(doc.total_earnings, 2),
					"fixed_amount": flt(doc.fixed_amount, 2),
					"distance_earnings": distance_earnings,
					"incentives": flt(doc.incentives, 2),
					"total_bonuses": flt(doc.ontime_bonus, 2) + flt(doc.shift_bonus, 2) + flt(doc.rating_bonus, 2) + flt(doc.refer_earn, 2),
					"deductions": flt(doc.deductions, 2),
					"net_payable": flt(doc.net_payable, 2)
				},
				"bonuses_breakdown": {
					"ontime_bonus": flt(doc.ontime_bonus, 2),
					"shift_bonus": flt(doc.shift_bonus, 2),
					"rating_bonus": flt(doc.rating_bonus, 2),
					"refer_earn": flt(doc.refer_earn, 2)
				},
				"delivery_stats": {
					"total_deliveries": doc.total_deliveries or 0,
					"total_distance_km": total_distance,
					"average_distance_km": flt(delivery_stats['avg_distance'], 2),
					"today_deliveries": today_stats['count'] or 0,
					"today_distance_km": today_distance,
					"week_deliveries": week_stats['count'] or 0,
					"week_distance_km": week_distance
				},
				"period_earnings": {
					"today": today_earnings,
					"this_week": week_earnings
				},
				"pay_settings": {
					"fixed_weekly_pay": fixed_weekly,
					"base_pay_per_km": base_pay_per_km,
					"settings_name": pay_settings.get('name', 'Default Settings')
				},
				"formulas": {
					"distance_earnings": f"{total_distance} km × ₹{base_pay_per_km} per km = ₹{distance_earnings}",
					"today_formula": f"{today_distance} km × ₹{base_pay_per_km} per km = ₹{today_earnings}",
					"week_formula": f"{week_distance} km × ₹{base_pay_per_km} per km = ₹{week_earnings}",
					"total_formula": f"Fixed (₹{fixed_weekly}) + Distance (₹{distance_earnings}) + Bonuses (₹{flt(doc.ontime_bonus + doc.shift_bonus + doc.rating_bonus + doc.refer_earn, 2)}) + Incentives (₹{flt(doc.incentives, 2)}) - Deductions (₹{flt(doc.deductions, 2)}) = ₹{flt(doc.net_payable, 2)}"
				},
				"payout_info": {
					"last_payout_date": doc.last_payout_date,
					"last_payout_amount": flt(doc.last_payout_amount, 2) if hasattr(doc, 'last_payout_amount') else 0
				},
				"last_updated": doc.last_updated
			}
		}
		
	except Exception as e:
		frappe.log_error(f"Error fetching earnings breakdown: {str(e)}", "Rider Earnings Breakdown Error")
		return {
			"success": False,
			"message": f"Error: {str(e)}"
		}


@frappe.whitelist()
def get_rider_delivery_details(rider_id, status=None, from_date=None, to_date=None, week_start=None, week_end=None, week_no=None):
	"""
	Get ALL delivery records for a specific rider from tabDelivery_History
	Used to display detailed delivery table when clicking on Rider Earnings
	
	Args:
		rider_id: Rider ID to fetch deliveries for
		status: Optional filter by status (Delivered, In Transit, etc.)
		from_date: Optional start date filter
		to_date: Optional end date filter
	
	Returns:
		{
			"success": True,
			"data": {
				"rider_info": {...},
				"deliveries": [...],
				"summary": {...}
			}
		}
	"""
	try:
		# Get rider info
		rider = frappe.db.get_value("Rider", rider_id, ["full_name", "mobile_number", "status"], as_dict=True)
		
		if not rider:
			return {
				"success": False,
				"message": f"Rider {rider_id} not found"
			}
		
		# Build SQL query with optional filters
		conditions = ["rider_id = %(rider_id)s"]
		params = {"rider_id": rider_id}
		
		if status:
			conditions.append("status = %(status)s")
			params["status"] = status
		
		if from_date:
			conditions.append("DATE(date_time_delivery) >= %(from_date)s")
			params["from_date"] = from_date
		
		if to_date:
			conditions.append("DATE(date_time_delivery) <= %(to_date)s")
			params["to_date"] = to_date

		# Week filter takes priority over from_date/to_date when provided
		if week_start and week_end:
			# Remove any existing date conditions and replace with week range
			conditions = [c for c in conditions if "from_date" not in c and "to_date" not in c]
			# Use date_time_delivery (canonical) — same as all other earnings calculations
			conditions.append("DATE(date_time_delivery) BETWEEN %(week_start)s AND %(week_end)s")
			params["week_start"] = week_start
			params["week_end"] = week_end

		# week_no filter: only deliveries belonging to this payout week number
		if week_no:
			conditions.append("week_no = %(week_no)s")
			params["week_no"] = int(week_no)
		
		where_clause = " AND ".join(conditions)
		
		# Fetch all deliveries with details
		deliveries = frappe.db.sql(f"""
			SELECT 
				name as delivery_id,
				delivery_code,
				order_id,
				pickup_location,
				delivery_location,
				distance_km,
				actual_forward_distance,
				actual_backward_distance,
				actual_forward_time,
				IFNULL(actual_forward_distance, 0) as effective_distance_km,
				status,
				date_time_delivery,
				date_time_delivery as date_time,
				DATE(date_time_delivery) as delivery_date,
				TIME(date_time_delivery) as delivery_time,
				order_value,
				payment_status,
				customer_id,
				address_line1,
				city,
				state,
				pincode
			FROM `tabDelivery_History`
			WHERE {where_clause}
			ORDER BY date_time_delivery DESC
		""", params, as_dict=True)
		
		# Get base pay per km for earnings calculation (including active flags)
		pay_settings = frappe.db.get_value(
			"Rider Pay Settings",
			{"is_active": 1},
			["base_pay_per_km", "return_pay_per_km", "fixed_weekly_pay",
			 "base_pay_forward_active", "base_pay_return_active"],
			as_dict=True
		) or {}

		# Zero out rates when the component flag is disabled
		_fwd_active = int(pay_settings.get('base_pay_forward_active') or 0) if pay_settings else 1
		_ret_active = int(pay_settings.get('base_pay_return_active') or 0)  if pay_settings else 1
		base_pay_per_km   = flt(pay_settings.get('base_pay_per_km', 4), 2)   if _fwd_active else 0.0
		return_pay_per_km = flt(pay_settings.get('return_pay_per_km', 2), 2) if _ret_active else 0.0

		# Section flags from Rider Incentive Settings (default 1 = active)
		def _incentive_flag(key):
			row = frappe.db.sql(
				"SELECT value FROM `tabSingles` WHERE doctype='Rider Incentive Settings' AND field=%s LIMIT 1",
				(key,), as_list=True
			)
			return int(row[0][0]) if row and row[0][0] is not None else 1

		_sf_ontime     = _incentive_flag('ontime_is_enabled')
		_sf_shift      = _incentive_flag('shift_bonus_is_enabled')
		_sf_rating     = _incentive_flag('rating_is_enabled')
		_sf_milestones = _incentive_flag('milestones_is_enabled')
		
		# Get on-time bonus settings
		ontime_settings = frappe.db.get_value(
			"Rider Ontime Bonus Settings",
			{"is_active": 1, "is_enabled": 1},
			["bonus_per_delivery", "time_limit_minutes", "max_distance_km"],
			as_dict=True
		) or {}
		
		ontime_bonus_per_delivery = flt(ontime_settings.get('bonus_per_delivery', 0), 2)
		ontime_time_limit = flt(ontime_settings.get('time_limit_minutes', 30), 2)
		ontime_max_distance = flt(ontime_settings.get('max_distance_km', 10), 2)

		# Get active shift bonus settings
		active_shifts = frappe.db.sql("""
			SELECT shift_name, start_time, end_time, bonus_per_hour
			FROM `tabRider Shift Bonus`
			WHERE is_active = 1
			ORDER BY start_time ASC
		""", as_dict=True)

		def _fmt_shift_time(t):
			if hasattr(t, 'total_seconds'):
				secs = int(t.total_seconds())
				return f"{secs // 3600:02d}:{(secs % 3600) // 60:02d}:00"
			return str(t)[:8] if len(str(t)) >= 8 else str(t) + ":00"

		shift_defs = []
		for sh in active_shifts:
			shift_defs.append({
				"shift_name": sh["shift_name"],
				"start_time": _fmt_shift_time(sh["start_time"]),
				"end_time": _fmt_shift_time(sh["end_time"]),
				"bonus_per_hour": flt(sh["bonus_per_hour"], 2)
			})
		
		# Calculate earnings for each delivery
		total_distance = 0
		total_backward_distance = 0
		total_earnings = 0
		total_ontime_earnings = 0
		delivered_count = 0
		ontime_qualified_count = 0
		total_shift_earnings = 0
		shift_qualified_count = 0

		from sindhiapp.sindhiapp.utils.payout_week_calculator import get_payout_week_for_datetime
		from sindhiapp.rider.incentive_api import get_festival_date_rates_map
		festival_rate_map = get_festival_date_rates_map()
		
		for delivery in deliveries:
			# Use actual GPS forward distance when available, fall back to estimated distance_km
			fwd_distance = flt(delivery.effective_distance_km, 2)
			bwd_distance = flt(delivery.get('actual_backward_distance') or 0, 2)
			distance = fwd_distance  # kept for on-time / shift bonus checks that use forward distance

			# Check if this delivery falls on a festival date with custom rates
			date_key = str(delivery.delivery_date) if delivery.get('delivery_date') else ''
			festival_rates = festival_rate_map.get(date_key, {})
			effective_fwd_rate = festival_rates.get('base_pay_forward') or base_pay_per_km
			effective_ret_rate = festival_rates.get('base_pay_return') or return_pay_per_km

			forward_earning = flt(fwd_distance * effective_fwd_rate, 2)
			backward_earning = flt(bwd_distance * effective_ret_rate, 2)
			km_earning = round(forward_earning + backward_earning, 2)
			delivery['km_earning'] = km_earning
			delivery['forward_earning'] = forward_earning
			delivery['backward_earning'] = backward_earning
			delivery['forward_distance'] = fwd_distance
			delivery['backward_distance'] = bwd_distance
			delivery['base_pay_per_km'] = effective_fwd_rate
			delivery['return_pay_per_km'] = effective_ret_rate
			delivery['is_festival_day'] = bool(festival_rates)
			
			# Calculate on-time bonus earning
			delivery['ontime_earning'] = 0
			delivery['is_ontime_qualified'] = False
			
			if delivery.status == 'Delivered' and ontime_bonus_per_delivery > 0:
				# Use actual GPS-tracked forward time; fall back to estimated if not yet tracked
				actual_time = flt(delivery.get('actual_forward_time') or 0, 2)
				
				# Check if delivery qualifies for on-time bonus
				if actual_time > 0 and actual_time <= ontime_time_limit and distance <= ontime_max_distance:
					delivery['ontime_earning'] = ontime_bonus_per_delivery
					delivery['is_ontime_qualified'] = True
					total_ontime_earnings += ontime_bonus_per_delivery
					ontime_qualified_count += 1

			# Determine which shift this delivery falls in (by date_time_delivery)
			delivery['shift_name'] = None
			delivery['shift_earn'] = 0.0
			if delivery.status == 'Delivered' and shift_defs:
				# Use date_time_delivery for shift matching; fall back to date_time
				raw_dt = delivery.get('date_time_delivery') or delivery.get('date_time')
				if raw_dt:
					if hasattr(raw_dt, 'strftime'):
						delivery_time_str = raw_dt.strftime("%H:%M:%S")
					else:
						# Extract time portion from string
						delivery_time_str = str(raw_dt)[11:19] if len(str(raw_dt)) >= 19 else ""
					if delivery_time_str:
						for sh in shift_defs:
							if sh['start_time'] <= delivery_time_str <= sh['end_time']:
								delivery['shift_name'] = sh['shift_name']
								fwd_time = flt(delivery.get('actual_forward_time') or 0, 2)
								if fwd_time > 0:
									earn = round((fwd_time / 60) * sh['bonus_per_hour'], 2)
									delivery['shift_earn'] = earn
									total_shift_earnings += earn
									shift_qualified_count += 1
								break
			
			# Format date & time
			if delivery.date_time:
				delivery['formatted_date'] = delivery.date_time.strftime("%Y-%m-%d") if hasattr(delivery.date_time, 'strftime') else str(delivery.date_time)
				delivery['formatted_time'] = delivery.date_time.strftime("%I:%M %p") if hasattr(delivery.date_time, 'strftime') else ""
				# Assign payout week number using helper
				try:
					wk = get_payout_week_for_datetime(delivery.date_time)
					delivery['week_no'] = wk['week_number']
					delivery['week_label'] = wk['period']
				except Exception:
					delivery['week_no'] = None
					delivery['week_label'] = ''
			else:
				delivery['week_no'] = None
				delivery['week_label'] = ''
			
			# Add to totals
			total_distance += fwd_distance
			total_backward_distance += bwd_distance
			if delivery.status == 'Delivered':
				total_earnings += km_earning
				delivered_count += 1
		
		# Summary statistics — pass the active week filter so milestones reflect the same week.
		# When only week_no is provided (form loads without explicit dates), resolve the week
		# start/end from tabRider Pay Settings so we don't fall back to the current week.
		_ms_week_start = params.get("week_start") or week_start
		_ms_week_end   = params.get("week_end")   or week_end
		if (not _ms_week_start or not _ms_week_end) and week_no:
			try:
				_wps = frappe.db.sql(
					"SELECT week_start_date, week_end_date, year "
					"FROM `tabRider Pay Settings` WHERE week_number=%s "
					"ORDER BY year DESC LIMIT 1",
					(int(week_no),), as_dict=True
				)
				if _wps and _wps[0].get("week_start_date"):
					_ms_week_start = str(_wps[0]["week_start_date"])
					_ms_week_end   = str(_wps[0]["week_end_date"])
				else:
					# Fallback: use payout week calculator with current year
					from sindhiapp.sindhiapp.utils.payout_week_calculator import get_week_boundaries as _gwb
					_wb = _gwb(int(week_no), frappe.utils.now_datetime().year)
					_ms_week_start = str(_wb["week_start_date"])
					_ms_week_end   = str(_wb["week_end_date"])
			except Exception:
				pass
		weekly_milestones = get_rider_weekly_milestone_summary(
			rider_id,
			week_start=_ms_week_start,
			week_end=_ms_week_end
		)
		if not weekly_milestones.get("success"):
			weekly_milestones = {
				"success": True,
				"data": {
					"week_info": {},
					"weekly_delivery_count": 0,
					"milestones": [],
					"achieved_count": 0,
					"total_milestone_earning": 0
				}
			}

		summary = {
			"total_deliveries": len(deliveries),
			"delivered_count": delivered_count,
			"in_transit_count": len([d for d in deliveries if d.status == 'In Transit']),
			"pickup_count": len([d for d in deliveries if d.status == 'Pickup']),
			"total_distance_km": flt(total_distance, 2),
			"total_backward_distance_km": flt(total_backward_distance, 2),
			"total_earnings": flt(total_earnings, 2),
			"total_ontime_earnings": flt(total_ontime_earnings, 2),
			"ontime_qualified_count": ontime_qualified_count,
			"average_distance_per_delivery": flt(total_distance / len(deliveries), 2) if deliveries else 0,
			"base_pay_per_km": base_pay_per_km,
			"return_pay_per_km": return_pay_per_km,
			"ontime_bonus_settings": {
				"bonus_per_delivery": ontime_bonus_per_delivery,
				"time_limit_minutes": ontime_time_limit,
				"max_distance_km": ontime_max_distance
			},
			"shift_bonus_details": {
				"shifts": shift_defs,
				"shift_qualified_count": shift_qualified_count,
				"total_shift_earnings": round(total_shift_earnings, 2)
			},
			"weekly_milestones": weekly_milestones.get("data", {}),
			"section_flags": {
				"forward_active":     _fwd_active,
				"return_active":      _ret_active,
				"ontime_enabled":     _sf_ontime,
				"shift_enabled":      _sf_shift,
				"rating_enabled":     _sf_rating,
				"milestones_enabled": _sf_milestones,
			}
		}
		
		return {
			"success": True,
			"data": {
				"rider_info": {
					"rider_id": rider_id,
					"full_name": rider.full_name,
					"mobile_number": rider.mobile_number,
					"status": rider.status
				},
				"deliveries": deliveries,
				"summary": summary,
				"filters_applied": {
					"status": status,
					"from_date": from_date,
					"to_date": to_date,
					"week_start": week_start,
					"week_end": week_end
				}
			}
		}
		
	except Exception as e:
		frappe.log_error(f"Error fetching delivery details: {str(e)}", "Rider Delivery Details Error")
		return {
			"success": False,
			"message": f"Error fetching delivery details: {str(e)}"
		}


@frappe.whitelist()
def get_rider_weekly_milestone_summary(rider_id, week_start=None, week_end=None):
	"""Return weekly milestone achievement rows for a rider using admin-defined milestones.
	Accepts optional week_start / week_end to filter by a specific payout week;
	defaults to the current payout week.
	"""
	try:
		if not rider_id:
			return {"success": False, "message": "rider_id is required"}

		from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week

		if week_start and week_end:
			# Reconstruct a minimal week_info from the supplied dates
			day_fmt = "%%-d %%b"
			try:
				from datetime import datetime as _dt
				ws_label = _dt.strptime(week_start, "%Y-%m-%d").strftime("%-d %b")
				we_label = _dt.strptime(week_end,   "%Y-%m-%d").strftime("%-d %b")
			except Exception:
				ws_label = week_start
				we_label = week_end
			# Derive week_number + year from the start date so milestone query is week-specific
			try:
				from sindhiapp.sindhiapp.utils.payout_week_calculator import get_payout_week_for_datetime as _gpw
				_derived = _gpw(week_start)
				week_info = {
					"week_start_date": week_start,
					"week_end_date":   week_end,
					"week_label":      f"{ws_label} – {we_label}",
					"week_number":     _derived.get("week_number"),
					"year":            _derived.get("year"),
				}
			except Exception:
				week_info = {
					"week_start_date": week_start,
					"week_end_date":   week_end,
					"week_label":      f"{ws_label} – {we_label}"
				}
		else:
			week_info = get_current_payout_week()
			week_start = week_info["week_start_date"]
			week_end   = week_info["week_end_date"]
			try:
				from datetime import datetime as _dt
				ws_label = _dt.strptime(week_start, "%Y-%m-%d").strftime("%-d %b")
				we_label = _dt.strptime(week_end,   "%Y-%m-%d").strftime("%-d %b")
				week_info["week_label"] = f"{ws_label} – {we_label}"
			except Exception:
				week_info["week_label"] = f"{week_start} – {week_end}"

		weekly_count_result = frappe.db.sql("""
			SELECT COUNT(*) as total_deliveries
			FROM `tabDelivery_History`
			WHERE rider_id = %(rider_id)s
				AND status = 'Delivered'
				AND DATE(COALESCE(completed_at, created_at)) BETWEEN %(week_start)s AND %(week_end)s
		""", {
			"rider_id": rider_id,
			"week_start": week_start,
			"week_end": week_end
		}, as_dict=True)

		weekly_delivery_count = int(weekly_count_result[0].get("total_deliveries") or 0) if weekly_count_result else 0

		# Determine current week number / year so we can scope to the active rate card.
		# Fall back to is_active=1 for pre-migration rows that have no week stamp.
		try:
			_wn = int(week_info.get("week_number") or 0)
			_yr = int(week_info.get("year") or 0)
		except Exception:
			_wn = _yr = 0

		if _wn > 0 and _yr > 0:
			milestone_rows = frappe.db.sql("""
				SELECT name, delivery_count, incentive_amount
				FROM `tabRider Weekly Milestone`
				WHERE IFNULL(delivery_count, 0) > 0
				  AND week_number = %s AND year = %s
				ORDER BY delivery_count DESC
			""", (_wn, _yr), as_dict=True)
			# Fallback: week-stamped rows not found — use is_active=1
			if not milestone_rows:
				milestone_rows = frappe.db.sql("""
					SELECT name, delivery_count, incentive_amount
					FROM `tabRider Weekly Milestone`
					WHERE IFNULL(delivery_count, 0) > 0
					  AND is_active = 1
					ORDER BY delivery_count DESC
				""", as_dict=True)
		else:
			milestone_rows = frappe.db.sql("""
				SELECT name, delivery_count, incentive_amount
				FROM `tabRider Weekly Milestone`
				WHERE IFNULL(delivery_count, 0) > 0
				  AND is_active = 1
				ORDER BY delivery_count DESC
			""", as_dict=True)

		milestones = []
		achieved_count = 0
		total_milestone_earning = 0

		for row in milestone_rows:
			delivery_count = int(row.get("delivery_count") or 0)
			incentive_amount = flt(row.get("incentive_amount"), 2)
			is_achieved = weekly_delivery_count >= delivery_count

			if is_achieved:
				achieved_count += 1
				total_milestone_earning += incentive_amount

			milestones.append({
				"milestone_id": row.get("name"),
				"delivery_count": delivery_count,
				"progress_count": min(weekly_delivery_count, delivery_count),
				"progress_label": f"{min(weekly_delivery_count, delivery_count)}/{delivery_count}",
				"is_achieved": is_achieved,
				"status_label": "Achieved" if is_achieved else "---",
				"incentive_amount": incentive_amount
			})

		return {
			"success": True,
			"data": {
				"week_info": week_info,
				"weekly_delivery_count": weekly_delivery_count,
				"milestones": milestones,
				"achieved_count": achieved_count,
				"total_milestone_earning": flt(total_milestone_earning, 2)
			}
		}
	except Exception as e:
		frappe.log_error(f"Error fetching weekly milestones: {str(e)}", "Rider Weekly Milestone Summary Error")
		return {"success": False, "message": f"Error fetching weekly milestones: {str(e)}"}


@frappe.whitelist()
def get_rider_weekly_milestone_deliveries(rider_id, delivery_count, week_start=None, week_end=None):
	"""Return deliveries that contribute toward a selected weekly milestone.
	Accepts optional week_start / week_end to scope to the selected payout week;
	defaults to the current payout week.
	"""
	try:
		if not rider_id:
			return {"success": False, "message": "rider_id is required"}

		milestone_delivery_count = int(delivery_count or 0)
		if milestone_delivery_count <= 0:
			return {"success": False, "message": "delivery_count is required"}

		from sindhiapp.sindhiapp.utils.payout_week_calculator import get_current_payout_week

		if week_start and week_end:
			# Build a minimal week_info from supplied dates
			try:
				from datetime import datetime as _dt
				ws_label = _dt.strptime(week_start, "%Y-%m-%d").strftime("%-d %b")
				we_label = _dt.strptime(week_end,   "%Y-%m-%d").strftime("%-d %b")
			except Exception:
				ws_label, we_label = week_start, week_end
			week_info = {
				"week_start_date": week_start,
				"week_end_date":   week_end,
				"week_label":      f"{ws_label} – {we_label}"
			}
		else:
			week_info = get_current_payout_week()
			week_start = week_info["week_start_date"]
			week_end   = week_info["week_end_date"]
			try:
				from datetime import datetime as _dt
				ws_label = _dt.strptime(week_start, "%Y-%m-%d").strftime("%-d %b")
				we_label = _dt.strptime(week_end,   "%Y-%m-%d").strftime("%-d %b")
				week_info["week_label"] = f"{ws_label} – {we_label}"
			except Exception:
				week_info["week_label"] = f"{week_start} – {week_end}"

		deliveries = frappe.db.sql(f"""
			SELECT
				name as delivery_id,
				delivery_code,
				order_id,
				customer_id,
				delivery_location,
				address_line1,
				city,
				state,
				COALESCE(completed_at, created_at) as ride_datetime
			FROM `tabDelivery_History`
			WHERE rider_id = %(rider_id)s
				AND status = 'Delivered'
				AND DATE(COALESCE(completed_at, created_at)) BETWEEN %(week_start)s AND %(week_end)s
			ORDER BY COALESCE(completed_at, created_at) ASC, creation ASC
			LIMIT {milestone_delivery_count}
		""", {
			"rider_id": rider_id,
			"week_start": week_start,
			"week_end": week_end
		}, as_dict=True)

		for index, delivery in enumerate(deliveries, start=1):
			delivery["progress_index"] = index
			delivery["progress_label"] = f"{index}/{milestone_delivery_count}"
			if delivery.get("ride_datetime"):
				ride_datetime = delivery.get("ride_datetime")
				delivery["formatted_ride_datetime"] = ride_datetime.strftime("%Y-%m-%d %H:%M:%S") if hasattr(ride_datetime, "strftime") else str(ride_datetime)
			else:
				delivery["formatted_ride_datetime"] = ""
			delivery_address_parts = [
				delivery.get("delivery_location"),
				delivery.get("address_line1"),
				delivery.get("city"),
				delivery.get("state")
			]
			delivery["delivery_display"] = ", ".join([str(part) for part in delivery_address_parts if part])

		return {
			"success": True,
			"data": {
				"week_info": week_info,
				"milestone_delivery_count": milestone_delivery_count,
				"deliveries": list(reversed(deliveries)),
				"delivery_count": len(deliveries)
			}
		}
	except Exception as e:
		frappe.log_error(f"Error fetching weekly milestone deliveries: {str(e)}", "Rider Weekly Milestone Deliveries Error")
		return {"success": False, "message": f"Error fetching weekly milestone deliveries: {str(e)}"}


@frappe.whitelist()
def get_available_weeks(rider_id):
	"""
	Get all distinct payout weeks for which a rider has deliveries.
	Returns list of week options formatted as: "Week 16 (20 Apr - 26 Apr)"
	Used to populate the Week Filter select field dynamically.
	"""
	try:
		from sindhiapp.sindhiapp.utils.payout_week_calculator import get_payout_week_for_datetime

		# Fetch all distinct delivery dates for this rider
		# Use date_time_delivery (canonical delivery timestamp) — not created_at/completed_at
		rows = frappe.db.sql("""
			SELECT DISTINCT DATE(date_time_delivery) as delivery_date
			FROM `tabDelivery_History`
			WHERE rider_id = %(rider_id)s
			AND status = 'Delivered'
			AND date_time_delivery IS NOT NULL
			ORDER BY delivery_date ASC
		""", {"rider_id": rider_id}, as_dict=True)

		seen_week_keys = {}
		week_options = []

		for row in rows:
			d = row["delivery_date"]
			if not d:
				continue
			week_info = get_payout_week_for_datetime(str(d))
			week_key = f"{week_info['year']}-W{week_info['week_number']:02d}"
			if week_key not in seen_week_keys:
				start = week_info["week_start_date"]   # "2026-04-20"
				end   = week_info["week_end_date"]     # "2026-04-26"
				# Format dates as "20 Apr"
				from datetime import datetime as _dt
				start_fmt = _dt.strptime(start, "%Y-%m-%d").strftime("%-d %b") if hasattr(_dt, 'strptime') else start
				end_fmt   = _dt.strptime(end,   "%Y-%m-%d").strftime("%-d %b") if hasattr(_dt, 'strptime') else end
				label = f"Week {week_info['week_number']} ({start_fmt} - {end_fmt})"
				seen_week_keys[week_key] = {
					"label": label,
					"week_key": week_key,
					"week_number": week_info["week_number"],
					"year": week_info["year"],
					"week_start_date": start,
					"week_end_date": end
				}
				week_options.append(seen_week_keys[week_key])

		# Sort descending (most recent first)
		week_options.sort(key=lambda x: x["week_key"], reverse=True)

		return {"success": True, "weeks": week_options}

	except Exception as e:
		frappe.log_error(f"Error fetching available weeks: {str(e)}", "Rider Earnings - Available Weeks")
		return {"success": False, "message": str(e), "weeks": []}


@frappe.whitelist()
def get_earnings_delivery_details(earnings_name):
	"""
	Get delivery details for a Rider Earnings record
	Convenience function that takes earnings_name instead of rider_id
	
	Args:
		earnings_name: Name of the Rider Earnings document
	
	Returns:
		Same as get_rider_delivery_details()
	
	Usage:
		When user clicks on a Rider Earnings record, call this with the document name
		API: /api/method/sindhiapp.sindhiapp.doctype.rider_earnings.rider_earnings.get_earnings_delivery_details?earnings_name=RDR-RIDER001-2026-04
	"""
	try:
		# Get the rider_id from earnings document
		rider_id = frappe.db.get_value("Rider Earnings", earnings_name, "rider_id")
		
		if not rider_id:
			return {
				"success": False,
				"message": f"Rider Earnings record {earnings_name} not found"
			}
		
		# Call the main function
		return get_rider_delivery_details(rider_id)
		
	except Exception as e:
		frappe.log_error(f"Error fetching earnings delivery details: {str(e)}", "Earnings Delivery Details Error")
		return {
			"success": False,
			"message": f"Error: {str(e)}"
		}


@frappe.whitelist()
def get_rider_week_earnings_summary(rider_id, week_start=None, week_end=None):
	"""
	Return all earnings-field values for a specific payout week (or all-time if no week given).
	Used by the admin Rider Earnings form to update every visible field when the Week Filter
	select field is changed.
	"""
	try:
		if not rider_id:
			return {"success": False, "message": "rider_id is required"}

		from sindhiapp.rider.payout_api import _compute_live_week_earnings

		if week_start and week_end:
			live = _compute_live_week_earnings(rider_id, week_start, week_end)
		else:
			all_time_end   = frappe.utils.today()
			live = _compute_live_week_earnings(rider_id, "2000-01-01", all_time_end)

		bd = live["payment_breakdown"]

		fixed_amount      = flt(bd.get("fixed_amount"), 2)
		distance_earnings = flt(bd["distance_earnings"]["earning"], 2)
		incentives        = flt(bd["delivery_incentive_progress"]["total_incentive"], 2)
		ontime_bonus      = flt(bd["ontime_bonus"]["total_bonus"], 2)
		shift_bonus       = flt(bd["shift_bonus"]["total_bonus"], 2)
		rating_bonus      = flt(bd["rating_bonus"]["total_bonus"], 2)
		refer_earn        = flt(bd.get("referral_incentive"), 2)
		deductions        = flt(bd["deductions"]["total_deductions"], 2)
		total_earnings    = flt(bd.get("total_earnings"), 2)
		net_payable       = flt(bd.get("net_payout"), 2)
		total_deliveries  = int(live.get("total_deliveries") or 0)

		# today_deliveries field = today's distance-based earnings
		today = frappe.utils.getdate()
		today_data = frappe.db.sql("""
			SELECT COALESCE(SUM(actual_forward_distance), 0) AS km
			FROM `tabDelivery_History`
			WHERE rider_id = %(rid)s
			  AND status = 'Delivered'
			  AND DATE(COALESCE(completed_at, created_at)) = %(today)s
		""", {"rid": rider_id, "today": today}, as_dict=True)
		today_km = flt(today_data[0]["km"] if today_data else 0, 2)
		pay_settings = frappe.db.get_value("Rider Pay Settings", {"is_active": 1}, "base_pay_per_km")
		base_pay_per_km = flt(pay_settings, 2) if pay_settings else 5.0
		today_earnings = flt(today_km * base_pay_per_km, 2)

		return {
			"success": True,
			"data": {
				"fixed_amount":         fixed_amount,
				"incentives":           incentives,
				"distance_earnings":    distance_earnings,
				"ontime_bonus":         ontime_bonus,
				"shift_bonus":          shift_bonus,
				"rating_bonus":         rating_bonus,
				"refer_earn":           refer_earn,
				"deductions":           deductions,
				"total_deliveries":     total_deliveries,
				"today_deliveries":     today_earnings,
				"this_week_deliveries": distance_earnings,
				"total_earnings":       total_earnings,
				"net_payable":          net_payable
			}
		}

	except Exception as e:
		frappe.log_error(f"Error fetching week earnings summary: {str(e)}", "Rider Week Earnings Summary")
		return {"success": False, "message": f"Error: {str(e)}"}

@frappe.whitelist()
def debug_rider_deliveries(rider_id=None, earnings_name=None):
	"""
	Debug function to check delivery count mismatch
	Shows exact rider_id values and delivery records
	
	Usage:
		/api/method/sindhiapp.sindhiapp.doctype.rider_earnings.rider_earnings.debug_rider_deliveries?rider_id=RIDER-001
	"""
	try:
		# Get rider_id from earnings if provided
		if earnings_name:
			rider_id = frappe.db.get_value("Rider Earnings", earnings_name, "rider_id")
		
		if not rider_id:
			return {
				"success": False,
				"message": "Please provide rider_id or earnings_name"
			}
		
		# Check what deliveries exist for this rider_id
		deliveries = frappe.db.sql("""
			SELECT 
				name,
				rider_id,
				status,
				distance_km,
				created_at,
				completed_at,
				LENGTH(rider_id) as rider_id_length,
				HEX(rider_id) as rider_id_hex
			FROM `tabDelivery_History`
			WHERE rider_id = %s
		""", (rider_id,), as_dict=True)
		
		# Check ALL deliveries with similar rider_id (case insensitive, trimmed)
		all_similar = frappe.db.sql("""
			SELECT 
				name,
				rider_id,
				status,
				distance_km,
				TRIM(rider_id) as trimmed_rider_id,
				LENGTH(rider_id) as length,
				LENGTH(TRIM(rider_id)) as trimmed_length
			FROM `tabDelivery_History`
			WHERE TRIM(UPPER(rider_id)) = TRIM(UPPER(%s))
		""", (rider_id,), as_dict=True)
		
		# Count by status
		status_count = frappe.db.sql("""
			SELECT 
				status,
				COUNT(*) as count
			FROM `tabDelivery_History`
			WHERE rider_id = %s
			GROUP BY status
		""", (rider_id,), as_dict=True)
		
		# Get all unique rider_id values in table (to see format)
		all_rider_ids = frappe.db.sql("""
			SELECT DISTINCT rider_id
			FROM `tabDelivery_History`
			LIMIT 20
		""", as_dict=True)
		
		# Check Rider Earnings calculation
		earnings_data = frappe.db.sql("""
			SELECT 
				name,
				rider_id,
				total_deliveries,
				distance_earnings,
				today_deliveries,
				this_week_deliveries
			FROM `tabRider Earnings`
			WHERE rider_id = %s
		""", (rider_id,), as_dict=True)
		
		return {
			"success": True,
			"data": {
				"searching_for_rider_id": rider_id,
				"rider_id_length": len(rider_id),
				"exact_match_deliveries": deliveries,
				"exact_match_count": len(deliveries),
				"similar_deliveries": all_similar,
				"similar_count": len(all_similar),
				"status_breakdown": status_count,
				"sample_rider_ids_in_table": all_rider_ids,
				"earnings_records": earnings_data
			}
		}
		
	except Exception as e:
		frappe.log_error(f"Debug error: {str(e)}", "Debug Rider Deliveries Error")
		return {
			"success": False,
			"message": f"Error: {str(e)}"
		}


@frappe.whitelist()
def check_delivery_table_structure():
	"""
	Check the actual structure of tabDelivery_History table
	Useful to verify column names match what we're using in queries
	"""
	try:
		# Get table structure
		columns = frappe.db.sql("""
			DESCRIBE `tabDelivery_History`
		""", as_dict=True)
		
		# Get sample records
		sample_data = frappe.db.sql("""
			SELECT * FROM `tabDelivery_History`
			LIMIT 5
		""", as_dict=True)
		
		# Count total records
		total_count = frappe.db.sql("""
			SELECT COUNT(*) as count FROM `tabDelivery_History`
		""", as_dict=True)[0].count
		
		# Count by status
		status_counts = frappe.db.sql("""
			SELECT status, COUNT(*) as count
			FROM `tabDelivery_History`
			GROUP BY status
		""", as_dict=True)
		
		# Get distinct rider_id values
		rider_ids = frappe.db.sql("""
			SELECT DISTINCT rider_id, COUNT(*) as delivery_count
			FROM `tabDelivery_History`
			GROUP BY rider_id
		""", as_dict=True)
		
		return {
			"success": True,
			"data": {
				"table_columns": columns,
				"total_records": total_count,
				"status_breakdown": status_counts,
				"riders_with_deliveries": rider_ids,
				"sample_records": sample_data
			}
		}
		
	except Exception as e:
		return {
			"success": False,
			"message": f"Error: {str(e)}"
		}


@frappe.whitelist()
def recalculate_rider_earnings(rider_id):
	"""
	Force recalculate earnings for a specific rider
	Fetches latest data from tabDelivery_History and updates Rider Earnings
	
	Usage:
		POST /api/method/sindhiapp.sindhiapp.doctype.rider_earnings.rider_earnings.recalculate_rider_earnings
		Body: {"rider_id": "RIDER-260415-0001"}
	
	Or in bench console:
		from sindhiapp.sindhiapp.doctype.rider_earnings.rider_earnings import recalculate_rider_earnings
		result = recalculate_rider_earnings('RIDER-260415-0001')
		print(result)
	"""
	try:
		# Find the Rider Earnings record for this rider
		earnings_name = frappe.db.get_value("Rider Earnings", {"rider_id": rider_id}, "name")
		
		if not earnings_name:
			return {
				"success": False,
				"message": f"No Rider Earnings record found for {rider_id}. Create one first."
			}
		
		# Get the document
		doc = frappe.get_doc("Rider Earnings", earnings_name)
		
		# Force recalculate by calling the calculation methods
		doc.fetch_fixed_amount_from_settings()
		doc.calculate_deliveries_and_distance()
		doc.calculate_today_and_week_earnings()
		doc.calculate_total_earnings()
		
		# Save the document
		doc.save(ignore_permissions=True)
		frappe.db.commit()
		
		# Get fresh delivery data to confirm
		delivery_check = frappe.db.sql("""
			SELECT 
				COUNT(*) as count,
				SUM(distance_km) as total_distance,
				GROUP_CONCAT(name SEPARATOR ', ') as delivery_ids
			FROM `tabDelivery_History`
			WHERE rider_id = %s 
			AND status = 'Delivered'
		""", (rider_id,), as_dict=True)
		
		return {
			"success": True,
			"message": f"Successfully recalculated earnings for {rider_id}",
			"data": {
				"rider_id": rider_id,
				"earnings_name": earnings_name,
				"total_deliveries": doc.total_deliveries,
				"distance_earnings": doc.distance_earnings,
				"today_deliveries": doc.today_deliveries,
				"this_week_deliveries": doc.this_week_deliveries,
				"total_earnings": doc.total_earnings,
				"database_check": {
					"delivered_count": delivery_check[0].count if delivery_check else 0,
					"total_distance_km": delivery_check[0].total_distance if delivery_check else 0,
					"delivery_ids": delivery_check[0].delivery_ids if delivery_check else ""
				}
			}
		}
		
	except Exception as e:
		frappe.log_error(f"Error recalculating earnings: {str(e)}", "Recalculate Rider Earnings Error")
		return {
			"success": False,
			"message": f"Error: {str(e)}"
		}


@frappe.whitelist()
def recalculate_all_riders():
	"""
	Recalculate earnings for ALL riders
	Useful after adding bulk deliveries or fixing data issues
	
	Usage:
		POST /api/method/sindhiapp.sindhiapp.doctype.rider_earnings.rider_earnings.recalculate_all_riders
	"""
	try:
		# Get all Rider Earnings records
		all_earnings = frappe.get_all("Rider Earnings", fields=["name", "rider_id"])
		
		results = []
		success_count = 0
		error_count = 0
		
		for earning in all_earnings:
			try:
				result = recalculate_rider_earnings(earning.rider_id)
				if result.get("success"):
					success_count += 1
					results.append({
						"rider_id": earning.rider_id,
						"status": "success",
						"deliveries": result["data"]["total_deliveries"]
					})
				else:
					error_count += 1
					results.append({
						"rider_id": earning.rider_id,
						"status": "error",
						"message": result.get("message")
					})
			except Exception as e:
				error_count += 1
				results.append({
					"rider_id": earning.rider_id,
					"status": "error",
					"message": str(e)
				})
		
		return {
			"success": True,
			"message": f"Recalculated {success_count} riders successfully, {error_count} errors",
			"data": {
				"total_processed": len(all_earnings),
				"success_count": success_count,
				"error_count": error_count,
				"results": results
			}
		}
		
	except Exception as e:
		return {
			"success": False,
			"message": f"Error: {str(e)}"
		}


@frappe.whitelist()
def get_payout_weeks_for_listview(count=20):
	"""
	Returns current week number and a list of recent weeks for the list view
	week filter dropdown. Uses Payout Schedule Settings for week detection —
	same logic used everywhere else (delivery history, payout creation).
	"""
	try:
		from sindhiapp.sindhiapp.utils.payout_week_calculator import (
			get_payout_week_for_datetime,
			_load_schedule_settings,
		)
		from datetime import datetime as _dt, timedelta as _td

		now = _dt.now()
		try:
			schedule_settings = _load_schedule_settings()
		except Exception:
			schedule_settings = None

		seen_keys = set()
		weeks = []

		for i in range(int(count)):
			probe = now - _td(weeks=i)
			winfo = get_payout_week_for_datetime(probe, schedule_settings)
			key = f"{winfo['year']}-W{winfo['week_number']:02d}"
			if key in seen_keys:
				continue
			seen_keys.add(key)

			start = winfo["week_start_date"]
			end   = winfo["week_end_date"]
			wno   = winfo["week_number"]
			yr    = winfo["year"]

			try:
				start_fmt = _dt.strptime(start, "%Y-%m-%d").strftime("%-d %b")
				end_fmt   = _dt.strptime(end,   "%Y-%m-%d").strftime("%-d %b")
			except Exception:
				start_fmt = start
				end_fmt   = end

			label = (
				f"Week {wno} ({yr}) — Current ({start_fmt} to {end_fmt})"
				if i == 0 else
				f"Week {wno} ({yr}) — {start_fmt} to {end_fmt}"
			)

			weeks.append({
				"week_no":          wno,
				"year":             yr,
				"week_start_date":  start,
				"week_end_date":    end,
				"label":            label,
				"key":              key,
			})

		current = weeks[0] if weeks else {}

		return {
			"success":            True,
			"current_week_no":    current.get("week_no"),
			"current_year":       current.get("year"),
			"current_week_start": current.get("week_start_date"),
			"current_week_end":   current.get("week_end_date"),
			"weeks":              weeks,
		}

	except Exception as e:
		frappe.log_error(str(e), "get_payout_weeks_for_listview")
		return {"success": False, "message": str(e), "weeks": []}
