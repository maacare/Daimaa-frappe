// Copyright (c) 2025, Akshat Sharma and contributors
// For license information, please see license.txt
/* eslint-disable */

frappe.query_reports["Payment Pending and Received Report"] = {
	"filters": [
		{
			"fieldname": "from_date",
			"label":__("From Date"),
			"fieldtype": "Date",
			"default": "Today"
		},
		{
			"fieldname": "to_date",
			"label":__("To Date"),
			"fieldtype": "Date",
			"default": "Today"
		},
	]
};

function paymentreceived(order_id){
	alert("Receive Payment for " + order_id + " ?")
	frappe.db.set_value("Order", order_id, "payment_received", 1)
	.then(r => {
		$("[data-original-title='Refresh']").click()
		// Success callback
		console.log("Value updated successfully", r);
	})
	.catch(err => {
		$("[data-original-title='Refresh']").click()
		// Error callback
		console.error("Error updating value", err);
	});
}
