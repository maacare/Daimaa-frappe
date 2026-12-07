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
	{"label": _("Order ID"),"fieldtype":"Link","options":"Order","fieldname":"order_id","width": 150},
	{"label": _("Order Status"), "fieldname": "order_status","width": 150},
	{"label": _("Amount Payable"), "fieldname": "amount_payable","width": 150},
	{"label": _("Payment Mode"), "fieldname": "payment_mode","width": 150},
	{"label": _("Order Date"), "fieldname": "order_date","width": 150},
	{"label": _("Customer ID"),"fieldtype":"Link","options":"Customer", "fieldname": "customer_id","width": 150},
	{"label": _("Customer Name"), "fieldname":"customer_name","width": 150},
	{"label": _("Prescription Id"),"fieldtype":"Link","options":"Upload Prescription","fieldname":"prescription_id","width": 150},
	]
	return columns
def get_data(filters):	
	data = []
	filtrs = filters.get('filter')
	order = frappe.get_all("Order",filters=[["upload_prescription","!=","null"]],fields={"*"})
	for i in order:
		order_doc= frappe.get_doc("Order",i.name)
		if filtrs == i.workflow_state:
			if order_doc.upload_prescription != None:
				report_data = {
					'order_id':(i['name']),
					'order_status':(i['workflow_state']),
					'customer_id':(i['customer_id']),
					'customer_name':(i['customer_name']),
					'amount_payable':(i['total_amount_payable']),
					'payment_mode':(i['payment_mode']),
					'order_date':(i['order_date']),
					'prescription_id':(i['upload_prescription']),
				}
				data.append(report_data)
		elif filtrs == None:
			if order_doc.upload_prescription != None:
				report_data = {
					'order_id':(i['name']),
					'order_status':(i['workflow_state']),
					'customer_id':(i['customer_id']),
					'customer_name':(i['customer_name']),
					'amount_payable':(i['total_amount_payable']),
					'payment_mode':(i['payment_mode']),
					'order_date':(i['order_date']),
					'prescription_id':(i['upload_prescription']),
				}
				data.append(report_data)

	return data

