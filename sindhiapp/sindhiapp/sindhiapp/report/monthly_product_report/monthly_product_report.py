import frappe
from datetime import datetime

def execute(filters=None):
    # Get today's date and the first day of the current month
    today_date = datetime.today().strftime('%Y-%m-%d')
    first_day_of_month = datetime(datetime.today().year, datetime.today().month, 1).strftime('%Y-%m-%d')

    # Default values if no filter is provided
    from_date = filters.get("from_date") if filters and filters.get("from_date") else first_day_of_month
    to_date = filters.get("to_date") if filters and filters.get("to_date") else today_date

    # Define the columns for the report
    columns = [
        {"label": "Product ID", "fieldname": "product_id", "fieldtype": "Data", "width": 120},
        {"label": "Product Name", "fieldname": "product_name", "fieldtype": "Data", "width": 200},
        {"label": "Total Qty", "fieldname": "total_qty", "fieldtype": "Float", "width": 120},
        {"label": "Total Sales", "fieldname": "total_sales", "fieldtype": "Currency", "width": 150},
    ]

    # SQL query to fetch the required data
    query = """
        SELECT
            oi.product_id,
            oi.product_name,
            SUM(oi.product_quantity) AS total_qty,
            SUM(oi.product_sale_price * oi.product_quantity) AS total_sales
        FROM `tabOrder` o
        JOIN `tabOrder Item` oi ON oi.parent = o.name
        WHERE o.workflow_state = 'Delivered'
          AND o.order_date BETWEEN %(from_date)s AND %(to_date)s
        GROUP BY oi.product_id, oi.product_name
        ORDER BY total_qty DESC
    """

    # Parameters to be passed in the query
    params = {"from_date": from_date, "to_date": to_date}

    # 🔹 Log the SQL query and parameters for debugging
    frappe.logger().info(f"Executing Report Query: {query}")
    frappe.logger().info(f"Query Parameters: {params}")

    # Execute the query and return the result
    data = frappe.db.sql(query, params, as_dict=True)

    # Return the columns and data for the report
    return columns, data
