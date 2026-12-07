// Copyright (c) 2024, Akshat Sharma and contributors
// For license information, please see license.txt
/* eslint-disable */

frappe.query_reports["Monthwise Other's Stats"] = {
	"filters": [
		{
			"fieldname":"fiscal_year",
			"label": __("Fiscal Year"),
			"fieldtype": "Select",
			"options":"2023-2024\n2024-2025",
			"default":"2023-2024",
			"width": "60px"
		},
	]
};
