# Copyright (c) 2024, Akshat Sharma and contributors
# For license information, please see license.txt

import frappe
from frappe import _

from datetime import date

def fiscal_year_dates(fiscal_year):
    start_year, end_year = map(int, fiscal_year.split('-'))
    
    # Start date is April 1st of the first year
    start_date = date(start_year, 4, 1)
    
    # End date is March 31st of the second year
    end_date = date(end_year, 3, 31)
    
    return start_date, end_date

def fiscal_year_months(fiscal_year):
    import calendar
    start_year, end_year = map(int, fiscal_year.split('-'))
    months = []

    # Months for the first year (April to December)
    for month in range(4, 13):
        months.append(f"{calendar.month_name[month].upper()} {start_year}")

    # Months for the second year (January to March)
    for month in range(1, 4):
        months.append(f"{calendar.month_name[month].upper()} {end_year}")
    return months

def execute(filters=None):
	columns, data = get_columns(filters), get_data(filters)
	return columns, data


def get_columns(filters):
	months = fiscal_year_months(filters.fiscal_year)

	columns = [
		{"label": _("Customer Id"), "fieldname": "customer_id","width": 100},
		{"label": _("Customer Name"), "fieldname": "customer_name","width": 100},
		{"label": _("Mobile Number"), "fieldname": "mobile_number","width": 100},
		{"label": _("DOB"), "fieldname": "dob","width": 100},
		{"label": _("Age"), "fieldname": "age","width": 100},
	]

	for month in months:
		columns.append({"label": month + " Order's", "fieldname": month+"_orders","width": 100})
		columns.append({"label": month + " Value", "fieldname": month+"_value","width": 100})
    
	return columns

from datetime import datetime, timedelta

def month_date_range(month_year_str):
    # Parse the input string to datetime to extract the year and month
    date_parsed = datetime.strptime(month_year_str, "%B %Y")
    
    # Extract year and month
    year = date_parsed.year
    month = date_parsed.month
    
    # Start date is always the first of the month
    start_date = datetime(year, month, 1).date()
    
    # Calculate the last day of the month
    if month == 12:  # December, so next month is January of the next year
        end_date = datetime(year + 1, 1, 1).date()
    else:
        end_date = datetime(year, month + 1, 1).date()
    
    # Subtract one day from the first of the next month to get the end date
    end_date = end_date - timedelta(days=1)
    
    return start_date, end_date

def calculate_age(birthdate_str):
    birthdate = birthdate_str
    # birthdate = datetime.strptime(birthdate_str, "%Y-%m-%d").date()
    today = datetime.today().date()
    age = today.year - birthdate.year - ((today.month, today.day) < (birthdate.month, birthdate.day))
    return age

def get_orders_count_and_value(orders,customer_id,start_date,end_date):
    count = 0
    value = 0
    for order in orders:
         if(order.customer_id == customer_id):
            if(order.order_date >= start_date and order.order_date <= end_date):
                count = count + 1
                value = value + order.total_amount_payable
    return count,value

def get_data(filters):
    dates = fiscal_year_dates(filters.fiscal_year)
    data = []
    customers = frappe.get_all("Customer",fields=["*"])
    cust_list = []
    for customer in customers:
         cust_list.append(customer.name)
    for customer in customers:
        dict = {
            "customer_id": customer.name,
            "customer_name": customer.full_name,
            "mobile_number": customer.mobile_number,
            "dob": customer.date_of_birth,
            "age": calculate_age(customer.date_of_birth) if customer.date_of_birth != None else "",
        }
        months = fiscal_year_months(filters.fiscal_year)
        no_orders = True
        for month in months:
            start_date, end_date = month_date_range(month)
            orders = frappe.get_all("Order",filters=[["workflow_state","=","Delivered"],["customer_id","=",customer.name],["order_date",">=",start_date],["order_date","<=",end_date]],fields=["total_amount_payable"])
            count = 0
            value = 0
            if(len(orders) > 0):
                 no_orders = False

            for order in orders:
                count = count + 1
                value = value + order.total_amount_payable
            dict[month + "_orders"] = count
            dict[month + "_value"] = value
        if(no_orders == False):
             data.append(dict)

    
    return data