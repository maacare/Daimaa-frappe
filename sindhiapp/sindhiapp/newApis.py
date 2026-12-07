import frappe
from frappe import _
from datetime import date

@frappe.whitelist()
def get_today_delivered_orders():
    try:
        today = date.today()

        orders = frappe.get_all("Order",
            filters={
                "delivery_date": today,
                "workflow_state": "Delivered"  # change this field if needed
            },
            fields=[
                "name", "customer_id", "customer_name", "delivery_date",
                "total_amount_payable", "order_id", "order_status", "workflow_state"
            ],
            order_by="modified desc"
        )

        return {
            "status": "success",
            "date": str(today),
            "count": len(orders),
            "orders": orders
        }

    except Exception as e:
        frappe.log_error(title="API Error: get_today_delivered_orders", message=str(e))
        return {
            "status": "error",
            "message": str(e)
        }

