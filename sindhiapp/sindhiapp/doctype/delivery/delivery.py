# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class Delivery(Document):
	"""
	Delivery Document Type

	Tracks delivery details when a rider marks an order as "Pickup".
	Contains delivery information including:
	- Delivery code (auto-generated unique ID)
	- Order, Rider, and Customer references
	- Pickup and delivery locations
	- Distance and estimated time (from Google Maps)
	- Address details (copied from Order)
	- Order value and payment status
	- Delivery status tracking
	"""
	pass
