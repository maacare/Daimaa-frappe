# Copyright (c) 2023, Akshat Sharma and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
from frappe import utils
from frappe import _
from collections import Counter
from datetime import date
def execute(filters=None):
    columns, data = [], []
    columns = get_columns(filters)
    data = get_data(filters)
    return columns, data

def get_columns(filters):
    """return columns"""
    columns = [
        # {"label": _("Order ID"),"fieldname": "order_id","width": 200},
        {"label": _("Customer ID"), "fieldname": "customer_id","width": 200},
        {"label": _("Medicine Name"), "fieldname": "medicine_name","width": 200},
        {"label": _("Composition SALT"), "fieldname": "composition_salt","width": 400},
        {"label": _("Reject"), "fieldname": "reject","width":200},
        ]
    return columns


def get_data(filters):
    data = []
    filter_data=[]
    
    if filters.get("to_date"):
        filter_data.append(["order_date", "=", filters.get("to_date")])
    # user = frappe.get_all('User',fields={"name"})
    
    if filters.get("to_date") != None:
        orders = frappe.get_all('Order',filters=filter_data,fields={'name','customer_id'})
        for i in orders:
            report_data = {
                # 'order_id':i['name'],
                'customer_id':i['customer_id'],
                'reject':'<button style="color:#b70000" onclick="reject(`"Reject"`)"> Reject</button>',
            }
            data.append(report_data)
            medi = frappe.get_list('Order Item',filters={'parent':i['name']},fields={'product_id'})
            for j in medi:
                product_list = frappe.get_doc("Product Master",j['product_id'])
                if product_list.parent_category == "Medicine-P-CAT08":
                    report_data = {
						'medicine_name':product_list.product_name,
						'composition_salt':product_list.composition_salt,
					}
                    data.append(report_data)
    else:
        orders = frappe.get_all('Order',filters={'order_date':date.today()},fields={'name','customer_id'})
        for i in orders:
            report_data = {
                # 'order_id':i['name'],
                'customer_id':i['customer_id'],
                'reject':'<button style="color:#b70000" onclick="reject(`"Reject"`)"> Reject</button>',
            }
            data.append(report_data)
            medi = frappe.get_list('Order Item',filters={'parent':i['name']},fields={'product_id'})
            for j in medi:
                product_list = frappe.get_doc("Product Master",j['product_id'])
                if product_list.parent_category == "Medicine-P-CAT08":
                    report_data = {
						'medicine_name':product_list.product_name,
						'composition_salt':product_list.composition_salt,
					}
                    data.append(report_data)
    return data