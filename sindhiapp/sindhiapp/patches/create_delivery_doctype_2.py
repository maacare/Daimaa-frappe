# Copyright (c) 2026, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe


def execute():
	"""
	Migration: Create Delivery DocType

	This migration allows Frappe to auto-discover and create the Delivery DocType
	from the delivery.json file.

	The DocType is defined in: sindhiapp/doctype/delivery/delivery.json
	The Python module is in: sindhiapp/doctype/delivery/delivery.py
	"""

	doctype_name = "Delivery"

	# Check if DocType already exists
	if frappe.db.exists("DocType", doctype_name):
		print(f"Delivery DocType already exists, skipping patch.")
		return

	try:
		# Frappe will auto-discover the DocType from delivery.json
		frappe.reload_doc("sindhiapp", "doctype", doctype_name.lower())
		print(f"Delivery DocType created successfully.")
	except Exception as e:
		print(f"Could not auto-load Delivery DocType: {str(e)}. Will be created on next bench migrate.")
		pass


