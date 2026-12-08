import frappe, json ,datetime ,requests
import razorpay
import string
import random

id = "rzp_live_Yis9KRfBD79GMi"
# rzp_test_TlgOgUAU1KcKcm
secret = "qCBc2xK3HxOljDA08q3KcTUu"
#   mkNaPAfh1pFoVWQmOM5Xv5GG
webhook_secret = "sindhi@app^%^&%_&)*^&&*(^hsdvsmfuydgs$^%$^&R%$bdfsfgsflfsd.*^%jhg"


@frappe.whitelist()
def get_payment_details_from_rz(paymentId,order_id):
    client = razorpay.Client(auth=(id, secret))

    payment_detail = client.payment.fetch(paymentId)
    print(payment_detail)
    #test 6
    # return payment_detail
    if(payment_detail["status"] == "captured"):
        frappe.msgprint(
            msg='Latest payment status for this transaction is captured',
            title='Payment Status',
        )
        order = frappe.get_doc("Order",order_id)
        order.razorpay_payment_status = "Captured"
        order.save(ignore_permissions=True)
        return payment_detail["status"]
    if(payment_detail["status"] == "authorized"):
        frappe.msgprint(
            msg='Latest payment status for this transaction is captured',
            title='Payment Status',
        )
        order = frappe.get_doc("Order",order_id)
        order.razorpay_payment_status = "Authorized"
        order.save(ignore_permissions=True)
        return payment_detail["status"]
    
    frappe.msgprint(
        msg='Latest payment status for this transaction is ' + payment_detail.status,
        title='Payment Status',
    )

@frappe.whitelist(allow_guest=True)
def handle_webhook_response(**kwargs):
    print("=========EVENT RECEIVED FROM WEBHOOK==============")
    event = frappe._dict(kwargs)
    print(event)
    client = razorpay.Client(auth=(id, secret))
    razorpay_signature = frappe.request.headers.get("X-Razorpay-Signature")
    try:
        client.utility.verify_webhook_signature(frappe.request.get_data(as_text=True), razorpay_signature, webhook_secret)
    except Exception:
        frappe.log_error(message="Invalid Razorpay webhook signature", title="Razorpay Webhook Error")
        return False

    
    if(event.entity == "event"):
        try:
            
            if(event.event == "payment.authorized"):
                auth_payment = event.payload["payment"]["entity"]
                orders = frappe.get_all("Order",filters={"rzp_order_id":auth_payment.get("order_id")}) if auth_payment.get("order_id") else []
                if(len(orders) > 0):
                    order = frappe.get_doc("Order",orders[0]['name'])
                    if(order.razorpay_payment_status == "Captured"):
                        pass
                    else:
                        order.razorpay_payment_status = "Authorized"
                    order.save(ignore_permissions=True)
            if(event.event == "payment.captured"):
                payment = event.payload["payment"]["entity"]
                rzp_order_id = payment.get("order_id")
                orders = frappe.get_all("Order",filters={"rzp_order_id":rzp_order_id}) if rzp_order_id else []
                if not orders:
                    orders = frappe.get_all("Order",filters={"name":(payment.get("notes") or {}).get("order_id")})
                if(len(orders) > 0):
                    frappe.local.login_manager.login_as("Administrator")
                    order = frappe.get_doc("Order",orders[0]['name'])
                    order.razorpay_payment_status = "Captured"
                    order.workflow_state = "Order Placed"
                    order.save(ignore_permissions=True)
                elif rzp_order_id:
                    # Payment captured but the app never confirmed (e.g. network failure): create the order
                    _create_order_from_webhook(rzp_order_id, payment.get("id"))

            return True
        except Exception as e:
            print(e)
            return False
        
        
def _create_order_from_webhook(rzp_order_id, rzp_payment_id):
    """Build order params from the Razorpay order notes and create the Order."""
    client = razorpay.Client(auth=(id, secret))
    notes = client.order.fetch(rzp_order_id).get("notes") or {}
    if not notes.get("cart_id"):
        frappe.log_error(message=f"No cart_id in notes for {rzp_order_id}", title="Razorpay Webhook Error")
        return
    frappe.set_user("Administrator")
    result = _create_order_from_razorpay(
        cart_id=notes.get("cart_id"),
        order_date=notes.get("order_date"),
        address_id=notes.get("address_id"),
        delivery_time=notes.get("delivery_time"),
        delivery_date=notes.get("delivery_date"),
        razorpay_payment_id=rzp_payment_id,
        razorpay_order_id=rzp_order_id,
        prescription=notes.get("prescription") or "[]",
        delivery_type=notes.get("delivery_type", ""),
        call_customer=int(notes.get("call_customer") or 0),
        p_f=int(notes.get("p_f") or 0),
        customer_id=notes.get("customer_id"),
    )
    if result.get("status") != "success":
        frappe.log_error(message=f"Webhook order creation failed for {rzp_order_id}: {result}", title="Razorpay Webhook Error")


