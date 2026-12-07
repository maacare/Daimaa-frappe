"""
Admin-side action handler for Order doctype
Implements custom actions like "Alert to Rider"
"""

import frappe
from frappe.model.document import Document


def get_order_actions(doc=None, method=None):
    """
    Add custom action to Order workflow
    This hooks into the Order doctype's action dropdown
    """
    pass  # Actions are added via workflow state transitions or custom buttons


@frappe.whitelist()
def get_alert_to_rider_dialog(order_id):
    """
    Get data for the "Alert to Rider" dialog on admin side
    """
    try:
        order = frappe.get_doc("Order", order_id)

        # ✅ Verify order is in "Order In Process" state
        if order.workflow_state != "Order In Process":
            return {
                "status": False,
                "message": f"Order must be in 'Order In Process' state. Current: {order.workflow_state}"
            }

        # ✅ Check if already assigned
        if order.assigned_rider:
            return {
                "status": False,
                "message": f"Order already assigned to {order.assigned_rider}"
            }

        # ✅ Get available riders
        from sindhiapp.rider.multi_order import get_rider_delivery_settings
        _rider_filters = {"is_online": 1} if get_rider_delivery_settings().qr_required else {"is_active": 1}
        available_riders = frappe.db.get_list(
            "Rider",
            filters=_rider_filters,
            fields=["name", "rider_name", "mobile_number"],
            order_by="rider_name"
        )

        return {
            "status": True,
            "message": "Dialog loaded successfully",
            "data": {
                "order_id": order_id,
                "order_details": {
                    "customer_name": order.customer_name,
                    "total_amount": order.total_amount_payable,
                    "delivery_address": f"{order.address_line1 or ''}, {order.flat_number or ''}, {order.lane_number or ''}"
                },
                "available_riders": available_riders,
                "riders_count": len(available_riders)
            }
        }

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Alert Dialog Error")
        return {
            "status": False,
            "message": str(e)
        }
