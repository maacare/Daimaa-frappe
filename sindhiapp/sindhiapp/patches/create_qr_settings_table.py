import frappe


def execute():
	# QR Settings is a Single DocType - syncs into tabSingles
	frappe.reload_doc("Sindhiapp", "doctype", "qr_settings", force=True)

	# Rider QR Codes is a regular DocType - creates tabRider QR Codes table
	frappe.reload_doc("Sindhiapp", "doctype", "rider_qr_codes", force=True)

	frappe.db.commit()