@frappe.whitelist()
def get_rzp_order_id_by_order(order_id):
    try:
        order = frappe.get_doc("Order",order_id)
        return order.rzp_order_id
    except Exception as e:
        return {"error":"There is some error"}


def razorpay_payment_has_refund(payment_id):
    """True if Razorpay already has at least one refund for this payment.
    Raises on API error, so callers do not refund blindly when the check fails."""
    client = razorpay.Client(auth=(id, secret))
    res = client.get(f"/payments/{payment_id}/refunds", {})
    return bool((res or {}).get("count") or (res or {}).get("items"))


def refund_razorpay_payment(order_doc, refund_amount):
    """
    Initiate a partial or full refund on Razorpay for the given order.

    Args:
        order_doc: The Order frappe document (must have rzp_payment_id)
        refund_amount: Amount to refund in INR (not paise)

    Returns:
        dict with refund status and details, or None if not applicable
    """
    payment_id = getattr(order_doc, "rzp_payment_id", None) or order_doc.get("rzp_payment_id")
    if not payment_id:
        frappe.logger("payments").info(
            f"Order {order_doc.name}: No Razorpay payment ID found, skipping Razorpay refund"
        )
        return None

    if refund_amount <= 0:
        return None

    try:
        client = razorpay.Client(auth=(id, secret))
        amount_in_paise = int(round(float(refund_amount) * 100))
        refund = client.payment.refund(payment_id, amount_in_paise, {
            "notes": {
                "order_id": order_doc.name,
                "reason": "Order cancelled by customer"
            }
        })
        frappe.logger("payments").info(
            f"Order {order_doc.name}: Razorpay refund initiated - refund_id: {refund.get('id')}, "
            f"amount: {refund_amount}, status: {refund.get('status')}"
        )
        return {
            "refund_id": refund.get("id"),
            "amount": refund_amount,
            "status": refund.get("status", "processed")
        }
    except Exception as e:
        frappe.log_error(
            f"Razorpay refund failed for Order {order_doc.name}, payment {payment_id}: {str(e)}",
            "Razorpay Refund Error"
        )
        return {"error": str(e), "amount": refund_amount, "status": "failed"}



@frappe.whitelist()
def add_rz_params_to_order(cart_id, order_date, address_id, delivery_time, delivery_date,
                           razorpay_payment_id, razorpay_order_id, razorpay_signature, prescription="[]", delivery_type="", call_customer=0, p_f=0, child_customer_id=None, customer_id=None):
    """
    After successful Razorpay payment, verify signature and create Order document.
    Called by the app after the user pays. The Razorpay webhook also creates the
    order (via _create_order_from_razorpay) if this call never reaches the server.
    """
    client = razorpay.Client(auth=(id, secret))

    # Verify Razorpay signature
    try:
        client.utility.verify_payment_signature({
            'razorpay_order_id': razorpay_order_id,
            'razorpay_payment_id': razorpay_payment_id,
            'razorpay_signature': razorpay_signature
        })
    except:
        frappe.log_error(message="Invalid Razorpay signature", title="Razorpay Payment Error")
        return {"status": "error", "message": "Payment verification failed. Invalid signature."}

    return _create_order_from_razorpay(
        cart_id, order_date, address_id, delivery_time, delivery_date,
        razorpay_payment_id, razorpay_order_id, razorpay_signature, prescription,
        delivery_type, call_customer, p_f, child_customer_id, customer_id
    )


