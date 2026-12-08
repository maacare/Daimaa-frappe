# Copyright (c) 2023, Akshat Sharma and contributors
# For license information, please see license.txt

# import frappe


from __future__ import unicode_literals
import frappe
from frappe import utils
from frappe import _
from collections import Counter
def execute(filters=None):
    columns, data = [], []
    columns = get_columns(filters)
    data = get_data(filters)
    return columns, data

def get_columns(filters):
    """return columns"""
    columns = [
        {"label": _("Product Id"),"fieldtype": "Link",'options': 'Product Master', "fieldname": "product_id","width": 200},
        {"label": _("Product Name"),"fieldname": "product_name","width": 200},
        {"label": _("Brand Name"), "fieldname": "brand_name","width": 200},
        {"label": _("Modified Date"), "fieldname": "modified_date","width": 200},
        {"label": _("Modified By"), "fieldname": "modified_by","width": 200},
        {"label": _("Parent Cat Id"), "fieldname": "parent_id","width":200},
        {"label": _("Sub Cat Id"), "fieldname": "sub_id","width":200},
        {"label": _("Child Id"), "fieldname": "child_id","width":200},
        ]
    return columns


def get_data(filters):
    data = []
    filter_data=[]
    if filters.get("from_date"):
        filter_data.append(["from_date", "=", filters.get("from_date")])
    if filters.get("to_date"):
        filter_data.append(["to_date", "=", filters.get("to_date")])
    if filters.get("user"):
        filter_data.append(["user", "=", filters.get("user")])
    # users = [{"name": "systemmanager@demo10.vcto.in"},{"name": "komal@sindhiapp.com"}]
    # for u in users:
    if filters.get("from_date") == None and filters.get("to_date") == None:
        product_list = frappe.get_all("Product Master",fields={"*"})
        for i in product_list:
            report_data = {	
                'product_id' : i['name'],
                'product_name' : i['product_name'],
                'brand_name': i['brand_name'],
                'modified_date':frappe.utils.formatdate(i['modified'],"dd-MMM-yyyy"),
                'modified_by':i['modified_by'],
                'parent_id':i['parent_category'],
                'sub_id': i['parent_category'],
                'child_id': i['child_category'],
                }
            data.append(report_data)
    
    elif filters.get("from_date") != None and filters.get("to_date") != None and filters.get("user") != None:
        product_list = frappe.get_all("Product Master",filters=[['modified','>=', filters.get("from_date")],['modified','<=', filters.get("to_date")],['modified_by','=',filters.get("user")]],fields={"*"})
        for i in product_list:
            report_data = {
                'product_id' : i['name'],
                'product_name' : i['product_name'],
                'brand_name': i['brand_name'],
                'modified_date':frappe.utils.formatdate(i['modified'],"dd-MMM-yyyy"),
                'modified_by':i['modified_by'],
                'parent_id':i['parent_category'],
                'sub_id': i['parent_category'],
                'child_id': i['child_category'],
                }
            data.append(report_data)
    return data