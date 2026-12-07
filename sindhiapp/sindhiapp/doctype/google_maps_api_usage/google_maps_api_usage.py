# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class GoogleMapsAPIUsage(Document):
	"""
	Log for Google Maps API usage and cost tracking.
	Used to monitor API calls from Redis/DB cache vs actual Google API calls.
	"""
	pass
