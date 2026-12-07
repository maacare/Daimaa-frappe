# Copyright (c) 2023, Akshat Sharma and contributors
# For license information, please see license.txt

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
        # {"label": _("Product Id"),"fieldtype": "Link",'options': 'Product Master', "fieldname": "product_id","width": 200},
        # {"label": _("Product Name"),"fieldname": "product_name","width": 200},
        # {"label": _("Brand Name"), "fieldname": "brand_name","width": 200},
        # {"label": _("Modified Date"), "fieldname": "modified_date","width": 200},
        {"label": _("Modified By"), "fieldname": "modified_by","width": 400},
        {"label": _("counts"), "fieldname": "Products","width":200},
        ]
    return columns


def get_data(filters):
    data = []
    filter_data=[]
    if filters.get("from_date"):
        filter_data.append(["from_date", "=", filters.get("from_date")])
    if filters.get("to_date"):
        filter_data.append(["to_date", "=", filters.get("to_date")])
    # user = frappe.get_all('User',fields={"name"})
    user = [{"name": "sumit@maaapp.com"},{"name": "Vrindatayal6@gmail.com"},{"name": "sharmasrishti1298@gmail.com"},{"name":"Khushboo@maaapp.com"},{"name":"ashish2410kumarka@gmail.com"}]
    for i in user:
        if filters.get("from_date") == None and filters.get("to_date") != None:
            product_list = frappe.get_all("Product Master",filters={'modified_by':i['name']},fields={"name"})
            report_data = {
                'modified_by':i['name'],
                'Products':len(product_list),
            }
            data.append(report_data)
        elif filters.get("from_date") != None and filters.get("to_date") != None:
            product_list = frappe.get_all("Product Master",filters=[['modified','>=', filters.get("from_date")],['modified','<=', filters.get("to_date")],['modified_by','=',i['name']]],fields={"name"})
            report_data = {
                'modified_by':i['name'],
                'Products':len(product_list),
            }
            data.append(report_data)
    return data