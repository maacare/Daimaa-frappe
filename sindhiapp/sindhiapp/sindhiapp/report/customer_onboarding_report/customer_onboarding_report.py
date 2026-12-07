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
	{"label": _("Customer ID"), "fieldname": "customer_id","width": 200},
	{"label": _("Orders"), "fieldname": "order_placed","width": 200},				
	{"label": _("Customer Name"), "fieldname": "customer_name","width": 200},
	{"label": _("Email"), "fieldname": "email","width": 200},
	{"label": _("Mobile Number"), "fieldname": "mob_no","width": 200},
	# {"label": _("Order Date"), "fieldname": "order_date","width": 162},
	]
	return columns

def get_data(filters):	
	data = []
	from_datee = filters.get('from_date')
	# from_datetime = datetime.strptime(from_datee, '%Y-%m-%d')
	to_datee = filters.get('to_date')
	order_status = filters.get('order_status')
	customer = frappe.get_all("Customer",fields={"*"})
	if order_status == "Order Placed":
		if(from_datee != None and to_datee != None ):
			cust = frappe.get_all('Customer',fields={'*'},filters={"email": ("!=", ""),"creation":(">=",from_datee),"creation":("<=",to_datee)})
			for j in cust:
				order = frappe.get_all("Order",filters={"customer_id":j.name,"creation":(">=",from_datee),"creation":("<=",to_datee)},fields={"name"})
				orr = len(order)
				if orr != 0:
					report_data = {
					'customer_id':(j['name']),
					'order_placed':orr,
					'customer_name':(j['full_name']),
					'email':(j['email']),
					'mob_no':(j['mobile_number']),
					}
					data.append(report_data)
	elif order_status == "Order Not Placed":
		if(from_datee != None and to_datee != None ):
			cust = frappe.get_all('Customer',fields={'*'},filters={"email": ("!=", ""),"creation":(">=",from_datee),"creation":("<=",to_datee)})
			for j in cust:
				order = frappe.get_all("Order",filters={"customer_id":j.name,"creation":(">=",from_datee),"creation":("<=",to_datee)},fields={"name"})
				orr = len(order)
				if orr == 0:
					report_data = {
					'customer_id':(j['name']),
					'order_placed':orr,
					'customer_name':(j['full_name']),
					'email':(j['email']),
					'mob_no':(j['mobile_number']),
					}
					data.append(report_data)
	elif order_status == None:
		if(from_datee != None and to_datee != None ):
			cust = frappe.get_all('Customer',fields={'*'},filters={"email": ("!=", ""),"creation":(">=",from_datee),"creation":("<=",to_datee)})
			for j in cust:
				order = frappe.get_all("Order",filters={"customer_id":j.name,"creation":(">=",from_datee),"creation":("<=",to_datee)},fields={"name"})
				orr = len(order)
				report_data = {
					'customer_id':(j['name']),
					'order_placed':orr,
					'customer_name':(j['full_name']),
					'email':(j['email']),
					'mob_no':(j['mobile_number']),
					}
				data.append(report_data)
	return data

	