def _create_order_from_razorpay(cart_id, order_date, address_id, delivery_time, delivery_date,
                                razorpay_payment_id, razorpay_order_id, razorpay_signature="",
                                prescription="[]", delivery_type="", call_customer=0, p_f=0,
                                child_customer_id=None, customer_id=None):
    """
    Create the Order for a verified Razorpay payment. NOT whitelisted: callers must
    have verified the payment (payment signature or webhook signature) first.
    Idempotent per razorpay_order_id, so the app call and the webhook can both run.
    """
    from frappe.utils.synchronization import filelock
    with filelock("rzp_order_" + str(razorpay_order_id), timeout=60):
        # End the current transaction so we see an order committed by a concurrent request
        frappe.db.commit()
        existing = frappe.db.get_value(
            "Order", {"rzp_order_id": razorpay_order_id},
            ["name", "total_amount_payable", "workflow_state", "delivery_time"], as_dict=True
        )
        if existing:
            return {
                "status": "success",
                "order_id": existing.name,
                "amount": existing.total_amount_payable,
                "rzp_order_id": razorpay_order_id,
                "rzp_payment_id": razorpay_payment_id,
                "workflow_state": existing.workflow_state,
                "is_cancellable": 0 if existing.delivery_time == "30 Min Delivery" else 1
            }
        return _create_order_locked(
            cart_id, order_date, address_id, delivery_time, delivery_date,
            razorpay_payment_id, razorpay_order_id, razorpay_signature, prescription,
            delivery_type, call_customer, p_f, child_customer_id, customer_id
        )


