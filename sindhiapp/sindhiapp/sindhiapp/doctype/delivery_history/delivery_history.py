# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class Delivery_History(Document):
	"""
	Delivery_History Document Type

	Tracks delivery_history details when a rider marks an order as "Pickup".
	Contains delivery_history information including:
	- Delivery_History code (auto-generated unique ID)
	- Order, Rider, and Customer references
	- Pickup and delivery_history locations
	- Distance and estimated time (from Google Maps)
	- Address details (copied from Order)
	- Order value and payment status
	- Delivery_History status tracking
	"""
	pass
