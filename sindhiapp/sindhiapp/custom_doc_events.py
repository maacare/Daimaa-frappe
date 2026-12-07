import frappe
from frappe import utils
from frappe import _
from datetime import date


def sync_prescription_with_order(order_doc, new_state):
    """
    Sync prescription status with order status
    - When order is accepted (Order Accepted) → Approve the linked prescription
    - When order is cancelled → Reject the linked prescription

    Handles two linkage types:
    1. order_id field — prescriptions uploaded by customer during order placement
    2. upload_prescription field — refill prescriptions linked from cart
    """
    try:
        # --- Type 1: order_id linked prescriptions (order-time uploads) ---
        order_prescriptions = frappe.db.sql("""
            SELECT name, workflow_state
            FROM `tabUpload Prescription`
            WHERE order_id = %s
        """, order_doc.name, as_dict=True)

        for pres in order_prescriptions:
            if new_state == "Order Accepted" and pres.workflow_state != "Approved":
                frappe.db.sql("""
                    UPDATE `tabUpload Prescription`
                    SET `workflow_state` = 'Approved'
                    WHERE `name` = %s
                """, pres.name)
                frappe.logger().info(f"Prescription {pres.name} approved via order_id for order {order_doc.name}")
            elif new_state == "Cancelled" and pres.workflow_state not in ["Approved", "Rejected"]:
                frappe.db.sql("""
                    UPDATE `tabUpload Prescription`
                    SET `workflow_state` = 'Rejected',
                        `rejected_reason` = %s
                    WHERE `name` = %s
                """, (f"Order {order_doc.name} was cancelled", pres.name))
                frappe.logger().info(f"Prescription {pres.name} rejected via order_id for order {order_doc.name}")

        if order_prescriptions:
            frappe.db.commit()

        # --- Type 2: upload_prescription field (refill / cart prescription) ---
        prescription_id = order_doc.get("upload_prescription")

        # Skip if no prescription linked or if it's "NO_PRESCRIPTION" marker
        if not prescription_id or prescription_id in ["Null", "NO_PRESCRIPTION", "", None]:
            return

        # Check if prescription exists
        if not frappe.db.exists("Upload Prescription", prescription_id):
            frappe.log_error(f"Prescription {prescription_id} not found for order {order_doc.name}", "Prescription Sync")
            return

        pres_doc = frappe.get_doc("Upload Prescription", prescription_id)
        current_pres_state = pres_doc.workflow_state

        # Order Accepted → Approve Prescription (if not already approved)
        if new_state == "Order Accepted" and current_pres_state != "Approved":
            frappe.db.set_value("Upload Prescription", prescription_id, "workflow_state", "Approved")
            frappe.db.commit()
            frappe.logger().info(f"Prescription {prescription_id} approved due to order {order_doc.name} acceptance")

        # Order Cancelled → Reject Prescription (if not already rejected/approved)
        elif new_state == "Cancelled" and current_pres_state not in ["Approved", "Rejected"]:
            frappe.db.set_value("Upload Prescription", prescription_id, {
                "workflow_state": "Rejected",
                "rejected_reason": f"Order {order_doc.name} was cancelled"
            })
            frappe.db.commit()
            frappe.logger().info(f"Prescription {prescription_id} rejected due to order {order_doc.name} cancellation")

    except Exception as e:
        frappe.log_error(f"Error syncing prescription with order: {str(e)}\n{frappe.get_traceback()}", "Prescription Sync Error")


