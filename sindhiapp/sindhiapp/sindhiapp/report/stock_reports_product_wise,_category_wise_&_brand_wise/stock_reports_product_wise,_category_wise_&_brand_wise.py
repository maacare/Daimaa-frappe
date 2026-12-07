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
	{"label": _("Product ID"), "fieldname": "product_id","width": 175},
	{"label": _("Product Name"), "fieldname": "product_name","width": 175},
	{"label": _("Brand Name"), "fieldname": "brand_name","width": 175},				
	{"label": _("MRP"), "fieldname": "mrp","width": 175},
	{"label": _("Category"), "fieldname": "category","width": 175},
	{"label": _("Category Name"), "fieldname": "cat_name","width": 162},
	{"label": _("Counts"), "fieldname": "order_times","width": 175},
	]
	return columns
def get_data(filters):	
	data = []
	filtrs = filters.get('filter')
	if filtrs == None:
		order_item = frappe.get_all("Order Item",fields={"*"})
		product_list=[]
		for j in order_item:
			product = frappe.get_all("Product Master",filters={"name":j.product_id},fields={"*"})
			if product not in product_list:
				product_list.append(product)
		for i in product_list:
			for k in i:
				print("")
			product_doc = frappe.get_doc("Product Master",k.name)
			report_data = {
				'product_id':(product_doc.name),
				'product_name':(product_doc.product_name),
				'brand_name':(product_doc.brand_name),
				'mrp':(product_doc.mrp_price),
			}
			data.append(report_data)
	elif filtrs == "Product":
		order_item = frappe.get_all("Order Item",fields={"*"})
		product_list=[]
		for j in order_item:
			product = frappe.get_all("Product Master",filters={"name":j.product_id},fields={"*"})
			product_list.append(product)
		item_list = []
		for i in product_list:
			for k in i:
				item_list.append(k.name)
		a = Counter(item_list)
		for d in a:
			key = d
			value = a[key]	
			product_doc = frappe.get_doc("Product Master",d)
			report_data = {
				'product_id':(product_doc.name),
				'product_name':(product_doc.product_name),
				'brand_name':(product_doc.brand_name),
				'mrp':(product_doc.mrp_price),
				'order_times':value,
			}
			data.append(report_data)	
	elif filtrs == "Brands":
		order_item = frappe.get_all("Order Item",fields={"*"})
		product_list=[]
		for j in order_item:
			product = frappe.get_all("Product Master",filters={"name":j.product_id},fields={"*"})
			product_list.append(product)
		item_list = []
		for i in product_list:
			for k in i:
				item_list.append(k.brand_name)
		a = Counter(item_list)
		for d in a:
			key = d
			value = a[key]
			product_doc = frappe.get_doc("Product Master",k.name)
			report_data = {
				'brand_name':d,
				'order_times':value,
			}
			data.append(report_data)
	elif filtrs == "Category":
		order_item = frappe.get_all("Order Item",fields={"*"})
		product_list=[]
		for j in order_item:
			product = frappe.get_all("Product Master",filters={"name":j.product_id},fields={"*"})
			product_list.append(product)
		item_list = []
		for i in product_list:
			for k in i:
				item_list.append(k.parent_category)
		a = Counter(item_list)
		for d in a:
			key = d
			value = a[key]
			product_list = frappe.get_all("Product Master",filters={'parent_category':d},fields={"*"})
			for p in product_list:
				product_doc = frappe.get_doc("Product Master",p.name)
			report_data = {
				'category':d,
				'cat_name':product_doc.parent_category_name,
				'order_times':value,
			}
			data.append(report_data)									
	return data