def _create_order_locked(cart_id, order_date, address_id, delivery_time, delivery_date,
                         razorpay_payment_id, razorpay_order_id, razorpay_signature="",
                         prescription="[]", delivery_type="", call_customer=0, p_f=0,
                         child_customer_id=None, customer_id=None):
    # App sends CHILD-xxx as customer_id (same param used in all APIs)
    # Promote it to child_customer_id so all downstream logic works
    if not child_customer_id and customer_id and str(customer_id).upper().startswith('CHILD-'):
        child_customer_id = customer_id
    client = razorpay.Client(auth=(id, secret))

    # If delivery_type not passed, fetch from Razorpay order notes
    if not delivery_type or not call_customer:
        try:
            rzp_order = client.order.fetch(razorpay_order_id)
            notes = rzp_order.get("notes") or {}
            if not delivery_type:
                delivery_type = notes.get("delivery_type", "")
            if not call_customer:
                call_customer = int(notes.get("call_customer", 0))
            if not p_f:
                p_f = int(notes.get("p_f", 0))
        except Exception:
            pass

    # Extract prescription data for use after order insert.
    # Two cases sent by app:
    #   Case 1 — new upload:  [{"filedata": "<base64>"}]
    #   Case 2 — saved list:  [{"prescription_id": "UPres23785"}]
    pending_prescription_filedata = None   # used for Case 1
    saved_prescription_url = None          # used for Case 2
    if prescription and len(prescription) > 17:
        try:
            prescri = json.loads(prescription)
            for p in prescri:
                if p.get('filedata'):
                    pending_prescription_filedata = p['filedata']
                    break
                elif p.get('prescription_id'):
                    # Fetch the first image URL from the saved prescription's child table
                    saved_pres_id = p['prescription_id']
                    saved_images = frappe.db.get_list(
                        "Refill Order Child Table",
                        filters={"parent": saved_pres_id},
                        fields=["image"],
                        order_by="idx asc",
                        limit=1
                    )
                    if saved_images and saved_images[0].get('image'):
                        saved_prescription_url = saved_images[0]['image']
                    frappe.logger("payments").info(
                        f"Prescription from saved list: {saved_pres_id} → {saved_prescription_url}"
                    )
                    break
        except Exception as e:
            frappe.logger("payments").warning(f"Could not parse prescription: {str(e)}")

    try:
        # Get cart data
        active_data = frappe.get_list('Active Cart', filters={'name': cart_id}, fields={"*"})
        from sindhiapp.stock_utils import drop_invisible_items
        raw_cart_items = frappe.get_list('Active Cart Item', filters={'parent': cart_id}, fields={"*"})
        active_item = drop_invisible_items(raw_cart_items)
        if len(active_item) != len(raw_cart_items) and active_item and active_data:
            # invisible items were left out: make the live cart totals match (snapshot, if any, overrides below)
            from sindhiapp.api import active_cart_amounts
            active_cart_amounts(frappe.get_doc('Active Cart', cart_id), "update")
            frappe.db.commit()
            active_data = frappe.get_list('Active Cart', filters={'name': cart_id}, fields={"*"})
        address = frappe.get_list("Address", filters={'name': address_id}, fields={"*"})

        # Orders for a Razorpay payment are built from the cart frozen when payment started,
        # so items flagged out of stock (or cart edits) afterwards do not change what was paid for.
        # No snapshot (payment started before this feature) keeps the live-cart behaviour.
        from sindhiapp.stock_utils import load_cart_snapshot
        snapshot = load_cart_snapshot(razorpay_order_id)
        if snapshot:
            active_item = snapshot["items"]
            if len(active_data) != 0:
                active_data = [frappe._dict({**active_data[0], **snapshot["cart"]})]

        if len(active_item) == 0:
            return {"status": "error", "message": "Cart is empty"}

        if len(active_data) == 0:
            return {"status": "error", "message": "Cart not found"}

        if len(address) == 0:
            return {"status": "error", "message": "Address not found"}

        cart = active_data[0]
        addr = address[0]

        # Auto-detect child customer from address (no app-side parameter needed)
        # When child books, address_id = CHILD-xxx-AddressType, stored as default_address in tabChild Customer
        if not child_customer_id and address_id:
            detected_child = frappe.db.get_value('Child Customer', {'default_address': address_id}, 'name')
            if detected_child:
                child_customer_id = detected_child

        # Check urgent delivery
        is_urgent = int(cart.get("urgent_delivery") or 0) == 1
        final_delivery_time = "30 Min Delivery" if is_urgent else delivery_time

        # Handle coupon code
        if cart.get("applied_coupon_code"):
            try:
                cust = frappe.get_doc("Customer", cart["customer_id"])
                cust.append("table", {"coupon_code": cart["applied_coupon_code"], "status": "Success"})
                cust.save()
            except Exception as e:
                frappe.logger("payments").warning(f"Could not update customer coupon: {str(e)}")

        # Create Order document with "Order Placed" status (payment already verified)
        # Resolve child customer name and mobile if order is placed for a child
        # Validates that the child_customer_id actually exists in tabChild Customer
        child_name_override = None
        child_mobile_override = None
        child_doc_found = False
        if child_customer_id and str(child_customer_id).upper().startswith('CHILD-'):
            child_doc = frappe.db.get_value(
                'Child Customer', child_customer_id,
                ['first_name', 'last_name', 'phone_number'],
                as_dict=True
            )
            if child_doc:
                child_doc_found = True
                child_name_override = ((child_doc.get('first_name') or '') + ' ' + (child_doc.get('last_name') or '')).strip()
                child_mobile_override = child_doc.get('phone_number') or None

        new_doc = frappe.new_doc('Order')
        new_doc.customer_id = cart["customer_id"]
        new_doc.customer_name = child_name_override if child_name_override else cart.get("customer_name", "")
        new_doc.customer_mobno = child_mobile_override if child_mobile_override else cart.get("customer_mob_no", "")
        # Sync contact_number from Customer
        contact_num = frappe.db.get_value("Customer", cart["customer_id"], "contact_number")
        if contact_num:
            new_doc.contact_number = contact_num
        new_doc.order_date = order_date
        new_doc.address = address_id
        new_doc.types = addr.get('address_type', "")
        new_doc.area_master = addr.get('area_master', "")
        new_doc.address_title = addr.get('address_title', "")
        new_doc.address_line1 = addr.get('address_title', "")
        new_doc.address_line2 = addr.get('address_line2', "")
        new_doc.flat_number = addr.get('flat_number', "")
        new_doc.lane_number = addr.get('lane_number', "")
        new_doc.city = addr.get('city', "")
        new_doc.pincode = addr.get('pincode', "")
        new_doc.state = addr.get('state', "")
        new_doc.payment_mode = "Razorpay"
        new_doc.total_gst_applied = cart.get("total_gst_applied", 0)
        new_doc.total_mrp = round(cart.get("total_mrp", 0))
        new_doc.total_saving = round(cart.get("total_saving", 0))
        # Gross (pre-wallet) payable from the cart. total_amount_payable is
        # stored NET below, after the wallet amount is known.
        _gross_payable = round(cart.get("total_amount_payable", 0))

        # CRITICAL: Set wallet_amount if wallet was used (read from Razorpay order notes)
        wallet_used = 0
        try:
            rzp_order_w = client.order.fetch(razorpay_order_id)
            notes_w = rzp_order_w.get("notes") or {}
            wallet_used = frappe.utils.flt(notes_w.get("wallet_used", 0))
            if wallet_used > 0:
                frappe.logger("payments").info(f"Wallet amount from Razorpay notes: {wallet_used}")
        except Exception as e:
            frappe.logger("payments").warning(f"Could not fetch Razorpay order notes: {str(e)}")
            wallet_used = frappe.utils.flt(cart.get("wallet_used", 0))

        if wallet_used > 0:
            new_doc.wallet_amount = wallet_used
            frappe.logger("payments").info(f"Order wallet_amount set to: {wallet_used}")

        # Store total_amount_payable NET of wallet, consistent with the COD path
        # and the system-wide convention (readers no longer re-subtract wallet).
        new_doc.total_amount_payable = max(0, _gross_payable - wallet_used)

        if cart.get("use_maa_coins") == 1:
            new_doc.use_maa_coins = cart["use_maa_coins"]
            new_doc.maa_coins = round(int(cart.get("maa_coins", 0)))

        new_doc.applied_coupon_code = cart.get("applied_coupon_code", "")
        new_doc.discounted_amount = round(cart.get("discounted__amount", 0))
        new_doc.delivery_charges = cart.get("delivery_charges", 0)
        new_doc.upload_prescription = cart.get("upload_prescription_id", "")
        new_doc.delivery_date = delivery_date
        new_doc.delivery_time = final_delivery_time
        new_doc.delivery_type = delivery_type
        # call_customer, p_f, prescription saved via set_value after insert (raw SQL fields)

        # Set Razorpay details
        new_doc.rzp_order_id = razorpay_order_id
        new_doc.rzp_payment_id = razorpay_payment_id
        new_doc.rzp_signature = razorpay_signature
        new_doc.razorpay_payment_status = "Captured"

        # Add order items
        for item in active_item:
            product_m = frappe.get_doc('Product Master', item["product_id"])
            new_child = frappe.new_doc("Order Item")
            if item.get('packing_unit_master'):
                new_child.update({
                    'product_id': item["product_id"],
                    'product_quantity': item["product_quantity"],
                    'product_name': item["product_name"],
                    'product_mrp': item["product_mrp"],
                    'product_sale_price': item["product_sale_price"],
                    'sales_percentage': item.get('sales_percentage') or product_m.sales_percentage or 0,
                    'product_image': item.get("product_image", ""),
                    'unit_master': item.get('unit_master', ""),
                    'packing_unit_master': item.get('packing_unit_master', ""),
                    'loose_medicine': item.get('loose_medicine', 0)
                })
            else:
                new_child.update({
                    'product_id': item["product_id"],
                    'product_quantity': item["product_quantity"],
                    'product_name': item["product_name"],
                    'product_mrp': item["product_mrp"],
                    'product_sale_price': item["product_sale_price"],
                    'sales_percentage': item.get('sales_percentage') or product_m.sales_percentage or 0,
                    'product_image': item.get("product_image", ""),
                    'unit_master': product_m.unit_master,
                    'packing_unit_master': product_m.packing_unit_master,
                    'loose_medicine': item.get('loose_medicine', 0)
                })
            new_doc.append("item", new_child)

        # Insert order (triggers after_insert hook but NOT create_rp_order_id since we already have Razorpay IDs)
        new_doc.insert(ignore_permissions=True)

        # Save call_customer, p_f, child_customer_id, customer_name, customer_mob_no via set_value.
        # Must happen AFTER insert because Frappe's fetch_from auto-fills customer_name from the
        # Customer link during insert, overwriting pre-insert values.
        # Also: DB column is customer_mob_no — set_value uses exact DB column, guaranteed to work.
        frappe.db.set_value("Order", new_doc.name, "call_customer", int(call_customer) if call_customer else 0)
        frappe.db.set_value("Order", new_doc.name, "p_f", int(p_f) if p_f else 0)
        if child_doc_found:
            frappe.db.set_value("Order", new_doc.name, "customer_name", child_name_override)
            frappe.db.set_value("Order", new_doc.name, "customer_mob_no", child_mobile_override)
            frappe.db.set_value("Order", new_doc.name, "child_customer_id", child_customer_id)

        # Upload prescription image and link it to this Order
        if pending_prescription_filedata:
            try:
                import base64 as _b64
                from frappe.utils.file_manager import save_file as _save_file
                filedata_str = pending_prescription_filedata
                if ',' in filedata_str:
                    filedata_str = filedata_str.split(',')[1]
                file_content = _b64.b64decode(filedata_str)
                _rname = ''.join(random.choice(string.ascii_letters) for _ in range(8)) + ".png"
                file_doc = _save_file(
                    fname=_rname,
                    content=file_content,
                    dt="Order",
                    dn=new_doc.name,
                    is_private=0
                )
                if file_doc and file_doc.file_url:
                    frappe.db.set_value("Order", new_doc.name, "prescription", file_doc.file_url)
                    frappe.logger("payments").info(f"Prescription saved for {new_doc.name}: {file_doc.file_url}")
                    from sindhiapp.custom_api import _create_upload_prescription_for_order
                    _create_upload_prescription_for_order(new_doc.name, new_doc.customer_id, pending_prescription_filedata)
            except Exception as pres_err:
                frappe.log_error(f"Prescription upload failed for {new_doc.name}: {str(pres_err)}", "Razorpay Order Creation")

        # Saved prescription selected from list — set URL directly, no re-upload needed
        elif saved_prescription_url:
            try:
                frappe.db.set_value("Order", new_doc.name, "prescription", saved_prescription_url)
                frappe.logger("payments").info(
                    f"Saved prescription URL set for {new_doc.name}: {saved_prescription_url}"
                )
            except Exception as pres_err:
                frappe.log_error(
                    f"Failed to set saved prescription URL for {new_doc.name}: {str(pres_err)}",
                    "Razorpay Order Creation"
                )

        frappe.db.commit()

        # CRITICAL FIX: Reload document to get fresh timestamp from DB
        # This prevents TimestampMismatchError when webhook processes simultaneously (UAT multi-worker scenario)
        new_doc.reload()

        # Re-set wallet_amount after reload because reload might clear the in-memory value
        if wallet_used > 0:
            new_doc.wallet_amount = wallet_used

        # Set workflow state to "Order Placed" directly (payment already captured)
        new_doc.workflow_state = "Order Placed"
        new_doc.save(ignore_permissions=True, ignore_version=True)
        frappe.db.commit()

        # Clear cart
        for c in active_item:
            frappe.db.delete('Active Cart Item', c["name"])

        cart_data = frappe.get_doc('Active Cart', cart_id)
        cart_data.applied_coupon_code = ""
        cart_data.discounted__amount = 0
        cart_data.delivery_charges = 0
        cart_data.total_gst_applied = 0
        cart_data.use_maa_coins = 0
        cart_data.maa_coins = 0
        cart_data.total_mrp = 0
        cart_data.total_saving = 0
        cart_data.total_amount_payable = 0
        cart_data.upload_prescription_id = "Null"
        cart_data.call_done = 0
        cart_data.urgent_delivery = 0
        cart_data.save()

        return {
            "status": "success",
            "order_id": new_doc.name,
            "amount": new_doc.total_amount_payable,
            "rzp_order_id": razorpay_order_id,
            "rzp_payment_id": razorpay_payment_id,
            "workflow_state": new_doc.workflow_state,
            "is_cancellable": 0 if final_delivery_time == "30 Min Delivery" else 1
        }

    except Exception as e:
        frappe.log_error(message=str(e), title="Razorpay Order Creation Error")
        return {"status": "error", "message": str(e)}




