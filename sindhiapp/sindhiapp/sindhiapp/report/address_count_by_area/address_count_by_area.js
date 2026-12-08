// Copyright (c) 2023, Akshat Sharma and contributors
// For license information, please see license.txt
/* eslint-disable */

frappe.query_reports["Address Count BY AREA"] = {
	"filters": [

	],
	onload: async function (report) {
		frappe.view_all = function (colony) {
			frappe.set_route('query-report', 'Customer Details Acc to Address',
			{filter: colony});
		}
	},
};