def _sync_admin_prescription_to_upload_table(order_name, customer_id):
    """
    When admin uploads a prescription on an Order from the desk side,
    create (or update) a matching Upload Prescription record so that
    cust_prescription_list returns it for the customer.

    - Creates the record only once per order (checks order_id uniqueness).
    - If a record already exists for this order_id, updates its child image.
    - Uses the prescription URL stored in tabOrder (already made public by caller).
    """
    try:
        # Get the latest prescription URL from DB (may have just been updated to public)
        prescription_url = frappe.db.sql(
            "SELECT `prescription` FROM `tabOrder` WHERE `name` = %s",
            order_name, as_dict=False
        )
        if not prescription_url or not prescription_url[0][0]:
            return
        file_url = prescription_url[0][0]

        # Check if Upload Prescription already exists for this order_id
        existing = frappe.db.sql(
            "SELECT `name` FROM `tabUpload Prescription` WHERE `order_id` = %s LIMIT 1",
            order_name, as_dict=False
        )

        if existing:
            pres_name = existing[0][0]
            # Check if child table already has this image to avoid duplicates
            already_has = frappe.db.exists("Refill Order Child Table", {
                "parent": pres_name,
                "image": file_url
            })
            if not already_has:
                pres_doc = frappe.get_doc("Upload Prescription", pres_name)
                new_child = frappe.new_doc("Refill Order Child Table")
                new_child.update({"image": file_url})
                pres_doc.append("prescription", new_child)
                pres_doc.save(ignore_permissions=True)
                frappe.db.commit()
            return

        # No existing record — create a new Upload Prescription
        pres_doc = frappe.new_doc("Upload Prescription")
        pres_doc.customer_id = customer_id
        pres_doc.prescription_details = ""
        pres_doc.days = "1"
        pres_doc.insert(ignore_permissions=True)

        frappe.db.sql("""
            UPDATE `tabUpload Prescription`
            SET `order_id` = %s, `workflow_state` = 'Pending'
            WHERE `name` = %s
        """, (order_name, pres_doc.name))
        frappe.db.commit()

        # Add image to child table
        pres_reload = frappe.get_doc("Upload Prescription", pres_doc.name)
        new_child = frappe.new_doc("Refill Order Child Table")
        new_child.update({"image": file_url})
        pres_reload.append("prescription", new_child)
        pres_reload.save(ignore_permissions=True)
        frappe.db.commit()

        frappe.logger().info(
            f"_sync_admin_prescription_to_upload_table - created {pres_doc.name} for order {order_name}"
        )
    except Exception as e:
        frappe.log_error(
            f"Failed to sync admin prescription to Upload Prescription for order {order_name}: {str(e)}",
            "Admin Prescription Sync"
        )