def create_rp_order_id(doc,method):
    # Skip if Razorpay order already exists (created by new payment flow)
    if doc.rzp_order_id:
        print(f"Razorpay order already exists: {doc.rzp_order_id}, skipping creation")
        return

    if doc.payment_mode == "Razorpay":
        client = razorpay.Client(auth=(id, secret))

        DATA = {
            "amount": doc.total_amount_payable * 100,
            "currency": "INR",
            "receipt": doc.name,
            "notes": {
                "customer_id": doc.customer_id,
                "customer_name": doc.customer_name,
                "customer_mob_no": doc.customer_mobno,
                "order_id": doc.name
            }
        }

        order = client.order.create(data=DATA)
        if(order):
            doc.rzp_order_id = order["id"]
            print(doc.rzp_order_id)
        
        doc.save(ignore_permissions = True)



# #code for PhonePe
# from phonepe.sdk.pg.payments.v1.payment_client import PhonePePaymentClient
# from phonepe.sdk.pg.env import Env
# from phonepe.sdk.pg.payments.v1.models.request.pg_pay_request import PgPayRequest


# merchant_id = "M1UNKOUJ6AIF"  
# salt_key = "aa96cec4-93f2-4e72-92bb-ac485d1ca24d"  
# salt_index = 1 
# env = Env.PROD # Change to Env.PROD when you go live

