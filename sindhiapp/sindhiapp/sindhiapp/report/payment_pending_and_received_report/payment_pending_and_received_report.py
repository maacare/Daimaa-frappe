# Copyright (c) 2025, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe
from frappe import _



def execute(filters=None):
	columns, data = get_columns(filters), get_data(filters)
	return columns, data


def get_columns(filters):
	return [
		{"label": _("Order ID"), "fieldname": "order_id","width": 175},
		{"label": _("Payment Status"), "fieldname": "payment_status","width": 175},
		{"label": _("Customer ID"), "fieldname": "customer_id","width": 175},				
		{"label": _("Customer Name"), "fieldname": "customer_name","width": 175},
		{"label": _("Amount Pending"), "fieldname": "amount_pending","width": 175},
		{"label": _("Total"), "fieldname": "total","width": 162},
		{"label": _("Actions"), "fieldname": "action","width": 162},
	]

def get_data(filters):
	orders = frappe.get_all("Order",filters=[["order_date",">=",filters.from_date],["workflow_state","!=","Cancelled"],["order_date","<=",filters.to_date],["payment_mode","=","Cash On Delivery"]],fields=["*"],order_by="payment_received ASC")
	data = []
	total_pending = 0
	total_received = 0
	total = 0
	for order in orders:
		print(order.name, order.total_amount_payable if order.payment_received != 1 else 0)
		if order.payment_received != 1:
			total_pending = total_pending + order.total_amount_payable
		else:
			total_received = total_received + order.total_amount_payable
		total = total + order.total_amount_payable
		dict = {
			"order_id":order.name,
			"payment_status": "Received" if order.payment_received==1 else "Pending",
			"customer_id":order.customer_id,
			"customer_name":order.customer_name,
			"amount_pending": order.total_amount_payable if order.payment_received != 1 else 0,
			"total": order.total_amount_payable,
			"action": "<button type='button' onclick=paymentreceived('"+ order.name +"') class='btn btn-sm btn-warning'>Payment Received</button>"
		}
		data.append(dict)

	data.append({
		"order_id":"Total",
		"total": total,
		"amount_pending":total_pending
	})
	return data