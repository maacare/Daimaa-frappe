// Copyright (c) 2022, Akshat Sharma and contributors
// For license information, please see license.txt
/* eslint-disable */

frappe.query_reports["Customer Onboarding Report"] = {
	"filters": [
		{
			"fieldname": "from_date",
			"label":__("From Date"),
			"fieldtype": "Date",
			// "default":frappe.datetime.get_today(),
			// "default":frappe.datetime.add_months(frappe.datetime.get_today(), -1),
		},
		{
			"fieldname": "to_date",
			"label":__("To Date"),
			"fieldtype": "Date",
			// "default":frappe.datetime.get_today(),
		},
		{
			"fieldname": "order_status",
			"label":__("Order Status"),
			"fieldtype": "Select",
			"options": ["","Order Placed", "Order Not Placed"]
		},
	]
};
