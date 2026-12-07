import frappe

def execute():
    """
    Fix all Razorpay orders that are stuck in 'Payment Pending' status
    but have valid rzp_payment_id (meaning payment was successful).
    """
    # Get all Razorpay orders with Payment Pending status but have payment ID
    stuck_orders = frappe.get_all(
        "Order",
        filters={
            "payment_mode": "Razorpay",
            "workflow_state": "Payment Pending",
            "rzp_payment_id": ["is", "set"]
        },
        fields=["name", "rzp_payment_id", "rzp_order_id"]
    )

    if not stuck_orders:
        print("No stuck Razorpay orders found.")
        return

    print(f"Found {len(stuck_orders)} stuck Razorpay orders. Fixing...")
    #test 1
    for order_data in stuck_orders:
        try:
            order = frappe.get_doc("Order", order_data.name)
            order.razorpay_payment_status = "Captured"
            order.workflow_state = "Order Placed"
            order.save(ignore_permissions=True)
            print(f"Fixed: {order.name}")
        except Exception as e:
            print(f"Error fixing {order_data.name}: {str(e)}")

    frappe.db.commit()
    print(f"Successfully fixed {len(stuck_orders)} orders.")
