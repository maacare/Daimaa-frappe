// Copyright (c) 2023, Akshat Sharma and contributors
// For license information, please see license.txt
/* eslint-disable */

frappe.query_reports["Medicine Orders"] = {
	"filters": [
		{
			"fieldname":"to_date",
			"label": __("To Date"),
			"fieldtype": "Date",
			// "default":frappe.datetime.get_today(),
			"width": "60px"
		},
		{
			"fieldname": "all_approved",
			"label": __("All Approved"),
			"fieldtype": "Button"
			
		}
	
	],
};