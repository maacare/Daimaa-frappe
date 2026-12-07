# Copyright (c) 2024, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.mapper import get_mapped_doc

def execute(filters=None):
    columns, data = [], []
    columns = get_columns(filters)
    data = get_data(filters)
    return columns, data

def get_columns(filters):
    """return columns"""
    columns = [
        {"label": _("Refill Order ID"),"fieldtype":"Link","options":"Refill Schedule Order", "fieldname": "refill_order_id","width": 175},
			{"label": _("Customer Name"), "fieldname": "customer_name","width": 175},
			{"label": _("Mobile No."), "fieldname": "mobile_no","width": 175},
			{"label": _("Patients Name"), "fieldname": "patients_name","width": 175},
			{"label": _("Product ID"), "fieldname": "product_id","width": 175},
			{"label": _("Product Name"), "fieldname": "product_name","width": 175},
			{"label": _("Product Quantity"), "fieldname": "product_quantity","width": 175},
			{"label": _("Product MRP"), "fieldname": "product_mrp","width": 175},
			{"label": _("Product Sale Price"), "fieldname": "product_sale_price","width": 175},
			{"label": _("Actions"), "fieldname": "actions","width": 175},
        ]
    return columns




def get_data(filters=None):

	rso = frappe.get_all("Refill Schedule Order",filters={"workflow_state":"Approved","enable":1},fields=["*"])
	todays_date = frappe.utils.getdate()
	
	data = []
	for o in rso:
		order = frappe.get_doc("Refill Schedule Order",o.name)

		if(o.start_date):
			order_total = 0
			two_days_before_start_date = frappe.utils.add_to_date(o.start_date, days=-2)
			if(todays_date == two_days_before_start_date):
				print(o.name)
					
				if(len(order.product_item) > 0):
					print(order.product_item[0].product_quantity, frappe.db.get_value("Product Master",order.product_item[0].product_id,"sale_price"))
					data.append({
							"refill_order_id":o.name,
							"customer_name":frappe.db.get_value("Customer",o.customer_id,"full_name"),
							"mobile_no":o.customer_id,
							"patients_name":o.patients_name,
							"product_id":order.product_item[0].product_id,
							"product_name":order.product_item[0].product_name,
							"product_quantity":order.product_item[0].product_quantity,
							"product_mrp":frappe.db.get_value("Product Master",order.product_item[0].product_id,"mrp_price"),
							"product_sale_price":frappe.db.get_value("Product Master",order.product_item[0].product_id,"sale_price"),
							"actions":""
					})
				if(len(order.product_item) > 1):
					for item in order.product_item[1:]:
						print(order.product_item[0].product_quantity, frappe.db.get_value("Product Master",order.product_item[0].product_id,"sale_price"))
						data.append({
								"product_id":item.product_id,
								"product_name":item.product_name,
								"product_quantity":order.product_item[0].product_quantity,
								"product_mrp":frappe.db.get_value("Product Master",item.product_id,"mrp_price"),
								"product_sale_price":frappe.db.get_value("Product Master",item.product_id,"sale_price"),

						})

			else:
				days_left = frappe.utils.date_diff(todays_date, two_days_before_start_date)
				

				if(days_left % int(o.frequency) == 0):
					print(o.name)
					print(days_left)
					print(o.frequency)
					print(order.product_item[0].product_quantity, frappe.db.get_value("Product Master",order.product_item[0].product_id,"sale_price"))
					if(len(order.product_item) > 0):
						data.append({
								"refill_order_id":o.name,
								"customer_name":frappe.db.get_value("Customer",o.customer_id,"full_name"),
								"mobile_no":o.customer_id,
								"patients_name":o.patients_name,
								"product_id":order.product_item[0].product_id,
								"product_name":order.product_item[0].product_name,
								"product_quantity":order.product_item[0].product_quantity,
								"product_mrp":frappe.db.get_value("Product Master",order.product_item[0].product_id,"mrp_price"),
								"product_sale_price":frappe.db.get_value("Product Master",order.product_item[0].product_id,"sale_price"),
								"actions":""
						})
					if(len(order.product_item) > 1):
						for item in order.product_item[1:]:
							data.append({
									"product_id":item.product_id,
									"product_name":item.product_name,
									"product_quantity":item.product_quantity,
									"product_mrp":frappe.db.get_value("Product Master",item.product_id,"mrp_price"),
									"product_sale_price":frappe.db.get_value("Product Master",item.product_id,"sale_price"),
							})



	for item in data:
		print(item)
		if("refill_order_id" in item):
			item["actions"] = '<button class="btn btn-sm" onclick="frappe.create_order({})">Open</button>'.format("'" + item["refill_order_id"] + "'")
	

	
	return data

@frappe.whitelist()
def create_order(source_name,target_doc=None):
	from datetime import datetime, timedelta

	def update_data(source_doc,target_doc,child):
		today = datetime.today()
		target_doc.order_date = today + timedelta(days=2)

	source_doc = frappe.get_doc("Refill Schedule Order", source_name)
	
	doc = get_mapped_doc(
		"Refill Schedule Order",
		source_name,
		{
			"Refill Schedule Order": {
				"doctype": "Order",
				"validation": {"workflow_state": ["=", "Approved"]},
				"field_map": {
					"customer_name": "customer_name",
					"customer_mob_no": "customer_id",
					
					"payment_mode": "Cash On Delivery",
					"order_type": "Whatsapp",
					"base_grand_total": "estimated_costing",
					"net_total": "total_sales_amount",
				},
				"postprocess":update_data,
			},
			"Active Cart Item":{
				"doctype":"Order Item",
			}
		},
		target_doc
	)

	doc.insert(ignore_permissions=True)

	return doc.name
	