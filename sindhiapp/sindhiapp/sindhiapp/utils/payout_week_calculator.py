# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

"""
Payout Week Calculation Utilities
Maps datetime records to payout weeks based on schedule settings
"""

import frappe
from datetime import datetime, timedelta
from frappe.utils import getdate, get_datetime


# Weekday mapping
WEEKDAY_MAP = {
	'Monday': 0, 'Tuesday': 1, 'Wednesday': 2, 'Thursday': 3,
	'Friday': 4, 'Saturday': 5, 'Sunday': 6
}


def _load_schedule_settings():
	"""
	Always read week_start_day and week_end_day from tabPayout Schedule Settings.
	Raises frappe.ValidationError if the record is not configured.
	"""
	row = frappe.db.get_value(
		'Payout Schedule Settings',
		filters={},
		fieldname=['week_start_day', 'week_end_day'],
		as_dict=True
	)
	if not row:
		frappe.throw('Payout Schedule Settings not configured. Please set Week Start Day and Week End Day.')
	if not row.get('week_start_day') or not row.get('week_end_day'):
		frappe.throw('Payout Schedule Settings is missing Week Start Day or Week End Day.')
	return row


def get_payout_week_for_datetime(dt, schedule_settings=None):
	"""
	Calculate which payout week a datetime belongs to
	
	Args:
		dt: datetime string or object (e.g., '2026-04-22 15:04:22.621114')
		schedule_settings: dict with week_start_day, week_end_day (optional, fetches if not provided)
	
	Returns:
		dict: {
			'week_number': int (e.g., 17 for week 17 of year),
			'week_start_date': date,
			'week_end_date': date,
			'period': str (e.g., 'Week 17 - 2026'),
			'year': int
		}
	"""
	# Convert to datetime object
	if isinstance(dt, str):
		dt = get_datetime(dt)
	
	# Get schedule settings — always from tabPayout Schedule Settings
	if not schedule_settings:
		schedule_settings = _load_schedule_settings()

	week_start_day = schedule_settings['week_start_day']
	week_start_weekday = WEEKDAY_MAP[week_start_day]
	week_end_day = schedule_settings['week_end_day']
	week_end_weekday = WEEKDAY_MAP[week_end_day]
	week_length = (week_end_weekday - week_start_weekday) % 7  # e.g. Mon->Fri = 4, Mon->Sun = 6
	
	# Find the start of the payout week containing this datetime
	dt_date = dt.date() if isinstance(dt, datetime) else getdate(dt)
	current_weekday = dt_date.weekday()
	
	# Calculate days to subtract to get to week start
	if current_weekday >= week_start_weekday:
		days_to_subtract = current_weekday - week_start_weekday
	else:
		days_to_subtract = 7 - (week_start_weekday - current_weekday)
	
	week_start_date = dt_date - timedelta(days=days_to_subtract)
	week_end_date = week_start_date + timedelta(days=week_length)
	
	# Calculate week number (CUSTOM numbering, NOT ISO week)
	# Week 1 starts on the first occurrence of week_start_day in the year
	year = week_start_date.year
	jan_1 = datetime(year, 1, 1).date()
	jan_1_weekday = jan_1.weekday()
	
	# Find first occurrence of week_start_day in the year
	if jan_1_weekday <= week_start_weekday:
		first_week_start = jan_1 + timedelta(days=(week_start_weekday - jan_1_weekday))
	else:
		first_week_start = jan_1 + timedelta(days=(7 - jan_1_weekday + week_start_weekday))
	
	# Calculate week number by counting weeks from first_week_start
	days_from_first_week = (week_start_date - first_week_start).days
	week_number = (days_from_first_week // 7) + 1
	
	# Format period string
	period = f"Week {week_number} - {year}"
	
	return {
		'week_number': week_number,
		'week_start_date': str(week_start_date),
		'week_end_date': str(week_end_date),
		'period': period,
		'year': year,
		'month': week_start_date.strftime('%B')
	}


def get_week_boundaries(week_number, year, schedule_settings=None):
	"""
	Get start and end dates for a specific week number
	
	Args:
		week_number: int (ISO week number)
		year: int
		schedule_settings: dict with week_start_day (optional)
	
	Returns:
		dict: {
			'week_start_date': date,
			'week_end_date': date
		}
	"""
	# Get schedule settings — always from tabPayout Schedule Settings
	if not schedule_settings:
		schedule_settings = _load_schedule_settings()

	week_start_day = schedule_settings['week_start_day']
	week_start_weekday = WEEKDAY_MAP[week_start_day]

	# Get first day of the year
	jan_1 = datetime(year, 1, 1).date()
	jan_1_weekday = jan_1.weekday()
	
	# Find first occurrence of week_start_day in the year
	if jan_1_weekday <= week_start_weekday:
		first_week_start = jan_1 + timedelta(days=(week_start_weekday - jan_1_weekday))
	else:
		first_week_start = jan_1 + timedelta(days=(7 - jan_1_weekday + week_start_weekday))
	
	# Compute week length from settings
	week_end_day = schedule_settings['week_end_day']
	week_end_weekday = WEEKDAY_MAP[week_end_day]
	week_length = (week_end_weekday - week_start_weekday) % 7  # e.g. Mon->Fri = 4
	
	# Calculate the target week start
	week_start_date = first_week_start + timedelta(weeks=(week_number - 1))
	week_end_date = week_start_date + timedelta(days=week_length)
	
	return {
		'week_start_date': str(week_start_date),
		'week_end_date': str(week_end_date)
	}


@frappe.whitelist()
def get_current_payout_week():
	"""
	Get the current payout week information
	
	Returns:
		dict: Current week info
	"""
	return get_payout_week_for_datetime(datetime.now())


@frappe.whitelist()
def get_deliveries_for_payout_week(rider_id, week_number, year):
	"""
	Get all deliveries for a rider in a specific payout week
	
	Args:
		rider_id: Rider ID
		week_number: int (ISO week number)
		year: int
	
	Returns:
		dict: Deliveries with earnings and summary
	"""
	# Get week boundaries
	week_info = get_week_boundaries(int(week_number), int(year))
	week_start = week_info['week_start_date']
	week_end = week_info['week_end_date']
	
	# Get base pay per km from settings
	pay_settings = frappe.db.get_value(
		"Rider Pay Settings",
		{"is_active": 1},
		["base_pay_per_km", "fixed_weekly_pay"],
		as_dict=True
	)
	base_pay_per_km = pay_settings.get('base_pay_per_km', 4) if pay_settings else 4
	fixed_weekly_pay = pay_settings.get('fixed_weekly_pay', 2250) if pay_settings else 2250
	
	# Query deliveries — use actual GPS-tracked forward distance, fall back to estimated distance_km
	deliveries = frappe.db.sql("""
		SELECT 
			name as delivery_id,
			order_id,
			pickup_location,
			delivery_location,
			IFNULL(actual_forward_distance, 0) as distance_km,
			actual_forward_time,
			COALESCE(completed_at, created_at) as delivery_datetime,
			is_ontime,
			(IFNULL(actual_forward_distance, 0) * %(base_pay_per_km)s) as km_earning
		FROM `tabDelivery_History`
		WHERE rider_id = %(rider_id)s
			AND status = 'Delivered'
			AND DATE(COALESCE(completed_at, created_at)) BETWEEN %(week_start)s AND %(week_end)s
		ORDER BY COALESCE(completed_at, created_at) DESC
	""", {
		'rider_id': rider_id,
		'week_start': week_start,
		'week_end': week_end,
		'base_pay_per_km': base_pay_per_km
	}, as_dict=True)
	
	# Calculate summary using effective distance (actual GPS or fallback estimated)
	total_deliveries = len(deliveries)
	total_distance = sum(d.distance_km or 0 for d in deliveries)
	total_km_earning = sum(d.km_earning or 0 for d in deliveries)
	ontime_deliveries = sum(1 for d in deliveries if d.is_ontime)
	
	return {
		'success': True,
		'week_info': {
			'week_number': week_number,
			'year': year,
			'week_start_date': week_start,
			'week_end_date': week_end,
			'period': f"Week {week_number} - {year}"
		},
		'deliveries': deliveries,
		'summary': {
			'total_deliveries': total_deliveries,
			'total_distance_km': round(total_distance, 2),
			'total_km_earning': round(total_km_earning, 2),
			'ontime_deliveries': ontime_deliveries,
			'fixed_weekly_pay': fixed_weekly_pay,
			'base_pay_per_km': base_pay_per_km
		}
	}


@frappe.whitelist()
def map_deliveries_to_weeks(rider_id, from_date, to_date):
	"""
	Map all deliveries for a rider to their respective payout weeks
	
	Args:
		rider_id: Rider ID
		from_date: Start date
		to_date: End date
	
	Returns:
		dict: Grouped by week number
	"""
	# Get all deliveries in date range
	deliveries = frappe.db.sql("""
		SELECT 
			name as delivery_id,
			order_id,
			distance_km,
			COALESCE(completed_at, created_at) as delivery_datetime,
			is_ontime
		FROM `tabDelivery_History`
		WHERE rider_id = %(rider_id)s
			AND status = 'Completed'
			AND DATE(COALESCE(completed_at, created_at)) BETWEEN %(from_date)s AND %(to_date)s
		ORDER BY COALESCE(completed_at, created_at) ASC
	""", {
		'rider_id': rider_id,
		'from_date': from_date,
		'to_date': to_date
	}, as_dict=True)
	
	# Get base pay per km
	pay_settings = frappe.db.get_value(
		"Rider Pay Settings",
		{"is_active": 1},
		["base_pay_per_km"],
		as_dict=True
	)
	base_pay_per_km = pay_settings.get('base_pay_per_km', 4) if pay_settings else 4
	
	# Group by week
	weeks = {}
	for delivery in deliveries:
		week_info = get_payout_week_for_datetime(delivery.delivery_datetime)
		week_key = f"{week_info['year']}-W{week_info['week_number']:02d}"
		
		if week_key not in weeks:
			weeks[week_key] = {
				'week_number': week_info['week_number'],
				'year': week_info['year'],
				'period': week_info['period'],
				'week_start_date': week_info['week_start_date'],
				'week_end_date': week_info['week_end_date'],
				'deliveries': [],
				'total_deliveries': 0,
				'total_distance_km': 0,
				'total_km_earning': 0,
				'ontime_deliveries': 0
			}
		
		km_earning = (delivery.distance_km or 0) * base_pay_per_km
		delivery['km_earning'] = km_earning
		
		weeks[week_key]['deliveries'].append(delivery)
		weeks[week_key]['total_deliveries'] += 1
		weeks[week_key]['total_distance_km'] += delivery.distance_km or 0
		weeks[week_key]['total_km_earning'] += km_earning
		if delivery.is_ontime:
			weeks[week_key]['ontime_deliveries'] += 1
	
	# Round values
	for week_key in weeks:
		weeks[week_key]['total_distance_km'] = round(weeks[week_key]['total_distance_km'], 2)
		weeks[week_key]['total_km_earning'] = round(weeks[week_key]['total_km_earning'], 2)
	
	return {
		'success': True,
		'rider_id': rider_id,
		'date_range': {
			'from_date': from_date,
			'to_date': to_date
		},
		'weeks': weeks,
		'total_weeks': len(weeks),
		'base_pay_per_km': base_pay_per_km
	}