def order_event_stage(doc,method):
    print("calllllllllll orderrrrrr uppppppp")
    #   if doc.workflow_state == "Payment Pending" or doc.workflow_state == "Order Placed":
    #     order_item = frappe.get_list('Order Item',filters={'parent':doc.name},fields=["*"]) 
    #     order = frappe.get_doc("Order",doc.name)
    #     total_p = order.total_amount_payable
    #     total_mrp = 0
    #     total_mrp_show = 0
    #     sale_price = 0
    #     tot_sav = 0
    #     delivery_c = 0
    #     for i in order_item:
    #         multiply = float(i.product_sale_price) * float(i.product_quantity)
    #         multiply_mrp = float(i.product_mrp) * float(i.product_quantity)
    #         total_mrp += multiply
    #         total_mrp_show +=multiply_mrp
            
    #         sale_price = float(i.product_mrp) - float(i.product_sale_price)
    #         tot_sav += sale_price * float(i.product_quantity)

    #     if total_mrp == 0 :        
    #         delivery_c = 0    
    #     elif total_mrp < 199 :        
    #         delivery_c = 30
    #     # elif total_mrp < 499 :
    #     #     delivery_c = 30
    #     elif total_mrp > 199 :
    #         delivery_c = 0
    #     print("checkkkkk")

    #     # if doc.applied_coupon_code == None or doc.applied_coupon_code =="":
    #     if doc.applied_coupon_code == None or doc.applied_coupon_code == "":
    #         print("order iiiiffffff")
    #         order.delivery_charges = delivery_c
    #         to_amt_pay = round(total_mrp + delivery_c,2)
    #         order.total_amount_payable = to_amt_pay
    #         order.total_saving = round(tot_sav,2)
    #         order.discounted__amount = round(tot_sav,2)
    #         order.total_mrp = round(total_mrp_show,2)
    #         if doc.total_amount_payable != round(to_amt_pay,2) :
    #             # order.total_amount_payable = to_amt_pay
    #             # order.total_amount_payable = to_amt_pay
    #             print("saveeeeeee")
    #             # order.save()
    #     elif doc.applied_coupon_code != None or doc.applied_coupon_code != "":
    #         print("order elseeeee")
    #         cart = frappe.get_doc("Order",doc.name)
    #         cart.delivery_charges = delivery_c
    #         coupon = frappe.get_doc("Coupon Code",cart.applied_coupon_code)
    #         if coupon.offer_type == "Amount":
    #             cart.discounted__amount = coupon.amount_or_percentage + tot_sav
    #             amt = cart.total_mrp - coupon.amount_or_percentage - tot_sav
    #             to_amt_pay = amt + delivery_c
    #             if cart.total_amount_payable != to_amt_pay :
    #                 cart.total_amount_payable = to_amt_pay
    #                 cart.save()
    #         elif coupon.offer_type == "Percentage":
    #             cart = frappe.get_doc("Order",doc.name)
    #             cart.delivery_charges = delivery_c
    #             percent = cart.total_mrp * coupon.amount_or_percentage / 100
    #             if percent > coupon.maximum_discount:
    #                 cart.discounted__amount = coupon.maximum_discount + tot_sav
    #                 amt = cart.total_mrp - coupon.maximum_discount - tot_sav
    #                 to_amt_pay = amt + delivery_c
    #                 if cart.total_amount_payable != to_amt_pay :
    #                         cart.total_amount_payable = to_amt_pay
    #                         cart.save()            
    #             elif percent <= coupon.maximum_discount :
    #                 cart = frappe.get_doc("Order",doc.name)
    #                 cart.discounted__amount = percent + tot_sav
    #                 amt = cart.total_mrp - percent - tot_sav
    #                 to_amt_pay = amt + delivery_c
    #                 if cart.total_amount_payable != to_amt_pay :
    #                     cart.total_amount_payable = to_amt_pay
    #                     cart.save()

    order = frappe.get_doc("Order",doc.name)
    frappe.logger().info(f"order_event_stage - Order: {doc.name}, Payment Mode: '{order.payment_mode}', Workflow State: '{order.workflow_state}', Delivery Mode: '{order.get('delivery_mode')}'")

    # If admin has uploaded a prescription (prescription field is now set) and
    # call_customer is still 1 (meaning we were waiting for prescription), reset it to 0.
    # call_customer added via raw SQL — must use db.sql to read and set_value to write.
    if order.prescription:
        current_call_customer = frappe.db.sql(
            "SELECT `call_customer` FROM `tabOrder` WHERE `name` = %s",
            doc.name, as_dict=False
        )
        if current_call_customer and current_call_customer[0][0] == 1:
            frappe.db.set_value("Order", doc.name, "call_customer", 0)
            frappe.db.commit()
            frappe.logger().info(f"order_event_stage - call_customer reset to 0 for {doc.name} (prescription uploaded by admin)")

        # If admin uploaded prescription from desk it gets saved as private (/private/files/).
        # Convert the file to public so the app gets a usable URL (/files/).
        # Also sync to tabUpload Prescription ONLY for admin desk uploads (private files).
        # Customer-uploaded prescriptions (already public) must NOT be synced here —
        # doing so calls pres_reload.save() which can re-associate the File record away
        # from the Order, causing the form to appear "Not Saved" when admin opens it.
        if "/private/files/" in str(order.prescription):
            try:
                file_name = order.prescription.split("/private/files/")[-1]
                file_doc_name = frappe.db.get_value("File", {
                    "file_name": file_name,
                    "attached_to_doctype": "Order",
                    "attached_to_name": doc.name,
                    "is_private": 1
                }, "name")
                if file_doc_name:
                    file_obj = frappe.get_doc("File", file_doc_name)
                    file_obj.is_private = 0
                    file_obj.save(ignore_permissions=True)
                    # Frappe updates file_url on save; read it back
                    new_url = frappe.db.get_value("File", file_doc_name, "file_url")
                    frappe.db.set_value("Order", doc.name, "prescription", new_url)
                    frappe.db.commit()
                    frappe.logger().info(f"order_event_stage - prescription made public for {doc.name}: {new_url}")
            except Exception as e:
                frappe.log_error(f"Failed to make prescription public for {doc.name}: {str(e)}", "Prescription Public Convert")

            # Save admin-uploaded prescription to tabUpload Prescription (with order_id)
            # so cust_prescription_list API returns it too.
            # Use the latest public URL from DB (converted above).
            _sync_admin_prescription_to_upload_table(doc.name, order.customer_id)

    # --- Prescription validation before "Order Accepted" ---
    # p_f, call_customer, customer_priscription_call are raw SQL fields — query directly.
    if doc.workflow_state == "Order Accepted":
        row = frappe.db.sql("""
            SELECT p_f, prescription, customer_priscription_call
            FROM `tabOrder`
            WHERE name = %s
        """, doc.name, as_dict=False)

        if row:
            p_f_val = row[0][0]
            prescription_val = row[0][1]
            priscription_call_val = row[0][2]

            if str(p_f_val or "").strip() == "1":
                if not prescription_val or not str(prescription_val).strip():
                    frappe.throw(
                        msg="Please call customer and upload prescription before accepting the order",
                        title="Prescription Required"
                    )
                if int(priscription_call_val or 0) != 1:
                    frappe.throw(
                        msg="Please confirm customer call check box before accepting the order",
                        title="Action Required"
                    )

    # This runs on BOTH after_insert and on_update
    if order.workflow_state == "Payment Pending":
        should_transition = False
        reason = ""

        # For COD orders
        if order.payment_mode == "Cash On Delivery":
            should_transition = True
            reason = "COD order detected"
        # For Razorpay - only if payment is confirmed
        elif order.payment_mode == "Razorpay":
            if getattr(doc, 'razorpay_payment_status', None) in ["Captured", "Authorized"]:
                should_transition = True
                reason = "Razorpay payment completed"
        # For Pay at Store (Self Pickup) - transition immediately
        elif order.payment_mode == "Pay at Store":
            should_transition = True
            reason = "Pay at Store (self pickup) order detected"
        # Fallback: If no specific payment mode matched but it's Payment Pending, set it anyway
        elif order.payment_mode and order.payment_mode not in ["Payment Pending", ""]:
            should_transition = True
            reason = f"Unknown payment_mode '{order.payment_mode}', transitioning as fallback"

        if should_transition:
            frappe.logger().info(f"order_event_stage - {reason}, transitioning to Order Placed")
            # Use db.set_value - same as used in create_order() function at line 329
            # This directly updates the workflow_state field
            frappe.db.set_value("Order", order.name, "workflow_state", "Order Placed")
            frappe.db.commit()
            # Keep current doc object in sync so subsequent hook handlers in the same
            # after_insert cycle can read the updated state.
            doc.workflow_state = "Order Placed"
            
    cust = frappe.get_doc('Customer',doc.customer_id)
    customer = cust.full_name
    if doc.workflow_state == "Order Accepted":
        # Sync prescription status - approve if order accepted
        sync_prescription_with_order(order, "Order Accepted")
        
        notifi = frappe.new_doc('Pharma Notification')
        notifi.customer_id = doc.customer_id
        notifi.appontment_id = doc.name
        notifi.doctype_name = doc.doctype
        notifi.date = date.today()
        notifi.title = "Order Accepted"
        notifi.message = "Hi "+customer+", Your "+ doc.name +" Has Been Accepted."
        notifi.save(ignore_permissions=True)
        frappe.db.commit()
    elif doc.workflow_state == "Cancelled":
        # Sync prescription status - reject if order cancelled
        sync_prescription_with_order(order, "Cancelled")
        # Sync subscription delivery status
        from sindhiapp.subscription_api import sync_subscription_delivery_on_order_update
        sync_subscription_delivery_on_order_update(doc, "Cancelled")

        notifi = frappe.new_doc('Pharma Notification')
        notifi.customer_id = doc.customer_id
        notifi.appontment_id = doc.name
        notifi.doctype_name = doc.doctype
        notifi.date = date.today()
        notifi.title = "Order Cancelled"
        notifi.message = "Hi "+customer+", Your "+ doc.name +" Has Been Cancelled."
        notifi.save(ignore_permissions=True)
        frappe.db.commit()

        # Notify assigned rider about cancellation (admin or customer initiated)
        try:
            if doc.assigned_rider:
                rider_fcm = frappe.db.get_value("Rider", doc.assigned_rider, "fcm_token")
                if rider_fcm:
                    import json as _json
                    reason = getattr(doc, 'cancellation_reason', None) or "Order cancelled"
                    frappe.enqueue(
                        method="sindhiapp.rider.rider_order_assignment.send_fcm_notification",
                        queue="default",
                        timeout=300,
                        rider_id=doc.assigned_rider,
                        fcm_token=rider_fcm,
                        title="Order Cancelled",
                        message=f"Order has been marked as canceled. Reason: {reason}.",
                        order_payload=_json.dumps({"type": "order_cancelled", "order_id": doc.name, "reason": reason, "sent_at": str(frappe.utils.now_datetime())})
                    )
        except Exception:
            pass
    elif doc.workflow_state == "Order In Process":
        notifi = frappe.new_doc('Pharma Notification')
        notifi.customer_id = doc.customer_id
        notifi.appontment_id = doc.name
        notifi.doctype_name = doc.doctype
        notifi.date = date.today()
        notifi.title = "Order In Process"
        notifi.message = "Hi "+customer+", Your "+ doc.name +" Has Been Dispatched."
        notifi.save(ignore_permissions=True)
        frappe.db.commit()
    elif doc.workflow_state == "Out For Delivery":
        notifi = frappe.new_doc('Pharma Notification')
        notifi.customer_id = doc.customer_id
        notifi.appontment_id = doc.name
        notifi.doctype_name = doc.doctype
        notifi.date = date.today()
        notifi.title = "Out For Delivery"
        # notifi.message = "Hi "+customer+", Your "+ doc.name +" Has Been Out For Delivery."
        notifi.message = "Hi "+customer+", Your "+ doc.name +" Is Out For Delivery."
        notifi.save(ignore_permissions=True)
        frappe.db.commit()
    elif doc.workflow_state == "Delivered":
        # Sync subscription delivery status
        from sindhiapp.subscription_api import sync_subscription_delivery_on_order_update
        sync_subscription_delivery_on_order_update(doc, "Delivered")

        notifi = frappe.new_doc('Pharma Notification')
        notifi.customer_id = doc.customer_id
        notifi.appontment_id = doc.name
        notifi.doctype_name = doc.doctype
        notifi.date = date.today()
        notifi.title = "Delivered"
        notifi.message = "Hi "+customer+", Your "+ doc.name +" Has Been Delivered."
        notifi.save(ignore_permissions=True)
        frappe.db.commit()
    elif doc.workflow_state == "Order Placed":
        if(doc.use_maa_coins):
            from frappe.utils import formatdate, get_datetime, getdate, nowdate, add_days
            wallet_transaction_for_orders = frappe.get_all("MAA Coins Transaction",filters={"reference_doctype":"Order","reference_docname":doc.name,"transaction_type":"Debit"})
            if(len(wallet_transaction_for_orders) == 0):
                coin_wallet_acc_referred = frappe.db.get_value('MAA Coins Wallet',{'customer': doc.customer_id},'name')
                cashback_coins_added = frappe.get_doc({
                        "doctype": "MAA Coins Transaction",
                        "coins_wallet": coin_wallet_acc_referred,
                        "transaction_type": "Debit",
                        "transaction_method": "Settle in Order",
                        "transaction_coins": doc.maa_coins,
                        "unused_coins": 0,
                        "transaction_date": nowdate(),
                        "reference_doctype": "Order",
                        "reference_docname": doc.name
                    })
                cashback_coins_added.insert()