# import uuid
# def make_request_body(base64_payload):
#     request_body = {
#         "request": base64_payload
#     }
#     data_json = json.dumps(request_body)
#     return data_json

# @frappe.whitelist()
# def get_phonepe_url(order_id):
#     import uuid  
#     from phonepe.sdk.pg.payments.v1.models.request.pg_pay_request import PgPayRequest
#     from phonepe.sdk.pg.payments.v1.payment_client import PhonePePaymentClient
#     from phonepe.sdk.pg.env import Env
#     order = frappe.get_doc("Order",order_id)

#     # amount = order.total_amount_payable
#     amount = 500
#     salt_index = 1 # Updated with your Salt Index  
#     env = Env.PROD  
#     should_publish_events = True  
#     phonepe_client = PhonePePaymentClient(merchant_id, salt_key, salt_index, env, should_publish_events)

#     unique_transcation_id = str(uuid.uuid4())[:-2]
#     ui_redirect_url = "https://google.com"  
#     s2s_callback_url = "https://payallelectrics.requestcatcher.com/" 
#     amount = 100  # 1 rupee, 100 paise  
#     id_assigned_to_user_by_merchant = "server"  
#     pay_page_request = PgPayRequest.pay_page_pay_request_builder(merchant_transaction_id=unique_transcation_id,  
#                                                                 amount=amount,  
#                                                                 merchant_user_id=id_assigned_to_user_by_merchant,  
#                                                                 callback_url=s2s_callback_url,  
#                                                                 redirect_url=ui_redirect_url)  
#     pay_page_response = phonepe_client.pay(pay_page_request)  
#     pay_page_url = pay_page_response.data.instrument_response.redirect_info.url
#     # print(pay_page_url)
#     return pay_page_url

