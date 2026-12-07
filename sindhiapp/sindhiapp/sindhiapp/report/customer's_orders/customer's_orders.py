# Copyright (c) 2022, Akshat Sharma and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
from frappe import utils
from frappe import _
from datetime import date
from datetime import datetime, timedelta
from collections import Counter

def execute(filters=None):
	columns, data = [], []
	columns = get_columns(filters)
	data = get_data(filters)
	return columns, data
def get_columns(filters):
	columns = [				
	{"label": _("Customer Id"), "fieldname": "customer_id","width": 200},
	{"label": _("Customer Name"), "fieldname": "customer_name","width": 350},
	{"label": _("Order Counts"),"fieldtype":"Integer", "fieldname": "Counts","width": 200},
	{"label": _("Total Order Amount"),"fieldtype":"Currency", "fieldname": "Currency","width": 350},

	{"label": _("Address"),"fieldtype":"Data", "fieldname": "address_line2","width": 350},
	]
	return columns
def get_data(filters):
	if(not filters.from_date and  not filters.to_date):
		frappe.throw("Please set from date and to date")
	data = []
	customer = frappe.get_all('Customer',fields={'*'})
	order = frappe.get_all('Order',filters=[["workflow_state","=","Delivered"],["order_date",">=",filters.from_date],["order_date","<=",filters.to_date]],fields={'*'})
	processed_customer = []
	for i in customer:
		sum = 0
		addd=""
		count = 0
		if(i.name not in processed_customer):
			processed_customer.append(i.name)
			for o in order:
				if(o.customer_id == i.name):
					sum = sum + o.total_amount_payable
					addd = o.address_line2
					count = count + 1
			report_data = {
				'customer_id': i['name'],
				'customer_name': i['full_name'],
				'Counts' : count,
				'Currency' : sum,
				'Address' : addd,

				}
			print(report_data)
			data.append(report_data)
	# for i in customer:
		# order_list= []
		# sum = 0
		# addd=""
		# order = frappe.get_all('Order',filters=[["customer_id","=",i.name],["workflow_state","=","Delivered"],["order_date",">=",filters.from_date],["order_date","<=",filters.to_date]],fields={'*'})
		# for o in order:
		# 	order_list.append(o.name)
		# 	sum = sum + o.total_amount_payable
		# 	addd = o.address_line2
		# a = len(order_list)
		# if a == 0:
		# 	report_data = {
		# 	'customer_id': i['name'],
		# 	'customer_name': i['full_name'],
		# 	'Counts' : 0,
		# 	'Currency' : sum,
		# 	'Address' : addd,
		# 	}
		# 	data.append(report_data)
		# elif a != 0:
		# 	report_data = {
		# 	'customer_id': i['name'],
		# 	'customer_name': i['full_name'],
		# 	'Counts' : a,
		# 	'Currency' : sum,
		# 	'Address' : addd,

		# 	}
		# 	data.append(report_data)
	return data
