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
	{"label": _("Product ID"), "fieldname": "product_id","fieldtype": "Link",'options': 'Product Master',"width": 175},
	{"label": _("Product Name"), "fieldname": "product_name","width": 175},
	{"label": _("UNIT Master"), "fieldname": "unit_master","width": 175},				
	{"label": _("Packing Unit Master"), "fieldname": "packing_unit_master","width": 175},
	{"label": _("Brand Name"), "fieldname": "brand_name","width": 175},
	{"label": _("Parent Category Id"), "fieldname": "parent_category","width": 175},
	{"label": _("Parent Category Name"), "fieldname": "parent_category_name","width": 162},
    {"label": _("Sub Category Id"), "fieldname": "sub_category","width": 175},
	{"label": _(" Product Sub Category Name"), "fieldname": "product_sub_category_name","width": 175},
	{"label": _("Child Category Id"), "fieldname": "child_category","width": 175},				
	{"label": _("Child Category Name"), "fieldname": "child_category_name","width": 175},
	{"label": _("Composition SALT"), "fieldname": "composition_salt","width": 175},
	# {"label": _("Image"), "fieldname": "image","width": 175}
	]
	return columns
def get_data(filters):
    data = []
    # product = []
    parent_cat = filters.get('parent_cat'),
    sub_cat = filters.get('sub_cat'),
    child_cat = filters.get('child_cat'),
    product_id = filters.get('product_id'),
    brand_name = filters.get('brand_name')
    print(parent_cat,"pppppppp")
    print(sub_cat,"ssssssssss")

    if(filters.get("parent_cat") and filters.get("sub_cat") and filters.get("child_cat")):
        product = frappe.get_all("Product Master",filters={"parent_category":filters.get("parent_cat"),"sub_category":filters.get("sub_cat"),"child_category":filters.get("child_cat")},fields=["*"],order_by="product_name asc")
    elif(filters.get("parent_cat") and filters.get("sub_cat")):
        product = frappe.get_all("Product Master",filters={"parent_category":filters.get("parent_cat"),"sub_category":filters.get("sub_cat")},fields=["*"],order_by="product_name asc")
    elif(filters.get("parent_cat")):
        product = frappe.get_all("Product Master",filters={"parent_category":filters.get("parent_cat")},fields=["*"],order_by="product_name asc")
    elif(filters.get("product_id")):
        product = frappe.get_all("Product Master",filters={"name":filters.get("product_id")},fields=["*"],order_by="product_name asc")
    elif(filters.get("brand_name")):
        product = frappe.get_all("Product Master",filters={"brand_name":filters.get("brand_name")},fields=["*"],order_by="product_name asc")
    else:
        product = frappe.get_all('Product Master',fields={'*'},order_by="product_name asc")
    for i in product:
        report_data = {
            'product_id':(i['name']),
            'product_name':(i['product_name']),
            'unit_master':(i['unit_master']),
            'packing_unit_master':(i['packing_unit_master']),
            'brand_name':(i['brand_name']),
            'parent_category':(i['parent_category']),
            'parent_category_name':(i['parent_category_name']),
            'sub_category':(i['sub_category']),
            'product_sub_category_name':(i['product_sub_category_name']),
            'child_category':(i['child_category']),
            'child_category_name':(i['child_category_name']),
            'composition_salt':(i['composition_salt']),
            # 'image':(i['image'])
        }
        data.append(report_data)
    return data