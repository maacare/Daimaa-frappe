# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from datetime import timedelta


class PayoutScheduleSettings(Document):
	"""
	Payout Schedule Settings
	Stores global payout schedule configuration for all riders
	"""
	pass


def _format_time_value(value):
	"""Normalize DB/Frappe time values to HH:MM:SS strings for API consumers."""
	if value in (None, ""):
		return None

	if isinstance(value, timedelta):
		total_seconds = int(value.total_seconds())
		hours = (total_seconds // 3600) % 24
		minutes = (total_seconds % 3600) // 60
		seconds = total_seconds % 60
		return f"{hours:02d}:{minutes:02d}:{seconds:02d}"

	if hasattr(value, "strftime"):
		return value.strftime("%H:%M:%S")

	value_str = str(value).strip()
	if not value_str:
		return None

	if "." in value_str:
		value_str = value_str.split(".", 1)[0]

	parts = value_str.split(":")
	if len(parts) == 2:
		hour, minute = parts
		second = "00"
	elif len(parts) >= 3:
		hour, minute, second = parts[:3]
	else:
		return value_str

	return f"{hour.zfill(2)}:{minute.zfill(2)}:{second.zfill(2)}"


@frappe.whitelist()
def get_payout_schedule_settings():
	"""
	Get current payout schedule settings
	Returns the first/latest settings record
	
	Returns:
		dict: Schedule settings
	"""
	try:
		# Get the latest settings record
		settings_list = frappe.get_all("Payout Schedule Settings", 
									   fields=["name"], 
									   order_by="creation desc", 
									   limit=1)
		
		if not settings_list:
			# Create default settings if doesn't exist
			doc = frappe.get_doc({
				"doctype": "Payout Schedule Settings",
				"week_start_day": "Monday",
				"week_end_day": "Sunday",
				"payout_start_time": "00:00:00",
				"payout_end_time": "23:59:59",
				"auto_process_enabled": 0
			})
			doc.insert(ignore_permissions=True)
			frappe.db.commit()
			settings_name = doc.name
		else:
			settings_name = settings_list[0].name
		
		settings = frappe.get_doc("Payout Schedule Settings", settings_name)
		
		return {
			"success": True,
			"data": {
				"week_start_day": settings.week_start_day,
				"week_end_day": settings.week_end_day,
				"payout_start_time": _format_time_value(settings.payout_start_time),
				"payout_end_time": _format_time_value(settings.payout_end_time),
				"processing_month": settings.processing_month,
				"auto_process_enabled": settings.auto_process_enabled,
				"last_processed_date": settings.last_processed_date,
				"next_processing_date": settings.next_processing_date
			}
		}
	except Exception as e:
		frappe.log_error(f"Error fetching payout schedule settings: {str(e)}", "Payout Schedule Settings Error")
		return {
			"success": False,
			"message": str(e)
		}


@frappe.whitelist()
def save_payout_schedule_settings(week_start_day, week_end_day, payout_start_time, payout_end_time, processing_month=None, auto_process_enabled=0):
	"""
	Save payout schedule settings
	Updates the latest settings record or creates a new one
	
	Args:
		week_start_day: Start day of payout week
		week_end_day: End day of payout week
		payout_start_time: Start time
		payout_end_time: End time
		processing_month: Month for processing
		auto_process_enabled: Enable auto processing
	
	Returns:
		dict: Success message
	"""
	try:
		# Get the latest settings record
		settings_list = frappe.get_all("Payout Schedule Settings", 
									   fields=["name"], 
									   order_by="creation desc", 
									   limit=1)
		
		if not settings_list:
			# Create new settings
			doc = frappe.get_doc({
				"doctype": "Payout Schedule Settings"
			})
			doc.insert(ignore_permissions=True)
		else:
			# Update existing settings
			doc = frappe.get_doc("Payout Schedule Settings", settings_list[0].name)
		
		# Update settings
		doc.week_start_day = week_start_day
		doc.week_end_day = week_end_day
		doc.payout_start_time = payout_start_time
		doc.payout_end_time = payout_end_time
		
		if processing_month:
			doc.processing_month = processing_month
		
		doc.auto_process_enabled = int(auto_process_enabled)
		
		doc.save(ignore_permissions=True)
		frappe.db.commit()
		
		return {
			"success": True,
			"message": "Payout schedule settings saved successfully"
		}
	except Exception as e:
		frappe.log_error(f"Error saving payout schedule settings: {str(e)}", "Payout Schedule Settings Save Error")
		return {
			"success": False,
			"message": str(e)
		}
