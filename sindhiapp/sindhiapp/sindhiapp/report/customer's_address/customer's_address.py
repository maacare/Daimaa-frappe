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
	{"label": _("Customer Id"), "fieldname": "customer_id","width": 350},
	{"label": _("Customer Name"), "fieldname": "customer_name","width": 350},
	{"label": _("Address"), "fieldname": "address","width": 350},
	]
	return columns
def get_data(filters):	
	data = []
	customer = frappe.get_all('Customer',fields={'*'})
	for i in customer:
		address = frappe.get_all('Address',filters={'name':i.default_address},fields={'*'})
		for a in address:
			b = a.address_line1
			print("address",a.address_line1,i.name)
			report_data = {
			'customer_id': i['name'],
			'customer_name': i['full_name'],
			'address' : b,
			}
			data.append(report_data)
	return data