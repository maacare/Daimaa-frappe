// Copyright (c) 2022, Akshat Sharma and contributors
// For license information, please see license.txt
/* eslint-disable */

frappe.query_reports["Stock reports product-wise, category-wise & brand-wise"] = {
	"filters": [
		{
			"fieldname": "filter",
			"label":__("Select Filter"),
			"fieldtype": "Select",
			"options": ["","Product", "Brands","Category"]
		},
	]
};