# def dict_to_json_string(data: dict):
#         return "" if len(data) == 0 else json.dumps(data)

# def base64_encode(data: str):
#     return base64.b64encode(data.encode("ascii")).decode()

# def encode_request_body(body: dict):
#     payload_string = dict_to_json_string(body)
#     return dict_to_json_string({"request": base64_encode(payload_string)})

# def calculate_x_verify_hash(b64, endpoint, salt_key, salt_index):
#     to_ascii_string = str(b64) + endpoint + salt_key
#     to_sha256_string = to_ascii_string.encode("ascii")
#     sha256_string = hashlib.sha256(to_sha256_string).hexdigest()
#     return f"{sha256_string}###{salt_index}"

# def generate_x_verify_header(body: dict, endpoint: str, salt_key: str, salt_index: int):
#     payload_string = dict_to_json_string(data=body)
#     base64_payload = base64.b64encode(payload_string.encode("ascii")).decode()
#     return calculate_x_verify_hash(base64_payload, endpoint, salt_key, salt_index)

# @frappe.whitelist()
# def get_phonepe_request(order_id="Order-1186"):
#     unique_transcation_id = str(uuid.uuid4())[:-2]
#     order = frappe.get_doc("Order",order_id)
#     order.phone_pe_transaction_id = order_id
#     order.save(ignore_permissions=True)
#     s2s_callback_url = "https://demo10.vcto.in/api/method/sindhiapp.payments.callback_for_phonepe"  
#     amount = int(order.total_amount_payable * 100)  # 1 rupee, 100 paise  
#     id_assigned_to_user_by_merchant = "11"  

#     request_payload = {
#         "merchantId": merchant_id,
#         "merchantTransactionId": order_id,
#         "merchantUserId": "11",
#         "amount": amount,
#         "callbackUrl": s2s_callback_url,
#         "mobileNumber": "9111699262",
#         "paymentInstrument": {
#             "type": "PAY_PAGE"
#         }
#     }
    
#     request = encode_request_body(request_payload)
#     XVERIFY = generate_x_verify_header(request_payload,"/pg/v1/pay",salt_key,1)
#     return request, XVERIFY
    # base64_payload = make_base64(request_payload)
    # verification_str = base64_payload + \
    #     "/pg-sandbox/pg/v1/pay" + "1"
    # # phonepe_client = PhonePePaymentClient(merchant_id=merchant_id, salt_key=salt_key, salt_index=salt_index, env=env)
    # X_VERIFY = make_hash(verification_str) + "###" + "1"

    # data = make_request_body(base64_payload)

    # print(data)

    # print(X_VERIFY)

    # return data,X_VERIFY
    # pay_page_request = PgPayRequest.pay_page_pay_request_builder(merchant_transaction_id=unique_transcation_id,  
    #                                                             amount=amount,  
    #                                                             merchant_user_id=id_assigned_to_user_by_merchant,  
    #                                                             callback_url=s2s_callback_url,  
    #                                                             redirect_url=ui_redirect_url)
    # print(pay_page_request.__dict__)
    # pay_page_response = phonepe_client.pay(pay_page_request)
    # print(pay_page_response.__dict__)
    # return pay_page_request

import hashlib
import base64

def make_base64(json_obj):
    json_str = json.dumps(json_obj, separators=(',', ':'))  # compact encoding
    return base64.urlsafe_b64encode(bytes(json_str, "utf-8")).decode("utf-8")