def update_payment_received_orders():
    orders = frappe.get_all("Order",filters=[["order_date","<","2024-12-25"]],fields=["*"],order_by="creation asc")
    for order in orders:
        print(order.name, order.order_date)
        frappe.db.set_value("Order",order["name"],"payment_received",1)


def recalculate_rider_overall_rating(doc, method):
    """
    Triggered on Order Feedback after_insert / on_update.
    Recalculates the overall_rating for the rider who was assigned
    to the order referenced by this feedback.

    Formula: AVG(rating) of all Order Feedback records whose order_id
    maps to an Order assigned to that rider.
    """
    try:
        # Find the rider assigned to this order
        rider_id = frappe.db.get_value("Order", doc.order_id, "assigned_rider")
        if not rider_id:
            return  # Order has no rider yet (e.g. cancelled before assignment)

        # Calculate average rating across all rated orders for this rider
        result = frappe.db.sql(
            """
            SELECT ROUND(AVG(ofb.rating), 2) AS avg_rating
            FROM `tabOrder Feedback` ofb
            INNER JOIN `tabOrder` o ON o.name = ofb.order_id
            WHERE o.assigned_rider = %s
            """,
            rider_id,
            as_dict=True,
        )
        avg_rating = (result[0].get("avg_rating") or 0) if result else 0

        frappe.db.set_value("Rider", rider_id, "overall_rating", avg_rating, update_modified=False)
        frappe.db.commit()

    except Exception as e:
        frappe.logger().error(
            f"recalculate_rider_overall_rating: failed for order {doc.order_id} — {e}"
        )

