# Copyright (c) 2022, Akshat Sharma and contributors
# For license information, please see license.txt
from __future__ import unicode_literals
import frappe
from frappe import utils
from frappe import _
from datetime import date
from datetime import datetime, timedelta


def execute(filters=None):
	columns, data = [], []
	columns = get_columns(filters)
	data = get_data(filters)
	return columns, data
def get_columns(filters):
	columns = [
	{"label": _("Order ID"), "fieldname": "order_id","width": 175},
	{"label": _("Payment Status"), "fieldname": "payment_status","width": 175},
	{"label": _("Customer ID"), "fieldname": "customer_id","width": 175},				
	{"label": _("Customer Name"), "fieldname": "customer_name","width": 175},
	{"label": _("Amount Payable"), "fieldname": "amount_payable","width": 175},
	{"label": _("Payment Mode"), "fieldname": "payment_mode","width": 175},
	{"label": _("Order Date"), "fieldname": "order_date","width": 162},
	]
	return columns
def get_data(filters):	
	data = []
	payment = filters.get('payment_status')
	if payment == "Payment Done":
		order = frappe.get_all("Order",fields={"*"})
		for i in order:
			order_doc= frappe.get_doc("Order",i.name)
			if order_doc.payment_mode == "Cash On Delivery":
				if order_doc.workflow_state == "Delivered":
					report_data = {
						'order_id':(i['name']),
						'payment_status':"Payment Done",
						'customer_id':(i['customer_id']),
						'customer_name':(i['customer_name']),
						'amount_payable':(i['total_amount_payable']),
						'payment_mode':(i['payment_mode']),
						'order_date':(i['order_date']),
					}
					data.append(report_data)
			elif order_doc.payment_mode == "Razorpay":
				if order_doc.workflow_state != "Payment Pending":
					report_data = {
						'order_id':(i['name']),
						'payment_status':"Payment Done",
						'customer_id':(i['customer_id']),
						'customer_name':(i['customer_name']),
						'amount_payable':(i['total_amount_payable']),
						'payment_mode':(i['payment_mode']),
						'order_date':(i['order_date']),
					}
					data.append(report_data)
	elif payment == "Payment Pending":
		order = frappe.get_all("Order",fields={"*"})
		for i in order:
			order_doc= frappe.get_doc("Order",i.name)
			if order_doc.payment_mode == "Cash On Delivery":
				if order_doc.workflow_state != "Delivered":
					report_data = {
						'order_id':(i['name']),
						'payment_status':"Payment pending",
						'customer_id':(i['customer_id']),
						'customer_name':(i['customer_name']),
						'amount_payable':(i['total_amount_payable']),
						'payment_mode':(i['payment_mode']),
						'order_date':(i['order_date']),
					}
					data.append(report_data)
			elif order_doc.payment_mode == "Razorpay":
				if order_doc.workflow_state == "Payment Pending":
					report_data = {
						'order_id':(i['name']),
						'payment_status':"Payment Pending",
						'customer_id':(i['customer_id']),
						'customer_name':(i['customer_name']),
						'amount_payable':(i['total_amount_payable']),
						'payment_mode':(i['payment_mode']),
						'order_date':(i['order_date']),
					}
					data.append(report_data)
					
	return data