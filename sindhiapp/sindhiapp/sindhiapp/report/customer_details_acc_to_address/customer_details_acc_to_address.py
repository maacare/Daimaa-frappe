# Copyright (c) 2023, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe

from frappe import _

def execute(filters=None):
	columns, data = get_columns(filters), get_data(filters)
	return columns, data


def get_data(filters):
	data = []
	if("filter" in filters):
		address = frappe.get_all("Address",filters={"address_line2":filters["filter"]},fields=["*"])

		
		for item in address:
			
			dict = {}

			order_list= []
			sum = 0
			order = frappe.get_all('Order',filters=[["customer_id","=",item["address_line1"]],["workflow_state","=","Delivered"]],fields={'name','total_amount_payable'})
			for o in order:
				order_list.append(o.name)
				sum = sum + o.total_amount_payable
			a = len(order_list)
			if a == 0:
				dict["customer_id"] = item["address_line1"]
				dict["customer_name"] = frappe.db.get_value("Customer",dict["customer_id"],"full_name")
				dict["house_no"] = item["flat_number"]
				dict["lane_no"] = item["lane_number"]
				dict["colony"] = item["address_line2"]
				dict["order_value"] = 0

			elif a != 0:
				dict["customer_id"] = item["address_line1"]
				dict["customer_name"] = frappe.db.get_value("Customer",dict["customer_id"],"full_name")
				dict["house_no"] = item["flat_number"]
				dict["lane_no"] = item["lane_number"]
				dict["colony"] = item["address_line2"]
				dict["order_value"] = sum
			# data.append(dict)
			# dict["customer_id"] = item["address_line1"]
			# dict["customer_name"] = frappe.db.get_value("Customer",dict["customer_id"],"full_name")
			# dict["house_no"] = item["flat_number"]
			# dict["lane_no"] = item["lane_number"]
			# dict["colony"] = item["address_line2"]
			# dict["pin_code"] = item["pincode"]
			data.append(dict)

		return data
	else:
		return data



def get_columns(filters):
	return [				
	# {"label": _("Customer Id"), "fieldname": "customer_id","width": 350},
	{"label": _("Customer ID"), "fieldname": "customer_id","width": 175},
	{"label": _("Customer Name"), "fieldname": "customer_name","width": 175},
	{"label": _("House No."), "fieldname": "house_no","width": 175},
	{"label": _("Lane No."), "fieldname": "lane_no","width": 175},
	{"label": _("Colony"), "fieldname": "colony","width": 175},
	{"label": _("Order"), "fieldname": "order_value","width": 175},
	]
