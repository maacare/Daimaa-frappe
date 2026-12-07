# Copyright (c) 2023, Akshat Sharma and contributors
# For license information, please see license.txt

# import frappe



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
	{"label": _("Customer Name"), "fieldname": "customer_name","width": 200},
	{"label": _("Email"), "fieldname": "email","width": 200},
	{"label": _("Mobile Number"), "fieldname": "mob_no","width": 200},
	# {"label": _("Order Date"), "fieldname": "order_date","width": 162},
	]
	return columns

def get_data(filters):	
	data = []
	customer = frappe.get_all("Customer",fields={"*"})	
	for j in customer:
		order = frappe.get_all("Active Cart",filters={"customer_id":j.name},fields={"*"})
		if len(order) == 0:
			report_data = {
			'customer_id':(j['name']),
			'customer_name':(j['full_name']),
			'email':(j['email']),
			'mob_no':(j['mobile_number']),
			}
			data.append(report_data)
	return data

	