def make_hash(input_str):
    m = hashlib.sha256()
    m.update(input_str.encode())
    return m.hexdigest()

# @frappe.whitelist(allow_guest=True)
# def callback_for_phonepe():
#     print(frappe.request)
#     X_verify = frappe.request.headers.get("X-Verify")
#     print(X_verify)
#     response = frappe.form_dict.response
#     responsess = '{"response": "'+ response +'"}''
    print(response)
#     # res = {"response":"eyJzdWNjZXNzIjp0cnVlLCJjb2RlIjoiUEFZTUVOVF9TVUNDRVNTIiwibWVzc2FnZSI6IllvdXIgcGF5bWVudCBpcyBzdWNjZXNzZnVsLiIsImRhdGEiOnsibWVyY2hhbnRJZCI6IlBHVEVTVFBBWVVBVCIsIm1lcmNoYW50VHJhbnNhY3Rpb25JZCI6IjZkZjdhODIwLWRjMDktNDRjNC05ZDljLTgxZGUwZjc1MjU2NyIsInRyYW5zYWN0aW9uSWQiOiJUMjQwMjIxMTkyODMyNDU2OTYxNzY3NSIsImFtb3VudCI6MTAwMCwic3RhdGUiOiJDT01QTEVURUQiLCJyZXNwb25zZUNvZGUiOiJTVUNDRVNTIiwicGF5bWVudEluc3RydW1lbnQiOnsidHlwZSI6Ik5FVEJBTktJTkciLCJwZ1RyYW5zYWN0aW9uSWQiOiIxOTk1NDY0NzczIiwicGdTZXJ2aWNlVHJhbnNhY3Rpb25JZCI6IlBHMjIxMjI5MTYwNzA4MzM0NDkzNDMwMCIsImJhbmtUcmFuc2FjdGlvbklkIjpudWxsLCJiYW5rSWQiOiIifX19"}
#     # response = '{"response":"eyJzdWNjZXNzIjp0cnVlLCJjb2RlIjoiUEFZTUVOVF9TVUNDRVNTIiwibWVzc2FnZSI6IllvdXIgcGF5bWVudCBpcyBzdWNjZXNzZnVsLiIsImRhdGEiOnsibWVyY2hhbnRJZCI6IlBHVEVTVFBBWVVBVCIsIm1lcmNoYW50VHJhbnNhY3Rpb25JZCI6IjZkZjdhODIwLWRjMDktNDRjNC05ZDljLTgxZGUwZjc1MjU2NyIsInRyYW5zYWN0aW9uSWQiOiJUMjQwMjIxMTkyODMyNDU2OTYxNzY3NSIsImFtb3VudCI6MTAwMCwic3RhdGUiOiJDT01QTEVURUQiLCJyZXNwb25zZUNvZGUiOiJTVUNDRVNTIiwicGF5bWVudEluc3RydW1lbnQiOnsidHlwZSI6Ik5FVEJBTktJTkciLCJwZ1RyYW5zYWN0aW9uSWQiOiIxOTk1NDY0NzczIiwicGdTZXJ2aWNlVHJhbnNhY3Rpb25JZCI6IlBHMjIxMjI5MTYwNzA4MzM0NDkzNDMwMCIsImJhbmtUcmFuc2FjdGlvbklkIjpudWxsLCJiYW5rSWQiOiIifX19"}'
#     phonepe_client = PhonePePaymentClient(merchant_id=merchant_id, salt_key=salt_key, salt_index=salt_index, env=env)
#     decoded = base64.b64decode(response)
#     decoded = decoded.decode('ascii')
#     print(decoded)
#     is_valid = phonepe_client.verify_response(x_verify=X_verify, response=responsess)
#     if(is_valid):
#         print("Header is valid")
#         print(decoded)
#         import json
#         decoded = json.loads(decoded)
#         # if(deco)
#         # return decoded, decoded["success"]
#         if(decoded["success"]):
#             if(decoded["code"] == "PAYMENT_SUCCESS"):
#                 print("Payment is Successful")
#                 order = frappe.get_all("Order",filters={"phone_pe_transaction_id":decoded["data"]["merchantTransactionId"]})
#                 if(len(order) > 0):
#                     order = frappe.get_doc("Order",order[0])

#                     order.payment_status = decoded["code"]
#                     order.save(ignore_permissions=True)
#                     return decoded
#     # # print(is_valid)
#     # return is_valid
