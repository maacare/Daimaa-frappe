// Copyright (c) 2022, Akshat Sharma and contributors
// For license information, please see license.txt
/* eslint-disable */

frappe.query_reports["Payment Report Based On Orders"] = {
	"filters": [
		{
			"fieldname": "payment_status",
			"label":__("Payment Status"),
			"fieldtype": "Select",
			"options": ["","Payment Done", "Payment Pending"],
			"default": "Payment Pending"
		},
	]
};
