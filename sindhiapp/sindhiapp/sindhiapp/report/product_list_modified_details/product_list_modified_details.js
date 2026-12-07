// Copyright (c) 2023, Akshat Sharma and contributors
// For license information, please see license.txt
/* eslint-disable */

frappe.query_reports["Product List Modified Details"] = {
	"filters": [
		{
			"fieldname":"from_date",
			"label": __("From Date"),
			"fieldtype": "Date",
			"width": "60px"
		},
		{
			"fieldname":"to_date",
			"label": __("To Date"),
			"fieldtype": "Date",
			// "default":frappe.datetime.get_today(),
			"width": "60px"
		},
		{
			"fieldname":"user",
			"label": __("User"),
			"fieldtype": "Select",
			"options": ["","sumit@maaapp.com","Vrindatayal6@gmail.com","systemmanager@demo10.vcto.in", "Khushboo@maaapp.com","ashish2410kumarka@gmail.com","sharmasrishti1298@gmail.com"],
		},
	
	],
};
