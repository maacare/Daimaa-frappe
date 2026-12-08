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
	{"label": _("Delivery trip Id"), "fieldname": "trip_id","width": 125},
	{"label": _("Delivery Boy ID"), "fieldname": "delivery_boy_id","width": 125},
	{"label": _("Delivery Boy Name"), "fieldname": "delivery_boy_name","width": 125},
	{"label": _("Trip Date"), "fieldname": "trip_date","width": 125},
	{"label": _("Trip Start DateTime"), "fieldname": "start_time","width": 125},				
	{"label": _("Trip End DateTime"), "fieldname": "end_time","width": 125},
	{"label": _("Order Id"), "fieldname": "order_id","width": 125},
	{"label": _("Destination"), "fieldname": "destination","width": 125},
	{"label": _("Total Time"), "fieldname": "total_time","width": 125},
	]
	return columns
def get_data(filters):	
	data = []
	delivery_trip = frappe.get_all('Delivery Trip',fields={'*'})
	for i in delivery_trip:
		if i.end_date_time != None and i.start_date_time != None:
			to_time = i.end_date_time - i.start_date_time 
			time_start = str(i['start_date_time']).split(' ' , 2) 
			time_end = str(i['end_date_time']).split(' ' , 2)
			report_data = {
			'trip_id': i['name'],
			'delivery_boy_id': i['delivery_boy'],
			'delivery_boy_name' : i['delivery_boy_name'],
			'trip_date':frappe.utils.formatdate(i['trip_date'],"dd-MMM-yyyy"),
			'start_time':time_start[1],
			'end_time' :time_end[1],
			'total_time': to_time,
			}
			data.append(report_data)
			trip_child = frappe.get_all('Delivery Trip Child',fields={'*'},filters={'parent':i['name']})
			for k in trip_child:
				# area_master = frappe.get_all('',fields={'*'},filters={'parent':i['name']})
				report_data={			
				'order_id' : k['order_id'],
				'destination' : k['address'],
				}
				data.append(report_data)
	return data
