# Copyright (c) 2023, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe

from frappe import _

def execute(filters=None):
	columns, data = get_columns(filters), get_data(filters)
	return columns, data


def get_data(filters):
	data = []
	address = frappe.get_all("Address",filters={"address_line2":filters.filter},group_by="address_line2",fields=["*"], order_by="count desc")
	for item in address:
		dict = {}
		dict["customer_id"] = item["address_line1"]
		dict["customer_name"] = frappe.db.get_value("Customer",dict["customer_id"],"full_name")
		dict["house_no"] = item["flat_number"]
		dict["lane_no"] = item["lane_number"]
		dict["colony"] = item["address_line2"]
		dict["pin_code"] = item["pincode"]
		data.append(dict)

	return data



def get_columns(filters):
	return [				
	# {"label": _("Customer Id"), "fieldname": "customer_id","width": 350},
	{"label": _("Customer ID"), "fieldname": "customer_id","width": 350},
	{"label": _("Customer Name"), "fieldname": "customer_name","width": 350},
	{"label": _("House No."), "fieldname": "house_no","width": 350},
	{"label": _("Lane No."), "fieldname": "lane_no","width": 350},
	{"label": _("Colony"), "fieldname": "colony","width": 350},
	{"label": _("Pin Code"), "fieldname": "pin_code","width": 350},
	]
