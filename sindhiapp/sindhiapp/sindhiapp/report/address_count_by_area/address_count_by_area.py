# Copyright (c) 2023, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe
from frappe import _


def execute(filters=None):
	columns, data = get_columns(), get_data()
	return columns, data


def get_data():
	data = []

	address = frappe.get_all("Address",group_by="address_line2",fields=['count(address_line2) as count', 'address_line2'], order_by="count desc")

	for item in address:
		dict = {}

		dict["colony_name"] = item["address_line2"]
		dict["count"] = item["count"]
		if(item["address_line2"] != None):
			dict["action"] = '<button style="line-height: 1.3;" onclick="frappe.view_all({0})">View All</button>'.format("'"+item["address_line2"]+"'")

		data.append(dict)
	return data

def get_columns():
	columns = [				
	# {"label": _("Customer Id"), "fieldname": "customer_id","width": 350},
	{"label": _("Colony Name"), "fieldname": "colony_name","width": 350},
	{"label": _("Count"), "fieldname": "count","width": 350},
	{"label": _("Action"), "fieldname": "action","width": 350},
	]
	return columns