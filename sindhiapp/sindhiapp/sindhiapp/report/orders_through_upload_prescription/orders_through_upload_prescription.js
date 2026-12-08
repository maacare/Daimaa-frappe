// Copyright (c) 2022, Akshat Sharma and contributors
// For license information, please see license.txt
/* eslint-disable */

frappe.query_reports["Orders through Upload Prescription"] = {
	"filters": [
		{
			"fieldname": "filter",
			"label":__("Select Filter"),
			"fieldtype": "Select",
			"options": ["Order Placed","Order In Process","Delivered"]
		},
		// {
		// 	"fieldname": "order_id",
		// 	"label": __("Order ID"),
		// 	"fieldtype": "Link",
		// 	"options": "Order",
		// }
	]
};
