import frappe, json ,datetime ,requests
from sindhiapp.stock_utils import drop_invisible_items
import http.client
import random
from datetime import date
from frappe import utils
from datetime import datetime
from dateutil.tz import gettz
import pytz
from datetime import datetime, timedelta
from frappe.model.naming import make_autoname
from frappe import enqueue
from frappe.utils.background_jobs import enqueue
import requests
from sindhiapp.utils.validate_request import validate_request
from sindhiapp.utils.api_response import api_response
import json
import string
import glob
import random
from frappe.model.mapper import get_mapped_doc
from frappe.utils import flt
from sindhiapp.typesense_function import create_collection,upsert_document, delete_document, delete_collection, insert_document, search_document
from frappe.utils import now_datetime, add_to_date

@frappe.whitelist()
def pharma_customer_registration_post(customer_id,mobile_number,full_name,flat_number,city,pincode,lane_number,state,types,address_title,is_default,city_id,email="",date_of_birth="",gender="",marital_status="",area_master="",area="",enter_referred_code=""):
    print("customerrrr")
    cus_data=frappe.get_list("Customer",filters={'mobile_number':customer_id },fields={"name"})
    if(enter_referred_code != ""):
        customers = frappe.get_all("Customer",filters={"referral_code":enter_referred_code})
        # return customers
        if(len(customers) == 0):
            return "Invalid Referral Code"
    if len(cus_data)!= 0:
        new_doc=frappe.get_doc("Customer",cus_data[0]['name'])
        new_doc.mobile_number = mobile_number
        new_doc.full_name = full_name
        new_doc.email = email
        if(enter_referred_code != ""):
            new_doc.enter_referred_code = enter_referred_code
            new_doc.referred_by = customers[0]['name']
        new_doc.date_of_birth = date_of_birth
        new_doc.gender = gender
        new_doc.marital_status = marital_status
        new_doc.save()
        print("customerrrr upppppppdate")
        ad_new_doc = frappe.new_doc("Address")
        ad_new_doc.address_type = types
        ad_new_doc.address_title = customer_id
        ad_new_doc.address_line1 = customer_id
        ad_new_doc.address_line2 = address_title
        ad_new_doc.flat_number = flat_number
        ad_new_doc.lane_number = lane_number
        ad_new_doc.city = city
        ad_new_doc.pincode = pincode
        ad_new_doc.state = state
        ad_new_doc.country = "India"
        ad_new_doc.area_master = area_master
        ad_new_doc.city_id = city_id

        add_val = ad_new_doc.insert()

        parent1 = add_val.name

        new_child = frappe.new_doc("Dynamic Link")
        new_child.link_doctype = "Customer"
        new_child.link_name = cus_data[0]['name']
        new_child.parent = parent1
        new_child.parenttype = "Address"
        new_child.parentfield = "links"
        new_child.link_title = cus_data[0]['name']


        new_child.insert()
        print("addressss")

        cust = frappe.get_doc('Customer',cus_data[0]['name'])
        cust.default_address = parent1
        cust.save()
        if(enter_referred_code != ""):
            frappe.enqueue(method="sindhiapp.custom_api.send_pharma_notification", queue='default', timeout=300,**{
                'customer':new_doc.name,
                'referred_code': enter_referred_code
            })
        # if is_default != 0:
        #     cust = frappe.get_doc('Customer',customer_id)
        #     cust.default_address = parent1
        #     cust.save()
            
        # cust = frappe.get_doc('Customer',customer_id)
        # if cust.default_address != None:
        #     cust.default_address = parent1
        #     cust.save()
        # print("default set")
        return new_doc
    else:
        return "Customer Not Found"

def send_pharma_notification(customer,referred_code):
    # Your code to execute in the background goes here
    # For example, let's print "Hello, World!" to simulate a background job.

    if(referred_code != ""):
        # Try promo_code field first (new referral system)
        customers = frappe.get_all("Customer",filters={"promo_code":referred_code})

        # Fall back to referral_code field (old maa coins system - backward compat)
        if(len(customers) == 0):
            customers = frappe.get_all("Customer",filters={"referral_code":referred_code})

        if(len(customers) == 0):
            return "Invalid Referral Code"
        pharma_notify = frappe.get_doc({
            "doctype":"Pharma Notification",
            "customer_id": customers[0]['name'],
            "appointment_id": customer,
            "doctype": "Pharma Notification",
            "doctype_name": "Customer",
            "title": "Thanks for the referral, New User signed up",
            "message": "Your referral code is used by new user"
        })
        pharma_notify.insert(ignore_permissions=True)

# @frappe.whitelist()
# def create_order(cart_id,order_date,address,payment_mode,delivery_time,delivery_date):
#     if len(cart_id) != 0 and len(order_date) != 0 and len(address) != 0:
#         active_data = frappe.get_list('Active Cart',filters={'name':cart_id},fields={"*"})
#         active_item = frappe.get_list('Active Cart Item',filters={'parent':cart_id},fields={"*"})
#         add = frappe.get_list('Address',filters={'name':address},fields={"*"})
#         if len(active_item)!= 0 and len(add)!=0:
#             data ={}
#             for i in active_data: 
#                 for a in add:                                     
#                     new_doc = frappe.new_doc('Order')
#                     new_doc.customer_id = i["customer_id"]
#                     new_doc.customer_name = i["customer_name"]
#                     new_doc.customer_mobno = i["customer_mob_no"]
#                     new_doc.order_date = order_date
#                     new_doc.address = address
#                     new_doc.types = a['address_type']
#                     new_doc.address_title = a['address_title']
#                     new_doc.address_line1 = a['address_title']
#                     new_doc.flat_number = a['flat_number']
#                     new_doc.lane_number = a['lane_number']
#                     new_doc.city = a['city']
#                     new_doc.pincode = a['pincode']
#                     new_doc.state = a['state']
#                     new_doc.payment_mode = payment_mode            
#                     new_doc.total_gst_applied = i["total_gst_applied"]
#                     new_doc.total_mrp = i["total_mrp"]
#                     new_doc.total_saving = i["total_saving"]
#                     new_doc.total_amount_payable = i["total_amount_payable"]            
#                     new_doc.applied_coupon_code = i["applied_coupon_code"]
#                     new_doc.discounted_amount = i["discounted__amount"]
#                     new_doc.delivery_charges = i["delivery_charges"]
#                     new_doc.upload_prescription = i["upload_prescription_id"]
#                     new_doc.delivery_date = delivery_date
#                     new_doc.delivery_time = delivery_time
                    
#                     for j in active_item:
#                         new_child = frappe.new_doc("Order Item")
#                         new_child.update({'product_id' : j["product_id"],'product_quantity' : j["product_quantity"],'product_name':j["product_name"],'product_mrp':j["product_mrp"],'product_sale_price':j["product_sale_price"],'product_image':j["product_image"]})
#                         new_doc.append("item",new_child)
#                     new_doc.insert()
#                     frappe.db.commit()

#                     data["order_id"]= new_doc.name
#                     data["amount"]= new_doc.total_amount_payable
            
#             item_delete = frappe.get_list('Active Cart Item',filters={'parent':cart_id},fields={"*"})
#             for c in item_delete:
#                 add_del = frappe.db.delete('Active Cart Item',c["name"])
            
#             cart_data = frappe.get_doc('Active Cart',cart_id)
#             cart_data.applied_coupon_code = None
#             cart_data.discounted__amount = 0
#             cart_data.delivery_charges = 0
#             cart_data.total_gst_applied = 0
#             cart_data.total_mrp = 0
#             cart_data.total_saving = 0
#             cart_data.total_amount_payable = 0
#             cart_data.save()
            
#             return data
#         else:
#             return "No Data"

def _create_upload_prescription_for_order(order_name, customer_id, filedata_str):
    """
    Creates an Upload Prescription record for order-time prescription uploads.
    Sets workflow_state='Pending' and links via order_id (raw SQL column).
    Called after prescription image is saved to the Order.
    """
    try:
        import base64 as _b64
        from frappe.utils.file_manager import save_file as _save_file

        new_pres = frappe.new_doc("Upload Prescription")
        new_pres.customer_id = customer_id
        new_pres.prescription_details = ""
        new_pres.days = "1"
        new_pres.insert(ignore_permissions=True)

        # order_id added via raw SQL patch — must use set_value
        frappe.db.sql("""
            UPDATE `tabUpload Prescription`
            SET `order_id` = %s, `workflow_state` = 'Pending'
            WHERE `name` = %s
        """, (order_name, new_pres.name))
        frappe.db.commit()

        # Upload image and attach to Upload Prescription child table
        fdata = filedata_str
        if ',' in fdata:
            fdata = fdata.split(',')[1]
        file_content = _b64.b64decode(fdata)
        fname = ''.join(random.choice(string.ascii_letters) for _ in range(8)) + ".png"
        file_doc = _save_file(
            fname=fname,
            content=file_content,
            dt="Upload Prescription",
            dn=new_pres.name,
            is_private=0
        )
        if file_doc and file_doc.file_url:
            pres_reload = frappe.get_doc("Upload Prescription", new_pres.name)
            new_child = frappe.new_doc("Refill Order Child Table")
            new_child.update({"image": file_doc.file_url})
            pres_reload.append("prescription", new_child)
            pres_reload.save(ignore_permissions=True)
            frappe.db.commit()

        frappe.logger().info(f"Upload Prescription {new_pres.name} created for order {order_name}")
        return new_pres.name
    except Exception as e:
        frappe.log_error(
            f"Failed to create Upload Prescription for order {order_name}: {str(e)}",
            "Order Prescription Upload"
        )
        return None


@frappe.whitelist()
def create_order(cart_id,order_date,address_id,payment_mode,delivery_time,delivery_date,prescription={},delivery_type="",call_customer=0,p_f=0):
    if len(cart_id) != 0 and len(order_date) != 0 and len(address_id) != 0:
        from sindhiapp.stock_utils import split_cart_items, save_cart_snapshot
        # Out-of-stock and invisible items are silently left out of the order and stay in the cart
        raw_items = frappe.get_list('Active Cart Item',filters={'parent':cart_id},fields={"*"})
        invisible_dropped = len(raw_items) - len(drop_invisible_items(raw_items))
        active_item, dropped_items = split_cart_items(raw_items)
        if dropped_items or invisible_dropped:
            if not active_item:
                return {"error": "No orderable items in cart. All items are out of stock or unavailable."}
            # make the stored cart totals match the orderable items before they are used below
            from sindhiapp.api import active_cart_amounts
            active_cart_amounts(frappe.get_doc('Active Cart', cart_id), "update")
            frappe.db.commit()
        active_data = frappe.get_list('Active Cart',filters={'name':cart_id},fields={"*"})
        add = frappe.get_list("Address",filters={'name':address_id},fields={"*"})
        if len(active_item)!= 0:
            data ={}
            for i in active_data:
                for a in add:
                    # Check urgent delivery
                    is_urgent = int(i.get("urgent_delivery") or 0) == 1
                    final_delivery_time = "30 Min Delivery" if is_urgent else delivery_time

                    # For Razorpay: Only create Razorpay order, NO Order document
                    # Order will be created after successful payment in add_rz_params_to_order
                    if payment_mode == "Razorpay":
                        import razorpay
                        rzp_id = "rzp_live_Yis9KRfBD79GMi"
                        # rzp_test_TlgOgUAU1KcKcm
                        rzp_secret = "qCBc2xK3HxOljDA08q3KcTUu"
                        #    mkNaPAfh1pFoVWQmOM5Xv5GG
                        client = razorpay.Client(auth=(rzp_id, rzp_secret))

                        # rzp_id = "rzp_live_Yis9KRfBD79GMi"
                        # rzp_secret = "qCBc2xK3HxOljDA08q3KcTUu"

                        # CRITICAL FIX: Apply wallet deduction before creating Razorpay order
                        # to ensure correct amount is charged
                        amount = round(i["total_amount_payable"])
                        wallet_used = 0
                        try:
                            from sindhiapp.services.wallet_service import get_wallet_balance
                            wallet_balance = get_wallet_balance(i["customer_id"])
                            wallet_used = min(wallet_balance, amount)
                            amount = max(0, amount - wallet_used)
                            # DON'T save to cart - wallet_used will be stored in Razorpay notes
                            # and read by payments.py when creating the Order after payment
                            frappe.logger().info(f"create_order - Razorpay: wallet_balance={wallet_balance}, wallet_used={wallet_used}, final_amount={amount}")
                        except Exception as wallet_err:
                            frappe.log_error(f"Wallet deduction error for cart {cart_id}: {str(wallet_err)}", "Create Order Wallet")

                        # If amount becomes 0 or less after wallet deduction, Razorpay order creation will fail
                        # In this case, user should use "Wallet Payment" mode instead
                        if amount <= 0:
                            return {
                                "error": "Order amount is fully covered by wallet balance. Please use 'Wallet Payment' mode instead of Razorpay.",
                                "wallet_used": wallet_used,
                                "amount_after_wallet": amount
                            }

                        razorpay_order_data = {
                            "amount": amount * 100,  # Amount in paise (after wallet deduction)
                            "currency": "INR",
                            "receipt": f"cart_{cart_id}",
                            "notes": {
                                "cart_id": cart_id,
                                "customer_id": i["customer_id"],
                                "customer_name": i.get("customer_name", ""),
                                "customer_mob_no": i.get("customer_mob_no", ""),
                                "address_id": address_id,
                                "order_date": order_date,
                                "delivery_date": delivery_date,
                                "delivery_time": final_delivery_time,
                                "prescription": prescription if isinstance(prescription, str) else json.dumps(prescription),
                                "pincode": a.get("pincode", ""),
                                "is_urgent": "1" if is_urgent else "0",
                                "delivery_type": delivery_type,
                                "call_customer": str(call_customer) if call_customer else "0",
                                "p_f": str(p_f) if p_f else "0",
                                "wallet_used": str(wallet_used)  # Store wallet_used in Razorpay notes
                            }
                        }

                        razorpay_order = client.order.create(data=razorpay_order_data)

                        if razorpay_order:
                            # Freeze what is being paid for; the Order is built from this after payment
                            save_cart_snapshot(razorpay_order["id"], cart_id, i, active_item)
                            return {
                                "rzp_order_id": razorpay_order["id"],
                                "amount": amount,  # Amount AFTER wallet deduction
                                "wallet_used": wallet_used,  # Amount deducted from wallet
                                "original_amount": round(i["total_amount_payable"]) + wallet_used,  # Original total before wallet
                                "cart_id": cart_id,
                                "customer_id": i["customer_id"],
                                "is_cancellable": 0 if is_urgent else 1
                            }
                        else:
                            return {"error": "Failed to create Razorpay order"}

                    # For COD: Create Order document immediately (existing flow)
                    if i["applied_coupon_code"] != None:
                        cust = frappe.get_doc("Customer",i["customer_id"])
                        cust.append("table",{"coupon_code" : i["applied_coupon_code"],"status": "Success"})
                        cust.save()
                    print("iifffffffffff")
                    prescription_data = ""
                    pending_prescription_filedata = None

                    # Calculate wallet deduction based on CURRENT balance (not stale cart data)
                    cart_wallet_used = 0
                    try:
                        from sindhiapp.services.wallet_service import get_wallet_balance
                        current_balance = get_wallet_balance(i["customer_id"])
                        order_amount = round(i["total_amount_payable"])
                        cart_wallet_used = min(current_balance, order_amount)
                        frappe.logger().info(f"create_order - COD: Calculated wallet_used={cart_wallet_used} from balance={current_balance}, amount={order_amount}")
                    except Exception as e:
                        frappe.logger().error(f"create_order - Wallet calculation failed: {str(e)}")

                    new_doc = frappe.new_doc('Order')
                    new_doc.customer_id = i["customer_id"]
                    new_doc.customer_name = i["customer_name"]
                    # NOTE: "customer_mobno" is not a real Order field (real field is
                    # "customer_mob_no", fetch_from=customer_id.mobile_number, fetch_if_empty=0
                    # so Frappe re-fetches and overwrites it on every save) — setting it here
                    # on the doc object before insert has no effect either way. The fallback
                    # for blank Customer.mobile_number is applied via frappe.db.set_value
                    # after insert, below.
                    new_doc.contact_number = i.get("contact_number") or frappe.db.get_value("Customer", i["customer_id"], "contact_number")
                    new_doc.order_date = order_date
                    new_doc.address = address_id
                    new_doc.types = a['address_type']
                    new_doc.area_master = a['area_master']
                    new_doc.address_title = a['address_title']
                    new_doc.address_line1 = a['address_title']
                    new_doc.address_line2 = a['address_line2']
                    new_doc.flat_number = a['flat_number']
                    new_doc.lane_number = a['lane_number']
                    new_doc.city = a['city']
                    new_doc.pincode = a['pincode']
                    new_doc.state = a['state']
                    new_doc.payment_mode = payment_mode
                    new_doc.total_gst_applied = i["total_gst_applied"]
                    new_doc.total_mrp = round(i["total_mrp"])
                    new_doc.total_saving = round(i["total_saving"])

                    # Calculate total_amount_payable AFTER wallet deduction
                    original_amount = round(i["total_amount_payable"])
                    new_doc.total_amount_payable = max(0, original_amount - cart_wallet_used)

                    # Set wallet_amount if wallet was used (for wallet debit/refund hooks)
                    if cart_wallet_used > 0:
                        new_doc.wallet_amount = cart_wallet_used
                        frappe.logger().info(f"create_order - COD: original={original_amount}, wallet_used={cart_wallet_used}, final={new_doc.total_amount_payable}")

                    if(i["use_maa_coins"] == 1):
                        new_doc.use_maa_coins = i["use_maa_coins"]
                        new_doc.maa_coins = round(int(i["maa_coins"]))
                    new_doc.applied_coupon_code = i["applied_coupon_code"]
                    new_doc.discounted_amount = round(i["discounted__amount"])
                    new_doc.delivery_charges = i["delivery_charges"]
                    new_doc.upload_prescription = i["upload_prescription_id"]
                    new_doc.delivery_date = delivery_date
                    new_doc.delivery_time = final_delivery_time
                    new_doc.delivery_type = delivery_type
                    new_doc.call_customer = int(call_customer) if call_customer else 0
                    # Capture child_customer_id now before 'i' is overwritten by the prescription loop
                    cart_child_customer_id = i.get("child_customer_id") or ""
                    if len(prescription) != 17:
                        prescri = json.loads(prescription)
                        characters = string.ascii_letters
                        random_name = ''.join(random.choice(characters) for i in range(8))
                        name_png = random_name + str(".png")
                        print("presssssssssssscccccription")
                        for i in prescri:
                            # Case 1: Saved prescription - has prescription_id
                            if 'prescription_id' in i:
                                try:
                                    saved_pres_id = i['prescription_id']
                                    # Fetch images from saved prescription's child table
                                    saved_images = frappe.get_list(
                                        "Refill Order Child Table",
                                        filters={"parent": saved_pres_id},
                                        fields=["image"],
                                        order_by="idx asc"
                                    )
                                    if saved_images:
                                        # Use the first image URL from saved prescription
                                        prescription_data = saved_images[0].get('image', '')
                                    else:
                                        frappe.log_error(f"No images found in saved prescription: {saved_pres_id}", "create_order")
                                        prescription_data = ""
                                except Exception as e:
                                    frappe.log_error(f"Error fetching saved prescription {i.get('prescription_id')}: {str(e)}", "create_order")
                                    prescription_data = ""
                            # Case 2: New prescription upload - has filedata
                            # Store filedata to upload after order insert (needs order name for linking)
                            elif 'filedata' in i:
                                pending_prescription_filedata = i['filedata']
                            else:
                                # Neither filedata nor prescription_id present
                                frappe.log_error(f"Invalid prescription item format: {i}", "create_order")
                                prescription_data = ""

                    new_doc.prescription = prescription_data
                    print("chillddd")
                    for j in active_item:
                        product_m = frappe.get_doc('Product Master',j["product_id"])
                        new_child = frappe.new_doc("Order Item")
                        if j['packing_unit_master'] != None and j['packing_unit_master'] != "":
                            new_child.update({'product_id' : j["product_id"],'product_quantity' : j["product_quantity"],'product_name':j["product_name"],'product_mrp':j["product_mrp"],'product_sale_price':j["product_sale_price"],'product_image':j["product_image"],'unit_master':j['unit_master'],'packing_unit_master':j['packing_unit_master'],'loose_medicine':j['loose_medicine']})
                        else:
                            new_child.update({'product_id' : j["product_id"],'product_quantity' : j["product_quantity"],'product_name':j["product_name"],'product_mrp':j["product_mrp"],'product_sale_price':j["product_sale_price"],'product_image':j["product_image"],'unit_master':product_m.unit_master,'packing_unit_master':product_m.packing_unit_master,'loose_medicine':j['loose_medicine']})
                        new_doc.append("item",new_child)

                    # DEBUG: Before insert
                    frappe.logger().info(f"create_order - About to insert order for customer: {new_doc.customer_id}")

                    try:
                        new_doc.insert()
                        frappe.logger().info(f"create_order - Order inserted with name: {new_doc.name}")

                        # customer_mob_no is fetch_from=customer_id.mobile_number, which is blank
                        # for social sign-in customers who never had mobile_number backfilled.
                        # Fall back to contact_number so the order still carries a phone number.
                        if not frappe.db.get_value("Order", new_doc.name, "customer_mob_no"):
                            fallback_mobno = frappe.db.get_value("Customer", new_doc.customer_id, "contact_number")
                            if fallback_mobno:
                                frappe.db.set_value("Order", new_doc.name, "customer_mob_no", fallback_mobno)

                        # Upload prescription image and link it to this Order
                        if pending_prescription_filedata:
                            try:
                                import base64 as _b64
                                from frappe.utils.file_manager import save_file as _save_file
                                filedata_str = pending_prescription_filedata
                                if ',' in filedata_str:
                                    filedata_str = filedata_str.split(',')[1]
                                file_content = _b64.b64decode(filedata_str)
                                _chars = string.ascii_letters
                                _rname = ''.join(random.choice(_chars) for _ in range(8)) + ".png"
                                file_doc = _save_file(
                                    fname=_rname,
                                    content=file_content,
                                    dt="Order",
                                    dn=new_doc.name,
                                    is_private=0
                                )
                                if file_doc and file_doc.file_url:
                                    frappe.db.set_value("Order", new_doc.name, "prescription", file_doc.file_url)
                                    frappe.logger().info(f"create_order - Prescription saved: {file_doc.file_url}")
                                    _create_upload_prescription_for_order(new_doc.name, new_doc.customer_id, pending_prescription_filedata)
                            except Exception as pres_err:
                                frappe.log_error(f"Prescription upload failed for {new_doc.name}: {str(pres_err)}", "create_order")

                        # Wallet payment is already deducted at order time — skip "Payment Pending"
                        if payment_mode == "Wallet payment":
                            frappe.db.set_value("Order", new_doc.name, "workflow_state", "Order Placed")

                        # Save call_customer directly — field added via raw SQL, Frappe ORM skips it on insert
                        frappe.db.set_value("Order", new_doc.name, "call_customer", int(call_customer) if call_customer else 0)

                        # Save p_f directly — field added via raw SQL, Frappe ORM skips it on insert
                        frappe.db.set_value("Order", new_doc.name, "p_f", int(p_f) if p_f else 0)

                        # Save child_customer_id from cart — preserves cart isolation on Order
                        frappe.db.set_value("Order", new_doc.name, "child_customer_id", cart_child_customer_id)

                        frappe.db.commit()
                        frappe.logger().info(f"create_order - Order committed: {new_doc.name}")
                    except Exception as e:
                        frappe.logger().error(f"create_order - Insert/Commit failed: {str(e)}")
                        import traceback
                        frappe.logger().error(f"create_order - Traceback: {traceback.format_exc()}")
                        raise

                    print("savvveeee")

                    data["order_id"]= new_doc.name
                    data["amount"]= new_doc.total_amount_payable
                    data["rzp_order_id"]= new_doc.rzp_order_id
                    # Add is_cancellable based on delivery_time (express = not cancellable)
                    data["is_cancellable"] = 0 if new_doc.delivery_time == "30 Min Delivery" else 1
            
            # remove only the items that went into the order; out-of-stock ones stay in the cart
            for c in active_item:
                add_del = frappe.db.delete('Active Cart Item',c["name"])
            print("deeeleeettteeeee")

            try:
                cart_data = frappe.get_doc('Active Cart',cart_id)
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
                frappe.db.commit()  # Explicit commit after cart reset
                frappe.logger().info(f"create_order - Cart reset completed for: {cart_id}")
            except Exception as e:
                frappe.logger().error(f"create_order - Cart reset failed: {str(e)}")
                # Don't raise - order was already created

            print("deleteeeee")
            frappe.logger().info(f"create_order - Returning order_id: {data.get('order_id')}")
            return data
        else:
            return "No Data"

@frappe.whitelist()
def apply_coupon_code(cart_id,coupon,customer_id):
    print(customer_id,"ccccccccccccccccccccccccccccccc--------------------------------------------------------------------------")   
    today = date.today()
    customer = frappe.get_list("Customer",fields={"*"},filters={"mobile_number":customer_id})
    customer_id = customer[0]["name"] if customer else None
    act_cart = frappe.get_list("Active Cart",fields={"*"},filters={"name":cart_id})
    coupon_code = frappe.get_list("Coupon Code",fields={"*"},filters={"name":coupon})
    cust_coupon = frappe.get_list("Customer Coupon Details",fields={"*"},filters={"parent":customer_id,"coupon_code":coupon})
    
    c_data = []
    multiply = 0
    total_mrp = 0
    if not act_cart:
        return "No Active Cart"

    cart_item = frappe.get_list('Active Cart Item',filters={'parent':act_cart[0]['name']},fields={'product_id','product_mrp','product_quantity','loose_medicine'})
    # out-of-stock items do not count towards coupon eligibility
    from sindhiapp.stock_utils import split_cart_items
    cart_item, _oos_items = split_cart_items(cart_item)

    # coupons follow coupon_applied_for: "All Products" covers every eligible product, otherwise Medicine only
    all_products = bool(coupon_code) and coupon_code[0].coupon_applied_for == "All Products"

    for ci in cart_item:
        prod = frappe.get_doc('Product Master',ci['product_id'])
        # if prod.parent_category_name == "Medicine" and prod.todays_deals == 0 and prod.hot_selling == 0:
        # if prod.parent_category_name == "Medicine" and coupon_code[0].amount_or_percentage >= prod.sales_percentage and prod.coupon_code == 1:
        if (prod.parent_category_name == "Medicine" or all_products) and 15 >= prod.sales_percentage and prod.coupon_code == 1 and ci['loose_medicine'] == 0:
            multiply = float(ci['product_mrp']) * float(ci['product_quantity'])
            total_mrp += multiply
            c_data.append(ci)

    if coupon_code == []:
        return "Coupon Code Does Not Exist"
    elif coupon_code[0].enable != 1:
        return "Coupon Is Not Active"
    else:
        # if coupon_code[0].name == "APNE" or coupon_code[0].name == "PARIVAR":
        if coupon_code[0].is_secret == 1:
            print("parivar")
            if len(c_data)!=0:
                if len(cust_coupon)!= 0:
                    for c in coupon_code:
                        for a in act_cart:
                            if c["per_user_limit"] > len(cust_coupon) and c["start_date"] <= today  and c["end_date"] >= today:
                                # c["minimum_card_value"] <= a["total_mrp"] and c["maximum_card_value"] >= a["total_mrp"] and
                                cart = frappe.get_doc("Active Cart",cart_id)
                                cart.reload()
                                cart.applied_coupon_code = coupon
                                cart.save()

                                # cust = frappe.get_doc("Customer",customer_id)
                                # cust.append("table",{"coupon_code" : coupon,"status": "Success"})
                                # cust.save()
                                return "Coupon Applied"
                            else:
                                if c["per_user_limit"] <= len(cust_coupon):
                                    return "You Have Already Used Coupon Code"
                                return "Coupon Not Applied"
                        print("aaaaaaaaappppppppneeeee")
                else:
                    for c in coupon_code:
                        for a in act_cart:
                            if c["start_date"] <= today  and c["end_date"] >= today and c["minimum_card_value"] <= total_mrp:
                                # c["minimum_card_value"] <= a["total_mrp"] and c["maximum_card_value"] >= a["total_mrp"] and
                                cart = frappe.get_doc("Active Cart",cart_id)
                                cart.reload() 
                                cart.applied_coupon_code = coupon
                                cart.save()
                                # cust = frappe.get_doc("Customer",customer_id)
                                # cust.append("table",{"coupon_code" : coupon,"status": "Success"})
                                # cust.save()
                                return "Coupon Applied"
                            else:
                                if c["minimum_card_value"] >= total_mrp:
                                    return "Your Medicine is not Sufficient Add more Medicine"
                                else:
                                    return "Both Condition Is Invalid For This Coupon Code"
            else:
                return "All Products Already On Discount OR Coupon Only Applied For Medicine."

        
        elif coupon_code[0].coupon_applied_for == "Medicine" and coupon_code[0].is_secret != 1:
            if len(c_data)!=0:
                print(cust_coupon,"cccccccccccccooooooooooooooooooooooooooooooooooooooooooooooooooooooooooooo//////////////////////////////////////////////////////////////////////////////////////////")
                if len(cust_coupon)!= 0:
                    for c in coupon_code:
                        for a in act_cart:
                            if c["per_user_limit"] > len(cust_coupon) and c["start_date"] <= today  and c["end_date"] >= today and c["minimum_card_value"] <= total_mrp:                 
                                # c["minimum_card_value"] <= a["total_mrp"] and c["maximum_card_value"] >= a["total_mrp"] and
                                cart = frappe.get_doc("Active Cart",cart_id)
                                cart.reload() 
                                cart.applied_coupon_code = coupon
                                cart.save()

                                # cust = frappe.get_doc("Customer",customer_id)
                                # cust.append("table",{"coupon_code" : coupon,"status": "Success"})
                                # cust.save()
                                return "Coupon Applied"
                            else:
                                if c["minimum_card_value"] >= total_mrp:
                                    return "Cart Value Is Not Sufficient To Avail This Offer"
                                elif c["per_user_limit"] <= len(cust_coupon):
                                    return "You Have Already Used Coupon Code"
                                else:
                                    return "Both Condition Is Invalid For This Coupon Code"
                else:
                    for c in coupon_code:
                        for a in act_cart:
                            if c["start_date"] <= today  and c["end_date"] >= today and c["minimum_card_value"] <= total_mrp:
                                # c["minimum_card_value"] <= a["total_mrp"] and c["maximum_card_value"] >= a["total_mrp"] and
                                cart = frappe.get_doc("Active Cart",cart_id)
                                cart.reload() 
                                cart.applied_coupon_code = coupon
                                cart.save()
                                # cust = frappe.get_doc("Customer",customer_id)
                                # cust.append("table",{"coupon_code" : coupon,"status": "Success"})
                                # cust.save()
                                return "Coupon Applied"
                            else:
                                if c["minimum_card_value"] >= total_mrp:
                                    return "Cart Value Is Not Sufficient To Avail This Offer "
                                else:
                                    return "Both Condition Is Invalid For This Coupon Code"
            else:
                return "All Products Already On Discount OR Coupon Only Applied For Medicine."
        elif coupon_code[0].coupon_applied_for == "All Products" and coupon_code[0].is_secret != 1:
            if len(c_data)!=0:
                if len(cust_coupon)!= 0:
                    for c in coupon_code:
                        for a in act_cart:
                            if c["per_user_limit"] > len(cust_coupon) and c["start_date"] <= today  and c["end_date"] >= today and c["minimum_card_value"] <= total_mrp:                 
                                # c["minimum_card_value"] <= total_mrp and c["maximum_card_value"] >= total_mrp and
                                cart = frappe.get_doc("Active Cart",cart_id)
                                cart.reload()
                                cart.applied_coupon_code = coupon
                                cart.save()

                                # cust = frappe.get_doc("Customer",customer_id)
                                # cust.append("table",{"coupon_code" : coupon,"status": "Success"})
                                # cust.save()
                                return "Coupon Applied"
                            else:
                                if c["minimum_card_value"] >= total_mrp:
                                    return "Cart Value Is Not Sufficient To Avail This Offer"
                                elif c["per_user_limit"] <= len(cust_coupon):
                                    return "You Have Already Used Coupon Code"
                                else:
                                    return "Both Condition Is Invalid For This Coupon Code"
                else:
                    for c in coupon_code:
                        for a in act_cart:
                            if c["start_date"] <= today  and c["end_date"] >= today and c["minimum_card_value"] <= total_mrp:
                                # c["minimum_card_value"] <= total_mrp and c["maximum_card_value"] >= total_mrp and
                                cart = frappe.get_doc("Active Cart",cart_id)
                                cart.reload()
                                cart.applied_coupon_code = coupon
                                cart.save()
                                # cust = frappe.get_doc("Customer",customer_id)
                                # cust.append("table",{"coupon_code" : coupon,"status": "Success"})
                                # cust.save()
                                return "Coupon Applied"
                            else:
                                if c["minimum_card_value"] >= total_mrp:
                                    return "Cart Value Is Not Sufficient To Avail This Offer"
                                else:
                                    return "Both Condition Is Invalid For This Coupon Code"
            else:
                return "All Products Already On Discount"
        else:
            return "Coupon Not Applied"



@frappe.whitelist()
def create_address(customer_id,flat_number,city,pincode,lane_number,state,country,types,address_title,city_id,is_default="",lane_number_two="",area_master="",latitude="",longitude="",billing_name=""):
    if("CUST" not in customer_id):
        print("customer_id",customer_id)
        customer_id = frappe.db.get_value("Customer",{"mobile_number":customer_id},['name'])
        print("new customer_id",customer_id)
    cus_data=frappe.get_list("Customer",filters={'name':customer_id },fields=["name", "full_name"])
    if len(cus_data)!= 0:
        full_name = cus_data[0]['full_name']
        if not full_name:
            frappe.db.set_value("Customer", customer_id, "full_name", billing_name)            
        ad_new_doc = frappe.new_doc("Address")
        ad_new_doc.address_type = types
        ad_new_doc.address_title = address_title
        ad_new_doc.address_line1 = address_title
        ad_new_doc.address_line2 = lane_number_two
        ad_new_doc.flat_number = flat_number
        ad_new_doc.lane_number = lane_number
        ad_new_doc.city = city
        ad_new_doc.pincode = pincode
        ad_new_doc.state = state
        ad_new_doc.country = country
        ad_new_doc.city_id = city_id
        if(latitude):
            ad_new_doc.latitude = latitude
            if(longitude):
                ad_new_doc.longitude = longitude
        
        
        
        if area_master:
            # area_name = frappe.get_doc('Area Master',area_master)
            ad_new_doc.area_master = area_master
            # ad_new_doc.area_name = area_name.area_name
        else:
            ad_new_doc.area_master = ""
            ad_new_doc.area_name = ""
        

        add_val = ad_new_doc.insert()

        parent1 = add_val.name

        new_child = frappe.new_doc("Dynamic Link")
        new_child.link_doctype = "Customer"
        new_child.link_name = customer_id
        new_child.parent = parent1
        new_child.parenttype = "Address"
        new_child.parentfield = "links"
        new_child.link_title = customer_id

        new_child.insert()

        if is_default != "":
            cust = frappe.get_doc('Customer',customer_id)
            cust.default_address = parent1
            cust.save()

        cust = frappe.get_doc('Customer',customer_id)
        if cust.default_address == None:
            cust.default_address = parent1
            cust.save()

        return ad_new_doc
    else:
        return "Customer Not Found"

# @frappe.whitelist()
# def address_delete(name):
#     customer = frappe.get_list('Customer',filters={'default_address': name},fields={'*'})
#     if len(customer) == 0:
#         add_del = frappe.db.delete('Address',name)
#         return "Success"
#     else:
#         return "This Address Is Default, Can Not Be Deleted."

@frappe.whitelist()
def address_delete(name):
    customer = frappe.get_list('Customer',filters={'default_address': name},fields={'*'})
    if len(customer) == 0:
        add_del = frappe.db.delete('Address',name)
        return "Success"
    else:
        add = frappe.get_doc('Address',name)
        add.is_delete = 1
        add.save()
        cust = frappe.get_doc('Customer',customer[0]['name'])
        cust.default_address = ""
        cust.save()
        # return "This Address Is Default, Can Not Be Deleted."
        return "Success"

# @frappe.whitelist()
# def get_address_cust(customer_id):
#     # dy_link = frappe.get_list('Dynamic Link',filters={'link_doctype':"Customer",'link_name':customer_id},fields={"*"})
#     all_add = frappe.get_list('Address',filters={'link_name':customer_id},fields={"*"},order_by='creation')
#     return all_add

@frappe.whitelist()
def get_address_cust(customer_id):
    from sindhiapp.utils.common_util import validate_mobile_no

    data = {}
    data["address"] = []

    # Validate and resolve customer_id (supports mobile number, email, or customer ID)
    resolved_customer_id = None
    cust = None

    # Case 1: Check if customer_id is a valid mobile number
    if validate_mobile_no(customer_id):
        cust = frappe.get_list('Customer', filters={'mobile_number': customer_id}, fields=['name', 'default_address'])
        if cust:
            resolved_customer_id = cust[0]['name']

    # Case 2: Check if customer_id is an email (for Gmail/Facebook login users)
    elif customer_id and '@' in customer_id:
        cust = frappe.get_list('Customer', filters={'email': customer_id}, fields=['name', 'default_address'])
        if cust:
            resolved_customer_id = cust[0]['name']

    # Case 3: Check if customer_id is a direct Customer ID (CUST-XXXX format)
    elif customer_id and frappe.db.exists('Customer', customer_id):
        cust = frappe.get_list('Customer', filters={'name': customer_id}, fields=['name', 'default_address'])
        if cust:
            resolved_customer_id = cust[0]['name']

    # Case 4: Child Customer ID — resolve to parent
    elif customer_id and str(customer_id).upper().startswith('CHILD-'):
        parent_id = frappe.db.get_value('Child Customer', customer_id, 'parent_customer_id')
        if parent_id:
            parent_cust = frappe.get_list('Customer', filters={'name': parent_id}, fields=['name', 'default_address'])
            if parent_cust:
                resolved_customer_id = parent_cust[0]['name']
                cust = parent_cust

    if not resolved_customer_id or not cust:
        return "No Data"

    # Fetch addresses linked to this customer
    all_add = frappe.get_list(
        'Address',
        filters=[['name', 'like', '%' + resolved_customer_id + '%'], ['is_delete', '=', 0]],
        fields={'name', 'address_type', 'address_line2', 'city', 'state', 'country', 'pincode', 'lane_number', 'flat_number', 'area_master', 'area_name', 'city_id'},
        order_by='creation'
    )

    default_address = cust[0].get('default_address') if cust else None

    for j in all_add:
        if j['name'] == default_address and j['name'] not in [a['name'] for a in data["address"]]:
            j["default_address"] = 1
            data["address"].append(j)
        elif j['name'] not in [a['name'] for a in data["address"]]:
            j["default_address"] = 0
            data["address"].append(j)

    return data if data["address"] else "No Data"
    
    # if len(cust)!=0:
    #     for j in all_add:
    #         if j.name == cust[0].default_address and j.name not in data['address']:
    #             j["default_address"] = 1
    #         else:
    #             j["default_address"] = 0
    #         data["address"].append(j)
    #     return data
    # else:
    #     return "No Data"

# Delivery Api 

@frappe.whitelist()
def single_order_for_delivery(order_id):
    orders = {}
    order = frappe.get_list('Order',filters={'name':order_id},fields={'customer_name','customer_mob_no','payment_mode','total_amount_payable','address'})
    if len(order) != 0:
        order_item = frappe.get_list('Order Item',filters={'parent':order_id},fields={"*"})
        add = frappe.get_list('Address',filters={'name':order[0]['address']},fields={'address_type','address_line1','flat_number','lane_number','city','state','pincode','country'})
        orders["parent"] = order
        orders["product"] = order_item
        orders["address"] = add
        return orders
    else:
        return "No Order Found"


@frappe.whitelist()
def trip_status(start=0,end=1,trip_id="TRIP-61998"):
    now = datetime.now()
    del_data = frappe.get_doc('Delivery Trip',trip_id)
    del_child = frappe.get_list('Delivery Trip Child',filters={'parent':trip_id},fields={'status'})
    if start != 0:
        del_data.start = 1
        del_data.end = 0
        del_data.start_date_time = now
        del_data.end_date_time = ""
        del_data.save()
        return "Start"
    elif end != 0:
        
        for i in del_child:        
            if "" != i['status']:
                del_data.end = 1
                del_data.start = 0
                del_data.end_date_time = now
                del_data.workflow_state = "Completed"
                del_data.save()
                return "End"
            else:
                return "Please Set status in All Oreders Deliverd Our Not."
        

@frappe.whitelist()
def shop_by_cat(start,page_length):
    cat = frappe.get_list('Product Category',fields={'name','category_name','parent_category_id','parent_category_name','cat_image'},start=start,page_length=page_length)
    return cat

@frappe.whitelist()
def create_delivery_boy(first_name,last_name,mobile_no,email_id,user_name,password,permanentlocal_address,photo_of_delivery_boy,aadhar_card):
    new_doc = frappe.new_doc('Delivery Boys')
    new_doc.first_name = first_name
    new_doc.last_name = last_name
    new_doc.mobile_no = mobile_no
    new_doc.email_id = email_id
    new_doc.user_name = user_name
    new_doc.password = password
    new_doc.permanentlocal_address = permanentlocal_address
    new_doc.photo_of_delivery_boy = photo_of_delivery_boy
    new_doc.aadhar_card = aadhar_card
    new_doc.insert()
    frappe.db.commit()

    usr = frappe.new_doc("User")
    usr.first_name = first_name
    usr.last_name = last_name
    usr.email = email_id
    usr.username = user_name
    usr.new_password = password
    usr.append("roles",{"role":"Delivery Boy"})
    user = usr.insert(ignore_permissions=True)

    return "Success"
   
@frappe.whitelist()
def delivery_dashboard_details(delivery_boy,status,start="",page_length=""):
    data = {}
    del_data = []
    del_child = []
    if status == "Pending":
        del_trip_data = frappe.get_list('Delivery Trip',filters={"delivery_boy":delivery_boy , "workflow_state": "Schedule"},fields={'*'},start=start,page_length=page_length)
        data["del_data"] = del_trip_data
        if len(del_trip_data)!= 0:
            for i in del_trip_data:
                i["del_child"] = frappe.get_list('Delivery Trip Child',filters={'parent':i["name"]},fields={'*'})
            return data
        else:
            return "No Data"
        
    if status == "Completed":
        del_trip_data = frappe.get_list('Delivery Trip',filters={"delivery_boy":delivery_boy , "workflow_state": "Completed"},fields={'*'},start=start,page_length=page_length)
        data["del_data"] = del_trip_data
        if len(del_trip_data)!= 0:
            for i in del_trip_data:
                i["del_child"] = frappe.get_list('Delivery Trip Child',filters={'parent':i["name"]},fields={'*'})
            return data
        else:
            return "No Data"

@frappe.whitelist()
def doctor_list(mode):
    if mode == "Online":
        d_data = frappe.get_all("Registered Doctors",filters={'enable':1,'doctor_online':1},fields={'*'})
        return d_data
    if mode == "Offline":
        d_data = frappe.get_all("Registered Doctors",filters={'enable':1,'doctor_offline':1},fields={'*'})
        return d_data

@frappe.whitelist()
def schedule_list(workflow_state,customer_id):
    if("CUST" not in customer_id):
        print("customer_id",customer_id)
        customer_id = frappe.db.get_value("Customer",{"mobile_number":customer_id},['name'])
        print("new customer_id",customer_id)
    cus_data ={}
    if workflow_state == "Schedule":
        d_data = frappe.get_all("Schedule Appointment",filters={'customer_id':customer_id,'workflow_state':workflow_state},fields={'name','doctor_name','full_name','appointment_mode','schedule_date','amount'})
        return d_data
    if workflow_state == "Completed":
        d_data = frappe.get_all("Schedule Appointment",filters={'customer_id':customer_id,'workflow_state':workflow_state},fields={'name','doctor_name','full_name','appointment_mode','schedule_date','amount'})
        return d_data

@frappe.whitelist()
def schedule_details(schedule_id):
    data = {}
    d_data = frappe.get_all("Schedule Appointment",filters={'name':schedule_id},fields={'*'})
    child_d = frappe.get_all("Schedule Appointment Time Slot",filters={'parent':schedule_id},fields={'start_time','end_time'})
    data['parent'] = d_data
    data['child'] = child_d
    return data

@frappe.whitelist()
def book_schedule(customer_id,patient_name,purpose_of_appointment,doctor_name,appointment_mode,start_time,end_time,patient_age,sch_date,gender,amount,payment_id,rzp_order_id="",rzp_signature=""):
    if("CUST" not in customer_id):
        print("customer_id",customer_id)
        customer_id = frappe.db.get_value("Customer",{"mobile_number":customer_id},['name'])
        print("new customer_id",customer_id)
    d_name = frappe.get_doc('Registered Doctors',doctor_name)
    new_doc = frappe.new_doc('Schedule Appointment')
    new_doc.customer_id = customer_id
    new_doc.patient_name = patient_name
    new_doc.purpose_of_appointment = purpose_of_appointment
    new_doc.doctor_name = doctor_name
    new_doc.full_name = d_name.name1
    new_doc.doctor_email_id = d_name.email_id
    new_doc.doctor_address = d_name.address_of_the_clinic
    new_doc.appointment_mode = appointment_mode
    new_doc.patient_gender= gender
    new_doc.patient_age = patient_age
    new_doc.schedule_date = sch_date
    new_doc.time = start_time
    new_doc.indications = end_time
    new_doc.amount = amount
    new_doc.payment_id = payment_id
    new_doc.rzp_order_id = rzp_order_id
    new_doc.rzp_signature = rzp_signature
    # new_child = frappe.new_doc("Schedule Appointment Time Slot")
    # new_child.update({'start_time':start_time,'end_time':end_time})
    # new_doc.append("time_slot",new_child)
    new_doc.insert()
    frappe.db.commit()
    return "Success"

# @frappe.whitelist()
# def time_slot_list(doctor_id,mode):
#     del_slots = {}
#     tz_NY = pytz.timezone('Asia/Kolkata')   
#     datetime_NY = datetime.now(tz_NY)  
#     time_data = datetime_NY.strftime("%H:%M:%S")
#     if mode == "Online":
#         slots = frappe.get_list('Time Slot Online',filters={'parent':doctor_id},fields={'start_time','end_time','time','indications'},order_by='end_time')
#         del_slot = frappe.get_list('Time Slot Online',filters={'parent':doctor_id,'end_time':[">=",time_data]},fields={'start_time','end_time','time','indications'},order_by='end_time')
#         data_sl = del_slot[2:]
#         del_slots['today'] = data_sl
#         del_slots['tomm_next'] = slots    
#         return del_slots
#     if mode == "Offline":
#         slots = frappe.get_list('Time Slot Offline',filters={'parent':doctor_id},fields={'start_time','end_time','time','indications'},order_by='end_time')
#         del_slot = frappe.get_list('Time Slot Offline',filters={'parent':doctor_id,'end_time':[">=",time_data]},fields={'start_time','end_time','time','indications'},order_by='end_time')
#         data_sl = del_slot[2:]
#         del_slots['today'] = data_sl
#         del_slots['tomm_next'] = slots    
#         return del_slots

@frappe.whitelist()
def time_slot_list(doctor_id,mode):
    del_slots = {}
    tz_NY = pytz.timezone('Asia/Kolkata')   
    datetime_NY = datetime.now(tz_NY)  
    time_data = datetime_NY.strftime("%H:%M:%S")
    # today = datetime.date.today()
    today = date.today()
    # tomorrow =  datetime.date(days=1)
    tomorrow_date = today + timedelta(days=1)
    
    appoitment_today = frappe.get_list('Schedule Appointment',filters={'workflow_state':"Schedule",'doctor_name':doctor_id,'schedule_date':today})
    appoitment_tomm = frappe.get_list('Schedule Appointment',filters={'workflow_state':"Schedule",'doctor_name':doctor_id,'schedule_date':tomorrow_date})
    del_slots['today'] = []
    del_slots['tomm_next'] = []
    if mode == "Online":        
        if len(appoitment_today) !=0:
            del_slot = frappe.get_list('Time Slot Online',filters={'parent':doctor_id,'end_time':[">=",time_data]},fields={'start_time','end_time','time','indications'},order_by='end_time')
            data_sl = del_slot[1:]
            for i in data_sl:
                if i.time not in appoitment_today and i.indications not in appoitment_today:
                    del_slots['today'].append(i)   
        else:
            del_slot = frappe.get_list('Time Slot Online',filters={'parent':doctor_id,'end_time':[">=",time_data]},fields={'start_time','end_time','time','indications'},order_by='end_time')
            data_sl = del_slot[1:]
            for i in data_sl:
                if i.time not in appoitment_today and i.indications not in appoitment_today:
                    del_slots['today'].append(i)   
        if len(appoitment_tomm)!=0:
            slots = frappe.get_list('Time Slot Online',filters={'parent':doctor_id},fields={'start_time','end_time','time','indications'},order_by='end_time')
            for j in slots:
                if j.time not in appoitment_today and j.indications not in appoitment_today:
                    del_slots['tomm_next'].append(j)   
        else:
            slots = frappe.get_list('Time Slot Online',filters={'parent':doctor_id},fields={'start_time','end_time','time','indications'},order_by='end_time')
            for j in slots:
                if j.time not in appoitment_today and j.indications not in appoitment_today:
                    del_slots['tomm_next'].append(j)        
        return del_slots

    if mode == "Offline": 
        if len(appoitment_today) !=0:
            del_slot = frappe.get_list('Time Slot Offline',filters={'parent':doctor_id,'end_time':[">=",time_data]},fields={'start_time','end_time','time','indications'},order_by='end_time')
            data_sl = del_slot[1:]
            for i in data_sl:
                if i.time not in appoitment_today and i.indications not in appoitment_today:
                    del_slots['today'].append(i)   
        else:
            del_slot = frappe.get_list('Time Slot Offline',filters={'parent':doctor_id,'end_time':[">=",time_data]},fields={'start_time','end_time','time','indications'},order_by='end_time')
            data_sl = del_slot[1:]
            for i in data_sl:
                if i.time not in appoitment_today and i.indications not in appoitment_today:
                    del_slots['today'].append(i)   
        if len(appoitment_tomm)!=0:
            slots = frappe.get_list('Time Slot Offline',filters={'parent':doctor_id},fields={'start_time','end_time','time','indications'},order_by='end_time')
            for j in slots:
                if j.time not in appoitment_today and j.indications not in appoitment_today:
                    del_slots['tomm_next'].append(j)   
        else:
            slots = frappe.get_list('Time Slot Offline',filters={'parent':doctor_id},fields={'start_time','end_time','time','indications'},order_by='end_time')
            for j in slots:
                if j.time not in appoitment_today and j.indications not in appoitment_today:
                    del_slots['tomm_next'].append(j)        
        return del_slots

def delivery_user_crt(doc,method):
    usr = frappe.new_doc("User")
    usr.first_name = doc.first_name
    usr.last_name = doc.last_name
    usr.email = doc.email_id
    usr.username = doc.user_name
    usr.new_password = doc.password
    usr.append("roles",{"role":"Delivery Boy"})
    user = usr.insert(ignore_permissions=True)
    frappe.db.commit()


@frappe.whitelist()
def cod_check_area(city_id,area_name):
    area = frappe.get_list('Area Master',filters={'area_name':area_name,'city':city_id},fields={'cod'})
    return area

@frappe.whitelist()
def shop_by_brnad(brand_id,start,page_length,customer_id=""):
    print ("manishhere brnad")
    if("CUST" not in customer_id):
        print("customer_id",customer_id)
        customer_id = frappe.db.get_value("Customer",{"mobile_number":customer_id},['name'])
        print("new customer_id",customer_id)
    product = {}
    product["products"] = []
    product["cart_items"] = []
    product["total_mrp"] = []
    to_add_list = []
    to_add_qty = []
    to_update_list = []
    to_update_qty = []

    if len(customer_id)!= 0:
        cart = frappe.get_list("Active Cart",filters={'customer_id':customer_id},fields={"name","total_mrp"})
        if len(cart)!=0:
            product["total_mrp"] = cart[0]['total_mrp']
            all_list = frappe.get_all('Product Master',filters={'brand_name':brand_id,'invisible':0},fields={"*"},start=start,page_length=page_length,order_by='out_of_stock asc, creation desc')
            for i in all_list:
                if len(cart)!= 0:
                    cart_item = drop_invisible_items(frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"*"}))
                    product["cart_items"] = len(cart_item)
                    for j in cart_item:                    
                        if i["name"] not in cart_item: 
                            to_update_list.append(j["product_id"]) 
                    for ad in cart_item:        
                        if i["name"] == ad["product_id"]:
                            i["quantity"] = ad["product_quantity"]
                else:
                    i["quantity"] = 0
                for up in to_update_list:
                    if(i["name"] not in to_update_list):
                        i["quantity"] = 0  
                product["products"].append(i)    
            return product
    else:
        all_list = frappe.get_all('Product Master',filters={'brand_name':brand_id,'invisible':0},fields={"*"},start=start,page_length=page_length,order_by='out_of_stock asc, creation desc')
        for i in all_list:
            i["quantity"] = 0
            product["products"].append(i)
        return product

def autoname_call(self,method):
    if self.parent_category_id == None:
        self.name = make_autoname(self.category_name+"-P-CAT"+'.#####')
    else:
        print(self.parent_category_id[-10],"8888888888")
        if self.parent_category_id[-10] == "P" and self.parent_category_id != None:
            self.name = make_autoname(self.category_name+"-S-CAT"+'.#####')
        elif self.parent_category_id[-7] == "S" and self.parent_category_id != None:
            self.name = make_autoname(self.category_name+"-C-CAT"+'.#####')

@frappe.whitelist()
def search_data_api(keys,start,page_length):
    if len(keys)>2:
        data = frappe.get_all('Product Master',order_by='out_of_stock asc, modified desc',filters=[['product_name','like',"%"+keys+"%"],['invisible','=',0]],fields={'name','product_name','out_of_stock'},start=start,page_length=page_length)
        return data


@frappe.whitelist()
def search_page_api(keys,start,page_length,customer_id=""):
    if("CUST" not in customer_id):
        print("customer_id",customer_id)
        customer_id = frappe.db.get_value("Customer",{"mobile_number":customer_id},['name'])
        print("new customer_id",customer_id)
    # data_li = list(keys.split(" "))
    product = {}
    product["products"] = []
    product["cart_items"] = []
    product["total_mrp"] = []
    to_add_list = []
    to_add_qty = []
    to_update_list = []
    to_update_qty = []
    all_list_10 = []

    a = keys
    b = a.split()
    


    # for i in range(0,1):
    #     for j in data_li:
    #         globals()[f"my_variable_{i}"] = j
    #         print(globals()[f"my_variable_{i}"])
    
    if len(keys)>2:
        if len(customer_id)!= 0:
            cart = frappe.get_list("Active Cart",filters={'customer_id':customer_id},fields={"name","total_mrp"})
            if len(cart)!=0:
                product["total_mrp"] = cart[0]['total_mrp']
                all_list = []
                if len(b) > 1:
                    filter_list = []
                    filter_list_strr = []
                    c = keys.replace(" ","%")
                    strr='product_name','=',"%"+c+"%"
                    filter_list_strr.append(strr)
                    for i in b:
                        e = 'product_name','like',"%"+i+"%"
                        # [['product_name','like',"%"+i+"%"],['brand_name','like',"%"+i+"%"]]
                        filter_list.append(e)
                    # all_list = frappe.get_list('Product Master',or_filters=filter_list,filters=[['out_of_stock','=',0],['invisible','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image','packing_unit_master','unit_master'},start=start,page_length=page_length)
                    all_list_1 = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters=[[filter_list_strr],['invisible','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image','search_product_name','out_of_stock'},start=start,page_length=page_length)
                    # all_list_2 = frappe.get_list('Product Master',or_filters=filter_list,filters=[['out_of_stock','=',0],['invisible','=',0],['parent_category_name','=',"Medicine"]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
                    # all_list_3 = frappe.get_list('Product Master',filters=[['search_product_name','like',"%"+keys+"%"],['out_of_stock','=',0],['invisible','=',0],['parent_category_name','=',"Medicine"]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
                    if len(all_list_1) != 10:
                        print("100000")
                        all_list_10 = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters=[[filter_list],['invisible','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image','search_product_name','out_of_stock'},start=start,page_length=page_length)
                        all_list =  all_list_1 + all_list_10
                    else:
                        print("all10null")
                        all_list = all_list_1

                else:
                    all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',or_filters=[['product_name','like',"%"+a+"%"],['brand_name','like',"%"+a+"%"]],filters=[['invisible','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image','packing_unit_master','unit_master','search_product_name','out_of_stock'},start=start,page_length=page_length)
                for i in all_list:
                    if len(cart)!= 0:
                        cart_item = drop_invisible_items(frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"*"}))
                        product["cart_items"] = len(cart_item)
                        for j in cart_item:                    
                            if i["name"] not in cart_item: 
                                to_update_list.append(j["product_id"]) 
                        for ad in cart_item:        
                            if i["name"] == ad["product_id"]:
                                i["quantity"] = ad["product_quantity"]
                    else:
                        i["quantity"] = 0
                    for up in to_update_list:
                        if(i["name"] not in to_update_list):
                            i["quantity"] = 0  
                    product["products"].append(i) 
                return product
            else:
                all_list = []
            if len(b) > 1:
                filter_list = []
                filter_list_strr = []
                c = keys.replace(" ","%")
                strr='product_name','like',"%"+c+"%"
                filter_list_strr.append(strr)

                for i in b:
                    e = 'product_name','like',"%"+i+"%"
                    # [['product_name','like',"%"+i+"%"],['brand_name','like',"%"+i+"%"]]
                    filter_list.append(e)
                # all_list_1 = frappe.get_list('Product Master',or_filters=filter_list,filters=[['out_of_stock','=',0],['invisible','=',0],['parent_category_name','!=',"Medicine"]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
                # all_list_2 = frappe.get_list('Product Master',or_filters=filter_list,filters=[['out_of_stock','=',0],['invisible','=',0],['parent_category_name','=',"Medicine"]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
                # all_list_3 = frappe.get_list('Product Master',filters=[['search_product_name','like',"%"+keys+"%"],['out_of_stock','=',0],['invisible','=',0],['parent_category_name','=',"Medicine"]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
                all_list_1 = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',or_filters=filter_list_strr,filters=[['invisible','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image','packing_unit_master','unit_master','search_product_name','out_of_stock'},start=start,page_length=page_length)
                if len(all_list_1) != 10:
                    print("100000")
                    all_list_10 = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',or_filters=filter_list,filters=[['invisible','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image','packing_unit_master','unit_master','search_product_name','out_of_stock'},start=start,page_length=page_length)
                    all_list =  all_list_1 + all_list_10
                # if len (all_list_10) != [] :
                #     print("all10notnull")
                    
                else:
                    print("all10null")
                    all_list = all_list_1

                # all_list = all_list_3 + all_list_1 + all_list_2
            else:
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',or_filters=[['search_product_name','like',"%"+a+"%"],['brand_name','like',"%"+a+"%"]],filters=[['invisible','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image','packing_unit_master','unit_master','search_product_name','out_of_stock'},start=start,page_length=page_length)

            # all_list = frappe.get_list('Product Master',or_filters=[['product_name','like',"%"+keys+"%"],['brand_name','like',"%"+keys+"%"]],filters=[['out_of_stock','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
            for i in all_list:
                i["quantity"] = 0
                product["products"].append(i)
            return product
        else:
            all_list = []
            if len(b) > 1:
                filter_list = []
                filter_list_strr = []
                c = keys.replace(" ","%")
                strr='product_name','like',"%"+c+"%"
                filter_list_strr.append(strr)

                for i in b:
                    e = 'product_name','like',"%"+i+"%"
                    # [['product_name','like',"%"+i+"%"],['brand_name','like',"%"+i+"%"]]
                    filter_list.append(e)
                # all_list_1 = frappe.get_list('Product Master',or_filters=filter_list,filters=[['out_of_stock','=',0],['invisible','=',0],['parent_category_name','!=',"Medicine"]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
                # all_list_2 = frappe.get_list('Product Master',or_filters=filter_list,filters=[['out_of_stock','=',0],['invisible','=',0],['parent_category_name','=',"Medicine"]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
                # all_list_3 = frappe.get_list('Product Master',filters=[['search_product_name','like',"%"+keys+"%"],['out_of_stock','=',0],['invisible','=',0],['parent_category_name','=',"Medicine"]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
                all_list_1 = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',or_filters=filter_list_strr,filters=[['invisible','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image','packing_unit_master','unit_master','search_product_name','out_of_stock'},start=start,page_length=page_length)
                if len(all_list_1) != 10:
                    print("100000")
                    all_list_10 = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',or_filters=filter_list,filters=[['invisible','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image','packing_unit_master','unit_master','search_product_name','out_of_stock'},start=start,page_length=page_length)
                    all_list =  all_list_1 + all_list_10
                # if len (all_list_10) != [] :
                #     print("all10notnull")
                    
                else:
                    print("all10null")
                    all_list = all_list_1

                # all_list = all_list_3 + all_list_1 + all_list_2
            else:
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',or_filters=[['search_product_name','like',"%"+a+"%"],['brand_name','like',"%"+a+"%"]],filters=[['invisible','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image','packing_unit_master','unit_master','search_product_name','out_of_stock'},start=start,page_length=page_length)

            # all_list = frappe.get_list('Product Master',or_filters=[['product_name','like',"%"+keys+"%"],['brand_name','like',"%"+keys+"%"]],filters=[['out_of_stock','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
            for i in all_list:
                i["quantity"] = 0
                product["products"].append(i)
            return product
        # else:
        #     all_list = []
        #     if len(b) > 1:
        #         filter_list = []
        #         print("aaaaaa")
        #         filter_list_strr = []
        #         c = keys.replace(" ","%")
        #         strr='product_name','like',"%"+c+"%"
        #         filter_list_strr.append(strr)
        #         print("bbbbbbb")
        #         for i in b:
        #             e = 'product_name','like',"%"+i+"%"
        #             # [['product_name','like',"%"+i+"%"],['brand_name','like',"%"+i+"%"]]
        #             filter_list.append(e)
        #         # all_list_1 = frappe.get_list('Product Master',or_filters=filter_list,filters=[['out_of_stock','=',0],['invisible','=',0],['parent_category_name','!=',"Medicine"]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
        #         # all_list_2 = frappe.get_list('Product Master',or_filters=filter_list,filters=[['out_of_stock','=',0],['invisible','=',0],['parent_category_name','=',"Medicine"]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
        #         # all_list_3 = frappe.get_list('Product Master',filters=[['search_product_name','like',"%"+keys+"%"],['out_of_stock','=',0],['invisible','=',0],['parent_category_name','=',"Medicine"]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
        #         all_list_1 = frappe.get_list('Product Master',filters=filter_list_strr,filters=[['out_of_stock','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image','packing_unit_master','unit_master','search_product_name'},start=start,page_length=page_length)
        #         print(all_list_1,"cccccccccccc")
        #         if len(all_list_1) != 10:
        #             print("100000")
        #             all_list_10 = frappe.get_list('Product Master',or_filters=filter_list,filters=[['out_of_stock','=',0],['invisible','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image','packing_unit_master','unit_master','search_product_name'},start=start,page_length=page_length)
        #             all_list =  all_list_1 + all_list_10
        #         # if len (all_list_10) != [] :
        #         else:
        #             print("all10notnull")
        #             all_list =  all_list_1
        #         # else:
        #         #     print("all10null")
        #         #     all_list = all_list_1
        #         # all_list = all_list_3 + all_list_1 + all_list_2
        #     else:
        #         all_list = frappe.get_list('Product Master',or_filters=[['search_product_name','like',"%"+a+"%"],['brand_name','like',"%"+a+"%"]],filters=[['out_of_stock','=',0],['invisible','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image','packing_unit_master','unit_master','search_product_name'},start=start,page_length=page_length)
        #     # all_list = frappe.get_list('Product Master',or_filters=[['product_name','like',"%"+keys+"%"],['brand_name','like',"%"+keys+"%"]],filters=[['out_of_stock','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
        #     for i in all_list:
        #         i["quantity"] = 0
        #         product["products"].append(i)
        #     return product

    # if len(keys)>2:
    #     if len(customer_id)!= 0:
    #         cart = frappe.get_list("Active Cart",filters={'customer_id':customer_id},fields={"name","total_mrp"})
    #         if len(cart)!=0:
    #             product["total_mrp"] = cart[0].total_mrp
    #             for s in data_li:
    #                 all_list = data = frappe.get_all('Product Master',or_filters=[['product_name','like',"%"+s+"%"],['brand_name','like',"%"+s+"%"],['out_of_stock','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
    #                 for i in all_list:
    #                     if len(cart)!= 0:
    #                         cart_item = frappe.get_list("Active Cart Item",filters={'parent':cart[0].name},fields={"*"})
    #                         product["cart_items"] = len(cart_item)
    #                         for j in cart_item:                    
    #                             if i["name"] not in cart_item: 
    #                                 to_update_list.append(j["product_id"]) 
    #                         for ad in cart_item:        
    #                             if i["name"] == ad["product_id"]:
    #                                 i["quantity"] = ad["product_quantity"]
    #                     else:
    #                         i["quantity"] = 0
    #                     for up in to_update_list:
    #                         if(i["name"] not in to_update_list):
    #                             i["quantity"] = 0  
    #                     product["products"].append(i)    
    #             return product
    #     else:
    #         for s in data_li:
    #             all_list = data = frappe.get_all('Product Master',or_filters=[['product_name','like',"%"+s+"%"],['brand_name','like',"%"+s+"%"],['out_of_stock','=',0]],fields={'name','product_name','brand_name','mrp_price','sale_price','image'},start=start,page_length=page_length)
    #             for i in all_list:
    #                 i["quantity"] = 0
    #                 product["products"].append(i)
    #         return product
        

@frappe.whitelist()
def appointment_status(schedule_id):
    data = {}
    d_data = frappe.get_all("Schedule Appointment",filters={'name':schedule_id},fields={'*'})
    data['workflow_state'] = d_data[0]['workflow_state']
    return data

def doctor_user_create(doc,method):
    password = str(random.randint(1000,9999))
    doctor = frappe.get_doc('Registered Doctors',doc.name)
    usr = frappe.new_doc("User")
    usr.first_name = doc.name1
    usr.send_welcome_email = 0
    usr.email = doc.email_id
    usr.username = doc.email_id
    usr.new_password = "Maa@"+password
    usr.module_profile = "Doctor"
    usr.append("roles",{"role":"Doctor"})    
    user = usr.insert(ignore_permissions=True)
    doctor.password = doc.name1+"@"+password
    doctor.user_name = doc.email_id
    doctor.save(ignore_permissions=True)

@frappe.whitelist()
def test_shop_by_brnad(brand_id,start,page_length,customer_id=""):
    product = {}
    product["products"] = []
    product["cart_items"] = []
    product["total_mrp"] = []
    to_add_list = []
    to_add_qty = []
    to_update_list = []
    to_update_qty = []

    if len(customer_id)!= 0:
        cart = frappe.get_list("Active Cart",filters={'customer_id':customer_id},fields={"name","total_mrp"})
        if len(cart)!=0:
            product["total_mrp"] = cart[0]['total_mrp']
            all_list = frappe.get_all('Product Master',order_by='out_of_stock asc, modified desc',filters={'brand_name':brand_id,'invisible':0},fields={"*"},start=start,page_length=page_length)
            for i in all_list:
                if len(cart)!= 0:
                    cart_item = drop_invisible_items(frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"*"}))
                    product["cart_items"] = len(cart_item)
                    for j in cart_item:                    
                        if i["name"] not in cart_item: 
                            to_update_list.append(j["product_id"]) 
                    for ad in cart_item:        
                        if i["name"] == ad["product_id"]:
                            i["quantity"] = ad["product_quantity"]
                else:
                    i["quantity"] = 0
                for up in to_update_list:
                    if(i["name"] not in to_update_list):
                        i["quantity"] = 0  
                product["products"].append(i)    
            return product
    else:
        all_list = frappe.get_all('Product Master',order_by='out_of_stock asc, modified desc',filters={'brand_name':brand_id,'invisible':0},fields={"*"},start=start,page_length=page_length)
        for i in all_list:
            i["quantity"] = 0
            product["products"].append(i)
        return product

@frappe.whitelist()
def test_get_brand(start,page_length):
    all_list=frappe.get_all('Brand Master',fields={'brand_name','image'},start=start,page_length=page_length)
    return all_list


def sales_percentage_data(doc,method):
    print("callllllllll")
    frappe.enqueue('sindhiapp.custom_api.category_percentage_update',name=doc.name,sales_per=doc.sales_percentage)
    return

# @frappe.whitelist()
# def sales_percentage_data(name,sales_percentage):
#     print("callllllllll")
#     frappe.enqueue('sindhiapp.custom_api.category_percentage_update',name=name,sales_per=sales_percentage)
#     return "Success"

def category_percentage_update(name,sales_per):
    print("checkkkkkkkkkkkk",name,sales_per)
    cat = frappe.get_all('Product Master',or_filters=[['sub_category','=',name],['child_category','=',name]],filters=[['sub_category','!=',"Imported Items-S-CAT00002"],['todays_deals','=',0],['hot_selling','=',0]],fields={'name'})
    # cat = frappe.get_all('Product Master',or_filters=[['parent_category','=',name]],filters=[['sub_category','!=',"Imported Items-S-CAT00002"],['product_name','not like',"%@%"],['sale_price','Like',"%.9%"],['todays_deals','=',0],['hot_selling','=',0]],fields={'name'})
    
    for i in cat:
        product = frappe.get_doc('Product Master',i.name)
        amt = (float(product.mrp_price) * float(sales_per))/100
        tot_amt = product.mrp_price - round(amt)
        if product.sale_price != tot_amt and product.sales_percentage != sales_per:
            tot_s = product.mrp_price - round(tot_amt)
            product.sale_price = round(tot_amt)
            product.total_saving = round(tot_s)
            product.sales_percentage = sales_per
            product.save(ignore_permissions=True)
            frappe.db.commit()

        # sav_tot = frappe.get_doc('Product Master',i.name)
        # tot_s = sav_tot.mrp_price - sav_tot.sale_price
        # if sav_tot.total_saving != tot_s:
        #     sav_tot.total_saving = tot_s
        #     sav_tot.save(ignore_permissions=True)
        #     frappe.db.commit()

def sales_price_for_product(doc,method):
    # Use doc directly instead of re-fetching from DB to avoid overwriting user changes
    cat_data = []
    if doc.child_category:
        cat_data = frappe.get_list('Product Category',filters={'name':doc.child_category},fields={"*"})
    elif not doc.child_category and doc.sub_category:
        cat_data = frappe.get_list('Product Category',filters={'name':doc.sub_category},fields={"*"})
    elif not doc.child_category and not doc.sub_category and doc.parent_category:
        cat_data = frappe.get_list('Product Category',filters={'name':doc.parent_category},fields={"*"})
    
    if len(cat_data) != 0:
        amt = (doc.mrp_price * cat_data[0].sales_percentage)/100
        tot_amt = doc.mrp_price - amt
        if doc.sale_price != tot_amt:
            tot_s = doc.mrp_price - round(tot_amt)
            # Use db.set_value to only update specific fields without overwriting other changes
            frappe.db.set_value('Product Master', doc.name, {
                'sale_price': round(tot_amt),
                'sales_percentage': cat_data[0].sales_percentage,
                'total_saving': round(tot_s)
            }, update_modified=False)
            frappe.db.commit()

# def after_price_update_of_product(doc,method):
#     cat = frappe.get_all('Product Master',filters=[['name','=',doc.name]],fields={'*'})
#     # for i in cat:
#         # cat_data = []
#         # print(cat,"ccccccccc")
#         # print(i['child_category'],"checkkkkk")
#         # if i.child_category != None:
#         #     cat_data = frappe.get_list('Product Category',filters={'name':i.child_category},fields={"*"})
#         # elif i.child_category == None and i.sub_category != None:
#         #     cat_data = frappe.get_list('Product Category',filters={'name':i.sub_category},fields={"*"})
#         # elif i.child_category == None and i.sub_category == None and i.parent_category != None:
#         #     cat_data = frappe.get_list('Product Category',filters={'name':i.parent_category},fields={"*"})
#         # print(cat_data,"dddddddddddddddddddddddddddddddddddddd")
#         # if len(cat_data)!=0:
#     product = frappe.get_doc('Product Master',cat[0].name)
#     if product.sale_price and product.mrp_price:
#         tot_s = product.mrp_price - product.sale_price
#         per = tot_s * 100/product.mrp_price 
#         print("pppppppppppppppeeeeerrrrrrifffff",per)           
#         if product.total_saving != tot_s:
#             product.total_saving = round(tot_s)
#             product.sales_percentage = round(per)
#             product.save(ignore_permissions=True)
#             frappe.db.commit()
#     elif product.mrp_price and product.sales_percentage :
#         amt = product.mrp_price/100*product.sales_percentage
#         mrp = product.mrp_price - round(amt)
#         tot_s = product.mrp_price - round(mrp)
#         if product.total_saving != tot_s:
#             product.sale_price = round(mrp)
#             product.total_saving = round(tot_s)
#             product.save(ignore_permissions=True)
#             frappe.db.commit()


@frappe.whitelist()
def notification_list(customer_id,start,page_length):
    if("CUST" not in customer_id):
        print("customer_id",customer_id)
        customer_id = frappe.db.get_value("Customer",{"mobile_number":customer_id},['name'])
        print("new customer_id",customer_id)
    all_list = frappe.get_list('Pharma Notification',filters={'customer_id':customer_id},fields={"*"},start=start,page_length=page_length)
    if len(all_list)!=0:
        return all_list
    else:
        "No Data"

@frappe.whitelist()
def default_address_set(customer_id,address):
    if("CUST" not in customer_id):
        print("customer_id",customer_id)
        customer_id = frappe.db.get_value("Customer",{"mobile_number":customer_id},['name'])
        print("new customer_id",customer_id)
    cust = frappe.get_doc('Customer',customer_id)
    cust.default_address = address
    cust.save(ignore_permissions=True)
    return "Success"


@frappe.whitelist()
def product_get_list(parent_cat="",sub_cat="",child_cat="",customer_id="",search="",start="",page_length=""):
    original_customer_id = customer_id
    is_child = customer_id and str(customer_id).upper().startswith('CHILD-')
    if is_child:
        # Resolve CHILD-xxx → parent CUST-xxx for cart lookup
        parent_id = frappe.db.get_value('Child Customer', customer_id, 'parent_customer_id')
        if parent_id:
            customer_id = parent_id
    elif "CUST" not in str(customer_id):
        print("customer_id",customer_id)
        customer_id = frappe.db.get_value("Customer",{"mobile_number":customer_id},['name'])
        print("new customer_id",customer_id)
    print(parent_cat,sub_cat,child_cat,customer_id,search,start,page_length)
    if(parent_cat=="Chyawanprash and Honey-S-CAT00001"):
        parent_cat="Nutritional Suppliments, Health Drinks_Immunity Boosters-P-CAT91"
        sub_cat="Chawanprash Honey-S-CAT98"
    elif(parent_cat=="Diabetic Drinks and Supplements-S-CAT00001" or sub_cat=="Diabetic Drinks and Supplements-S-CAT00001"):
        parent_cat="Nutritional Suppliments, Health Drinks_Immunity Boosters-P-CAT91"
        sub_cat="Diabetic Drinks_Suppliments-S-CAT95"
    elif(parent_cat=="Green Tea & Green Coffee-S-CAT00001"):
        parent_cat="Winter Care-P-CAT00001"
        sub_cat="Green Tea & Green Coffee-S-CAT00001"
    elif(sub_cat=="Moisturizer and Cold Cream-S-CAT00001"):
        parent_cat="Beauty_Personal_Care-P-CAT128"
        sub_cat="Skin Care, Winter Care  Acne Care -S-CAT131"
        child_cat="Moisturiser  Lotions-C-CAT150"
    elif(parent_cat=="Lip Balms-S-CAT00001"):
        parent_cat="Winter Care-P-CAT00001"
        sub_cat="Lip Balms-S-CAT00001"
    

    product = {}
    product["products"] = []
    product["cart_items"] = []
    product["total_mrp"] = []
    product["default_address"] = []
    to_add_list = []
    to_add_qty = []
    to_update_list = []
    to_update_qty = []
    cust = frappe.get_list("Customer",filters={'name':customer_id},fields={"default_address"})
    if len(cust)!=0:
        if is_child:
            # For child customer: fetch their own default address (not the parent's)
            child_default_addr = frappe.db.get_value('Child Customer', original_customer_id, 'default_address')
            if child_default_addr:
                add = frappe.get_list("Address",filters={'name':child_default_addr},fields={"name","address_title","address_type","city","state","country","pincode","flat_number","lane_number","area_master","area_name","city_id"})
                product["default_address"] = add
        else:
            add = frappe.get_list("Address",filters={'name':cust[0].default_address},fields={"name","address_title","address_type","city","state","country","pincode","flat_number","lane_number","area_master","area_name","city_id"})
            product["default_address"] = add

    if is_child:
        cart = frappe.get_all("Active Cart", filters={'customer_id': customer_id, 'child_customer_id': original_customer_id}, fields=["name", "total_mrp"])
    else:
        cart = frappe.db.sql("""
            SELECT name, total_mrp FROM `tabActive Cart`
            WHERE customer_id = %s AND (child_customer_id = '' OR child_customer_id IS NULL)
        """, customer_id, as_dict=True)
    if len(cart)!=0:
        product["total_mrp"] = cart[0]['total_mrp']
        all_list = []
        if child_cat != "" and search != "":
            if parent_cat:
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'parent_category':parent_cat,'sub_category':sub_cat,'child_category':child_cat,'product_name':['like',"%"+search+"%"],'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
            else :
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'sub_category':sub_cat,'child_category':child_cat,'product_name':['like',"%"+search+"%"],'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
        elif child_cat != "" and search == "":
            if parent_cat:
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'parent_category':parent_cat,'sub_category':sub_cat,'child_category':child_cat,'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
            else:
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'sub_category':sub_cat,'child_category':child_cat,'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
        elif search != "":
            if parent_cat:
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'parent_category':parent_cat,'sub_category':sub_cat,'product_name':['like',"%"+search+"%"],'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
            else :
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'sub_category':sub_cat,'product_name':['like',"%"+search+"%"],'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
        elif parent_cat=="":
            all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'sub_category':sub_cat,'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
        elif search == "":
            if parent_cat:
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'parent_category':parent_cat,'sub_category':sub_cat,'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
            else:
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'sub_category':sub_cat,'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
        else:
            if parent_cat:
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'parent_category':parent_cat,'sub_category':sub_cat,'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
            else :
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'sub_category':sub_cat,'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
        for i in all_list:
            if len(cart)!= 0:
                cart_item = drop_invisible_items(frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"*"}))
                product["cart_items"] = len(cart_item)
                for j in cart_item:                    
                    if i["name"] not in cart_item: 
                        to_update_list.append(j["product_id"]) 
                for ad in cart_item:        
                    if i["name"] == ad["product_id"]:
                        i["quantity"] = ad["product_quantity"]
            else:
                i["quantity"] = 0
            for up in to_update_list:
                if(i["name"] not in to_update_list):
                    i["quantity"] = 0  
            product["products"].append(i)    
        return product
    else:
        all_list = []
        if child_cat != "" and search == "":
            if parent_cat:
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'parent_category':parent_cat,'sub_category':sub_cat,'child_category':child_cat,'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
            else :
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'sub_category':sub_cat,'child_category':child_cat,'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)    
        elif search != "":
            if parent_cat:
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'parent_category':parent_cat,'sub_category':sub_cat,'product_name':['like',"%"+search+"%"],'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
            else:
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'sub_category':sub_cat,'product_name':['like',"%"+search+"%"],'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
        elif parent_cat=="":
            all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'sub_category':sub_cat,'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
        else:
            if parent_cat:
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'parent_category':parent_cat,'sub_category':sub_cat,'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
            else :
                all_list = frappe.get_list('Product Master',order_by='out_of_stock asc, modified desc',filters={'sub_category':sub_cat,'invisible':0,'is_deleted':0},fields={"*"},start=start,page_length=page_length)
        for i in all_list: 
            i["quantity"] = 0
            product["products"].append(i)
        return product

@frappe.whitelist()
def new_upload_prescription_post(customer_id, prescription_details, prescription=[], days=""):
    """
    HOME PAGE Prescription Upload - Customer uploads prescription for admin to create cart
    
    API: POST /api/method/sindhiapp.custom_api.new_upload_prescription_post
    Body: {
        "customer_id": "9876543210" or "CUST-xxx",
        "prescription_details": "Notes/Details",
        "prescription": [{"filedata": "base64_image"}],
        "days": "30"
    }
    
    Use Case: Home page "Upload Prescription" button (Image 1 & 2 flow)
    - Saves prescription for admin review
    - Admin creates cart based on prescription
    - NO cart attachment (customer doesn't have cart yet)
    - Notifies admin of new upload
    """
    try:
        # Handle both mobile number and customer ID (CUST-xxx)
        original_id = customer_id
        if customer_id and "CUST" not in str(customer_id).upper():
            customer_id = frappe.db.get_value("Customer", {"mobile_number": customer_id}, ['name'])
        
        if not customer_id:
            return {"status": 400, "message": f"Customer not found for: {original_id}"}
        
        # Parse prescription images
        if isinstance(prescription, str):
            prescri = json.loads(prescription)
        else:
            prescri = prescription
        
        if not prescri or len(prescri) == 0:
            return {"status": 400, "message": "No prescription images provided"}
        
        # Create prescription document
        new_doc = frappe.new_doc("Upload Prescription")
        new_doc.customer_id = customer_id
        new_doc.days = days or "1"
        new_doc.prescription_details = prescription_details
        new_doc.insert(ignore_permissions=True)
        frappe.db.commit()
        
        prescription_name = new_doc.name
        
        # Upload images using Frappe's native file handling
        characters = string.ascii_letters
        uploaded_images = []
        
        for idx, img in enumerate(prescri):
            if isinstance(img, str):
                try:
                    img = json.loads(img)
                except:
                    pass
            
            if isinstance(img, dict):
                filedata = img.get('filedata', '')
            else:
                filedata = str(img)
            
            if not filedata:
                continue
            
            random_name = ''.join(random.choice(characters) for _ in range(8))
            name_png = random_name + ".png"
            
            try:
                import base64
                
                # Remove data URL prefix if present
                if ',' in filedata:
                    filedata = filedata.split(',')[1]
                
                file_content = base64.b64decode(filedata)
                
                from frappe.utils.file_manager import save_file
                file_doc = save_file(
                    fname=name_png,
                    content=file_content,
                    dt="Upload Prescription",
                    dn=prescription_name,
                    is_private=0
                )
                
                if file_doc and file_doc.file_url:
                    uploaded_images.append(file_doc.file_url)
                    
            except Exception as upload_err:
                frappe.log_error(f"Home page prescription upload failed: {str(upload_err)}", "Home Prescription Upload")
                continue
        
        if not uploaded_images:
            frappe.delete_doc("Upload Prescription", prescription_name, force=True)
            frappe.db.commit()
            return {"status": 400, "message": "Failed to upload images"}
        
        # Add images to child table
        new_doc = frappe.get_doc("Upload Prescription", prescription_name)
        for file_url in uploaded_images:
            new_child = frappe.new_doc("Refill Order Child Table")
            new_child.update({"image": file_url})
            new_doc.append("prescription", new_child)
        
        new_doc.save(ignore_permissions=True)
        frappe.db.commit()
        
        # Get customer details for notification
        customer = frappe.get_doc("Customer", customer_id)
        customer_name = customer.full_name or customer.name
        customer_mobile = customer.mobile_number or ""
        
        # Notify admin about new prescription upload
        try:
            notify_admin_prescription_upload(
                prescription_id=prescription_name,
                customer_id=customer_id,
                customer_name=customer_name,
                customer_mobile=customer_mobile,
                source="Home Page"
            )
        except Exception as notify_err:
            frappe.log_error(f"Admin notification failed: {str(notify_err)}", "Prescription Admin Notify")
        
        return {
            "status": 200,
            "message": "Prescription uploaded successfully. Our team will review and prepare your order.",
            "prescription_id": prescription_name,
            "images_count": len(uploaded_images)
        }
        
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "Home Page Prescription Upload Error")
        return {"status": 500, "message": str(e)}


def notify_admin_prescription_upload(prescription_id, customer_id, customer_name, customer_mobile, source=""):
    """
    Send notification to admin when a new prescription is uploaded
    """
    try:
        # Create a Pharma Notification for admin
        notification = frappe.new_doc("Pharma Notification")
        notification.title = f"New Prescription Upload from {source}"
        notification.message = f"Customer: {customer_name} ({customer_mobile})\nPrescription ID: {prescription_id}\nSource: {source}\nAction Required: Review and create order"
        notification.notification_type = "Prescription Upload"
        notification.reference_doctype = "Upload Prescription"
        notification.reference_name = prescription_id
        notification.insert(ignore_permissions=True)
        frappe.db.commit()
        
        frappe.logger().info(f"Admin notified for prescription: {prescription_id}")
        
    except Exception as e:
        frappe.log_error(f"Failed to create admin notification: {str(e)}", "Admin Notification Error")


@frappe.whitelist()
def similar_products_non_medicine(customer_id,product_id,start,page_length):
    if("CUST" not in customer_id):
        print("customer_id",customer_id)
        customer_id = frappe.db.get_value("Customer",{"mobile_number":customer_id},['name'])
        print("new customer_id",customer_id)
    product = {}
    product["products"] = []
    product["cart_items"] = []
    product["total_mrp"] = []
    parent_category = frappe.db.get_value("Product Master",product_id,"parent_category")
    if(parent_category):
        all_list = frappe.get_all('Product Master',filters=[['parent_category','=',parent_category],['invisible','=',0],['name','!=',product_id]],fields={"name","product_name","mrp_price","sale_price","image","search_product_name","out_of_stock"},start=start,page_length=page_length,order_by='out_of_stock asc, creation desc')
        for i in all_list:
            i["product_quantity"] = 0
            product["products"].append(i)
    return product
 

@frappe.whitelist()
def similar_product(customer_id,product_id,composition_salt,start,page_length):
    product = {}
    product["products"] = []
    product["cart_items"] = []
    product["total_mrp"] = []
    data = frappe.get_doc('Product Master',product_id)
    all_list = frappe.get_all('Product Master',filters=[['composition_salt','=',composition_salt],['packing_unit_master','=',data.packing_unit_master],['invisible','=',0],['name','!=',product_id]],fields={"name","product_name","mrp_price","sale_price","image","search_product_name","packing_unit_master","out_of_stock"},start=start,page_length=page_length,order_by='out_of_stock asc, creation desc')
    for i in all_list:
        i["product_quantity"] = 0
        product["products"].append(i)
    return product


# def active_cart_amounts(doc,method):
#     act_item = frappe.get_list('Active Cart Item',filters={'parent':doc.name},fields=["*"]) 
#     total_mrp = 0
#     sale_price = 0
#     tot_sav = 0
#     delivery_c = 0
#     for i in act_item:
#         multiply = float(i.product_sale_price) * float(i.product_quantity)
#         total_mrp += multiply
#         sale_price = float(i.product_mrp) - float(i.product_sale_price)
#         tot_sav += sale_price * float(i.product_quantity)

# @frappe.whitelist()
# def go_to_advance_work(source_name, target_doc=None,ignore_permissions=False):
#     # target_doc = customer_id
#     def set_missing_values(source, target):
#         target.associated_to_project = source.name
#     # data = frappe.get_doc('Upload Prescription',source_name)
#     # cart = frappe.get_list('Active Cart',filters={'customer_id':data.customer_id},fields={'name'})
#     doclist = get_mapped_doc("Upload Prescription", source_name,
#         {
#             "Upload Prescription": {
#             "doctype": "Active Cart"
#             },
#         }, target_doc, set_missing_values, ignore_permissions=ignore_permissions)
#     return doclist

@frappe.whitelist()
def active_cart_open(customer_id):
    # data = frappe.get_doc('Upload Prescription',source_name)
    cart = frappe.get_list('Active Cart',filters={'customer_id':customer_id},fields={'name'})
    return cart

def search_product_name_set(doc,method):
    # DEBUG: Log to verify hook is running with correct data
    print(f"[DEBUG] search_product_name_set called for {doc.name}")
    print(f"[DEBUG] invisible value in doc: {doc.invisible}")

    # Skip price calculation if mrp_price or sales_percentage not set yet
    # (e.g. new products synced from Marg before Frappe team grooms them)
    if not doc.mrp_price or doc.sales_percentage is None:
        return

    amt = round(doc.mrp_price)/100*doc.sales_percentage
    mrp = round(doc.mrp_price) - round(amt)
    tot_s = round(doc.mrp_price) - round(mrp)
    if doc.total_saving != tot_s:
        # Update values on current doc and use db.set_value to avoid triggering hooks again
        print(f"[DEBUG] Updating sale_price to {round(mrp)}, total_saving to {round(tot_s)}")
        frappe.db.set_value('Product Master', doc.name, {
            'sale_price': round(mrp),
            'total_saving': round(tot_s)
        }, update_modified=False)
        # Removed frappe.db.commit() - Frappe handles commits automatically
        # Manual commit during save can cause lock issues in concurrent requests

    frappe.enqueue('sindhiapp.custom_api.category_price_update',name=doc.name,sales_price=doc.sale_price,p_mrp=doc.mrp_price)


# def price_update(doc,method):
    # frappe.enqueue('sindhiapp.custom_api.category_price_update',name=doc.name,sales_price=doc.sale_price,p_mrp=doc.mrp_price)

def category_price_update(name,sales_price,p_mrp):
    cart_data = frappe.get_all('Active Cart',fields={"name"})
    for i in cart_data:
        items = frappe.get_list('Active Cart Item',filters={'parent':i.name,'product_id':name},fields={'name'})
        if len(items)!=0:
            for it in items:
                i_data = frappe.get_doc('Active Cart Item',it.name)
                i_data.product_mrp = p_mrp
                i_data.product_sale_price = sales_price
                i_data.save()
    up_data = frappe.get_all('Upload Prescription',fields={"name"},filters=[['workflow_state','!=',"Approved"]])
    for i in up_data:
        items = frappe.get_list('Upload Prescription Item',filters={'parent':i.name,'product_id':name},fields={'name'})
        if len(items)!=0:
            for it in items:
                i_data = frappe.get_doc('Upload Prescription Item',it.name)
                i_data.product_mrp = p_mrp
                i_data.product_sale_price = sales_price
                i_data.save()

    refill = frappe.get_all('Refill Schedule Order',fields={"name"})
    for i in refill:
        items = frappe.get_list('Active Cart Item',filters={'parent':i.name,'product_id':name},fields={'name'})
        if len(items)!=0:
            for it in items:
                i_data = frappe.get_doc('Active Cart Item',it.name)
                i_data.product_mrp = p_mrp
                i_data.product_sale_price = sales_price
                i_data.save()

@frappe.whitelist()
def remove_coupon_code(cart_id):
    cart = frappe.get_doc("Active Cart",cart_id)
    if cart.applied_coupon_code != None and len(cart.applied_coupon_code)!=0:
        cart.reload()
        cart.applied_coupon_code = ""        
        cart.discounted_amount = cart.total_saving
        cart.save()
        return "Success"
    else:
        return "No Coupon Code Applied"
    
# @frappe.whitelist()
# def you_save_for_product():
#     cat = frappe.get_all('Product Master',filters=[['parent_category','!=',""],['out_of_stock','=',0],['sale_price','=',0.00],['invisible','=',0]],fields={'*'})
#     print(cat[0].name,"proddddd")
#     for i in cat:
#         cat_data = []
#         # print(cat,"ccccccccc")
#         # print(i['child_category'],"checkkkkk")
#         if i.child_category != None:
#             cat_data = frappe.get_list('Product Category',filters={'name':i.child_category},fields={"*"})
#         elif i.child_category == None and i.sub_category != None:
#             cat_data = frappe.get_list('Product Category',filters={'name':i.sub_category},fields={"*"})
#         elif i.child_category == None and i.sub_category == None and i.parent_category != None:
#             cat_data = frappe.get_list('Product Category',filters={'name':i.parent_category},fields={"*"})
#         # print(cat_data,"dddddddddddddddddddddddddddddddddddddd")
#         print(cat_data,"ccattttttttttt")
#         if len(cat_data)!=0:
#             print("poasss")
#             product = frappe.get_doc('Product Master',i.name)
#             amt = (product.mrp_price * cat_data[0].sales_percentage)/100
#             tot_amt = product.mrp_price - amt
#             if product.sale_price != tot_amt:
#                 print("saleeeeeeeee Pricee")
#                 print(round(tot_amt),"rrooooouuunnnnd")
#                 # sav = product.mrp_price - tot_amt
#                 # product.total_saving = round(sav)
#                 product.sale_price = round(tot_amt)
#                 product.sales_percentage = cat_data[0].sales_percentage
#                 # product.save(ignore_permissions=True)
#                 # frappe.db.commit()
#                 tot_s = product.mrp_price - round(tot_amt)
#                 if product.total_saving != tot_s:
#                     product.total_saving = tot_s
#                     print("ifff passs")
#                 product.save(ignore_permissions=True)
#                 print("Saveeeeeee")
#                 frappe.db.commit()
#     return "Succcess",len(cat)


# @frappe.whitelist()
# def you_save_not_set_product():
#     cat = frappe.get_all('Product Master',filters=[['sub_category','!=',"Imported Items-S-CAT00002"],['todays_deals','=',0],['hot_selling','=',0],['out_of_stock','=',0],['sale_price','=',0.00],['invisible','=',0]],fields={'*'})
    # print(cat[0].name,"proddddd")/
    # for i in cat:
    #     cat_data = []
    #     # print(cat,"ccccccccc")
    #     # print(i['child_category'],"checkkkkk")
    #     if i.child_category != None:
    #         cat_data = frappe.get_list('Product Category',filters={'name':i.child_category},fields={"*"})
    #     elif i.child_category == None and i.sub_category != None:
    #         cat_data = frappe.get_list('Product Category',filters={'name':i.sub_category},fields={"*"})
    #     elif i.child_category == None and i.sub_category == None and i.parent_category != None:
    #         cat_data = frappe.get_list('Product Category',filters={'name':i.parent_category},fields={"*"})
    #     # print(cat_data,"dddddddddddddddddddddddddddddddddddddd")
    #     print(cat_data,"ccattttttttttt")
    #     if len(cat_data)!=0:
    #         print("poasss")
    #         product = frappe.get_doc('Product Master',i.name)
    #         amt = (product.mrp_price * cat_data[0].sales_percentage)/100
    #         tot_amt = product.mrp_price - amt
    #         if product.sale_price != tot_amt:
    #             print("saleeeeeeeee Pricee")
    #             print(round(tot_amt),"rrooooouuunnnnd")
    #             # sav = product.mrp_price - tot_amt
    #             # product.total_saving = round(sav)
    #             product.sale_price = round(tot_amt)
    #             product.sales_percentage = cat_data[0].sales_percentage
    #             # product.save(ignore_permissions=True)
    #             # frappe.db.commit()
    #             tot_s = product.mrp_price - round(tot_amt)
    #             if product.total_saving != tot_s:
    #                 product.total_saving = tot_s
    #                 print("ifff passs")
    #             product.save(ignore_permissions=True)
    #             print("Saveeeeeee")
    #             frappe.db.commit()
    # return "Succcess",len(cat)

@frappe.whitelist()
# def active_cart_create_order(cart_id,order_date,address_id,payment_mode,delivery_time,delivery_date,prescription={}):
def active_cart_create_order(cart_id, payment_mode="Cash On Delivery", child_customer_id=None, customer_id=None):
    # App sends CHILD-xxx as customer_id (same param used in all APIs)
    # Promote it to child_customer_id so all downstream logic works
    if not child_customer_id and customer_id and str(customer_id).upper().startswith('CHILD-'):
        child_customer_id = customer_id
    # Out-of-stock items are silently left out of the order and stay in the cart
    from sindhiapp.stock_utils import split_cart_items
    raw_items = frappe.get_list('Active Cart Item',filters={'parent':cart_id},fields={"*"})
    invisible_dropped = len(raw_items) - len(drop_invisible_items(raw_items))
    active_item, dropped_items = split_cart_items(raw_items)
    if dropped_items or invisible_dropped:
        if not active_item:
            frappe.msgprint("No orderable items in cart. All items are out of stock or unavailable.")
            return False
        from sindhiapp.api import active_cart_amounts
        active_cart_amounts(frappe.get_doc('Active Cart', cart_id), "update")
        frappe.db.commit()
    active_data = frappe.get_list('Active Cart',filters={'name':cart_id},fields={"*"})
    if not active_data:
        frappe.msgprint(f"No Active Cart")
        return False
    if not active_data[0]['address']:
        frappe.msgprint(f"Address not found of Customer")
        return False

    # Auto-detect child customer from cart address (no app-side parameter needed)
    # When child books, cart address = CHILD-xxx-AddressType, stored as default_address in tabChild Customer
    if not child_customer_id:
        cart_address = active_data[0].get('address')
        if cart_address:
            detected_child = frappe.db.get_value('Child Customer', {'default_address': cart_address}, 'name')
            if detected_child:
                child_customer_id = detected_child

    cust = frappe.get_list('Customer',filters={'name':active_data[0]['customer_id']},fields={'default_address'})
    # add = frappe.get_list("Address",filters={'name':cust[0].default_address},fields={"*"})
    address = frappe.get_list('Address',filters=[['name',"=",active_data[0]['address']],['is_delete',"=",0]],fields={"*"},order_by='creation')

    today = date.today()

    # Resolve child customer name and mobile if order is being placed for a child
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

    if len(active_item)!= 0:
        for i in active_data:
            new_doc = frappe.new_doc('Order')
            new_doc.customer_id = i["customer_id"]
            new_doc.customer_name = child_name_override if child_name_override else i["customer_name"]
            new_doc.customer_mobno = child_mobile_override if child_mobile_override else i["customer_mob_no"]
            new_doc.order_date = today
            new_doc.payment_mode = payment_mode            
            new_doc.total_gst_applied = i["total_gst_applied"]
            new_doc.total_mrp = round(i["total_mrp"])
            new_doc.total_saving = round(i["total_saving"])
            new_doc.total_amount_payable = round(i["total_amount_payable"])          
            new_doc.applied_coupon_code = i["applied_coupon_code"]
            new_doc.discounted_amount = round(i["discounted__amount"])
            new_doc.delivery_charges = i["delivery_charges"]
            new_doc.upload_prescription = i["upload_prescription_id"]
            new_doc.delivery_mode = i['delivery_mode']
            if i['delivery_mode']=="Delivery":
                new_doc.address = i['address']
                new_doc.types = address[0]['address_type']
                new_doc.area_master = address[0]['area_master']
                new_doc.address_title = address[0]['address_title']
                new_doc.address_line1 = address[0]['address_title']
                new_doc.address_line2 = address[0]['address_line2']
                new_doc.flat_number = address[0]['flat_number']
                new_doc.lane_number = address[0]['lane_number']
                new_doc.city = address[0]['city']
                new_doc.pincode = address[0]['pincode']
                new_doc.state = address[0]['state']
                new_doc.delivery_date = i['delivery_date']
                new_doc.delivery_time = i['delivery_time_slot']
            # if len(prescription) != 17:
            #     prescri = json.loads(prescription)
            #     characters = string.ascii_letters
            #     random_name = ''.join(random.choice(characters) for i in range(8))
            #     name_png = random_name + str(".png")
            #     print("presssssssssssscccccription")
            #     for i in prescri:
            #         url = "https://demo10.vcto.in/api/method/uploadfile"
            #         payload={'filedata':i['filedata'],
            #         'filename': name_png,
            #         'from_form': '"1"'}
            #         files=[

            #         ]
            #         headers = {
            #         'Authorization': 'Token b0dd2831e113694:51bc8cd141391e1',
            #         'Accept': 'application/json',
            #         'Cookie': 'full_name=Guest; sid=Guest; system_user=no; user_id=Guest; user_image=; full_name=Guest; sid=Guest; system_user=no; user_id=Guest; user_image=; full_name=Guest; sid=Guest; system_user=no; user_id=Guest; user_image='
            #         }

            #         response = requests.request("POST", url, headers=headers, data=payload, files=files)

            #         print(response.text)
            #         file_urll = json.loads(response.text)
            #         prescription_data = file_urll['message']['file_url']

            # new_doc.prescription = prescription_data
            for j in active_item:
                product_m = frappe.get_doc('Product Master',j["product_id"])
                new_child = frappe.new_doc("Order Item")
                if j['packing_unit_master'] != None and j['packing_unit_master'] != "":
                    new_child.update({'product_id' : j["product_id"],'product_quantity' : j["product_quantity"],'product_name':j["product_name"],'product_mrp':j["product_mrp"],'product_sale_price':j["product_sale_price"],'product_image':j["product_image"],'unit_master':j['unit_master'],'packing_unit_master':j['packing_unit_master'],'loose_medicine':j['loose_medicine']})
                else:
                    new_child.update({'product_id' : j["product_id"],'product_quantity' : j["product_quantity"],'product_name':j["product_name"],'product_mrp':j["product_mrp"],'product_sale_price':j["product_sale_price"],'product_image':j["product_image"],'unit_master':product_m.unit_master,'packing_unit_master':product_m.packing_unit_master,'loose_medicine':j['loose_medicine']})
                new_doc.append("item",new_child)
            try: 
                new_doc.insert()
                # After insert, override with child data using set_value (direct SQL).
                # Must happen AFTER insert because Frappe's fetch_from auto-fills
                # customer_name from the Customer link during insert, overwriting pre-insert values.
                # Also: DB column is customer_mob_no but ORM attr is customer_mobno — set_value
                # uses the exact DB column name, so it is guaranteed to work.
                if child_doc_found:
                    frappe.db.set_value("Order", new_doc.name, "customer_name", child_name_override)
                    frappe.db.set_value("Order", new_doc.name, "customer_mob_no", child_mobile_override)
                    frappe.db.set_value("Order", new_doc.name, "child_customer_id", child_customer_id)
                frappe.db.commit()                        
            except Exception as e :
                frappe.msgprint(f"{e}")
                return False
            print("savvveeee")

                
        
        # remove only the items that went into the order; out-of-stock ones stay in the cart
        for c in active_item:
            add_del = frappe.db.delete('Active Cart Item',c["name"])
        cart_data = frappe.get_doc('Active Cart',cart_id)
        cart_data.applied_coupon_code = ""
        cart_data.discounted__amount = 0
        cart_data.delivery_charges = 0
        cart_data.total_gst_applied = 0
        cart_data.total_mrp = 0
        cart_data.total_saving = 0
        cart_data.total_amount_payable = 0
        cart_data.upload_prescription_id = "Null"
        cart_data.delivery_mode = ""
        cart_data.delivery_date = ""
        cart_data.delivery_time_slot = ""
        cart_data.address = ""
        cart_data.call_done = 0
        cart_data.urgent_delivery = 0
        try: 
            cart_data.save() 
        except Exception as e :
            frappe.msgprint(f"{e}")
            return False        
        print("deleteeeee")           
        return "Success"
    
@frappe.whitelist()
def cancelled_order(order_id):
    order_d = frappe.get_doc('Order',order_id)

    # Check if urgent/express delivery - no cancellation allowed
    if order_d.delivery_time == "30 Min Delivery":
        return {"status": "error", "message": "Express delivery orders cannot be cancelled", "is_cancelled": 0}

    # Check if Razorpay order is older than 24 hours - no cancellation allowed
    if order_d.payment_mode == "Razorpay":
        from datetime import datetime, timedelta
        CANCELLATION_WINDOW_HOURS = 24  # Hardcoded 24 hours limit
        order_creation_time = order_d.creation
        current_time = datetime.now()
        time_difference = current_time - order_creation_time

        if time_difference > timedelta(hours=CANCELLATION_WINDOW_HOURS):
            return {"status": "error", "message": "Razorpay orders can only be cancelled within 24 hours", "is_cancelled": 0}

    if order_d.workflow_state == "Order Placed":
        # Use direct DB update to bypass workflow transition permission checks.
        # save() with ignore_permissions=True still validates workflow role transitions,
        # which fails for child/guest customers who lack the cancellation role.
        frappe.db.set_value("Order", order_id, {
            "workflow_state": "Cancelled",
            "cancellation_reason": "Cancel Order from App"
        })
        frappe.db.commit()

        # --- Refund logic ---
        # frappe.db.set_value above does NOT fire doc events, so the Order
        # on_update hook never runs for this path. Refund the wallet explicitly
        # (idempotent via Cancellation-<order_id>).
        refund_info = {"wallet_refunded": 0, "razorpay_refunded": 0}

        from sindhiapp.wallet_referral_events import _handle_wallet_refund_on_cancel
        refund_info["wallet_refunded"] = flt(_handle_wallet_refund_on_cancel(order_d), 2)

        # Razorpay refund for the amount paid online (net of wallet)
        if order_d.payment_mode == "Razorpay" and getattr(order_d, "rzp_payment_id", None):
            from sindhiapp.payments import refund_razorpay_payment
            razorpay_amount = int(flt(order_d.total_amount_payable, 2))
            if razorpay_amount > 0:
                rzp_result = refund_razorpay_payment(order_d, razorpay_amount)
                if rzp_result and not rzp_result.get("error"):
                    refund_info["razorpay_refunded"] = razorpay_amount
                    refund_info["razorpay_refund_id"] = rzp_result.get("refund_id")
                    refund_info["razorpay_refund_status"] = rzp_result.get("status")
                elif rzp_result and rzp_result.get("error"):
                    refund_info["razorpay_refund_error"] = rzp_result.get("error")

        return {
            "status": "success",
            "message": "Order Cancelled",
            "is_cancelled": 1,
            "refund": refund_info
        }
    elif order_d.workflow_state == "Order Accepted":
        return {"status": "error", "message": "Your order is accepted - no cancellation allowed", "is_cancelled": 0}
    elif order_d.workflow_state == "Order In Process":
        return {"status": "error", "message": "Your order is being processed - no cancellation allowed", "is_cancelled": 0}
    elif order_d.workflow_state == "Out For Delivery":
        return {"status": "error", "message": "Your order is out for delivery - no cancellation allowed", "is_cancelled": 0}
    elif order_d.workflow_state == "Delivered":
        return {"status": "error", "message": "Your order is already delivered", "is_cancelled": 0}
    elif order_d.workflow_state == "Cancelled":
        return {"status": "error", "message": "Your order is already cancelled", "is_cancelled": 0}
    else:
        return {"status": "error", "message": "Order cannot be cancelled", "is_cancelled": 0}


@frappe.whitelist()
def check_order_cancellable(order_id):
    """Check if order can be cancelled - use this before showing cancel button or before cancel action"""
    from datetime import datetime, timedelta
    CANCELLATION_WINDOW_HOURS = 24  # Hardcoded 24 hours limit

    order_d = frappe.get_doc('Order', order_id)

    # Express delivery orders cannot be cancelled
    is_urgent = order_d.delivery_time == "30 Min Delivery"

    # Check if Razorpay order is older than 24 hours
    is_razorpay_expired = False
    if order_d.payment_mode == "Razorpay":
        order_creation_time = order_d.creation
        current_time = datetime.now()
        time_difference = current_time - order_creation_time
        if time_difference > timedelta(hours=CANCELLATION_WINDOW_HOURS):
            is_razorpay_expired = True

    is_cancellable = 1 if (order_d.workflow_state == "Order Placed" and not is_urgent and not is_razorpay_expired) else 0

    return {
        "order_id": order_id,
        "workflow_state": order_d.workflow_state,
        "is_cancellable": is_cancellable,
        "is_urgent": 1 if is_urgent else 0,
        "is_razorpay_expired": 1 if is_razorpay_expired else 0
    }


@frappe.whitelist()
def Refill_Order_enable_dis(refill_id,status=""):
    if status == 1:
        refill = frappe.get_doc('Refill Schedule Order',refill_id)
        refill.enable = 1
        refill.save()
        return "Refill Schedule Order Enable"
    elif status == 0:
        refill = frappe.get_doc('Refill Schedule Order',refill_id)
        refill.enable = 0
        refill.save()
        return "Refill Schedule Order Disable"

@frappe.whitelist()
def sale_per_tot_save():
    cat = frappe.get_all('Product Master',filters=[['sales_percentage','=',0],['out_of_stock','=',0],['invisible','=',0]],fields={'*'})
    # return len(cat)
    for i in cat:
        cat_data = []
        print(cat,"ccccccccc")
        print(i['child_category'],"checkkkkk")
        # if i.child_category != None:
        #     cat_data = frappe.get_list('Product Category',filters={'name':i.child_category},fields={"*"})
        # elif i.child_category == None and i.sub_category != None:
        #     cat_data = frappe.get_list('Product Category',filters={'name':i.sub_category},fields={"*"})
        # elif i.child_category == None and i.sub_category == None and i.parent_category != None:
        #     cat_data = frappe.get_list('Product Category',filters={'name':i.parent_category},fields={"*"})
        # print(cat_data,"dddddddddddddddddddddddddddddddddddddd")
        # if len(cat_data)!=0:
        product = frappe.get_doc('Product Master',i.name)
        amt = (product.mrp_price * 10)/100
        tot_amt = product.mrp_price - amt
        if product.sale_price != tot_amt:
            print(round(tot_amt),"rrooooouuunnnnd")
            product.sale_price = round(tot_amt)
            product.sales_percentage = 10
            # product.save(ignore_permissions=True)
            # frappe.db.commit()
            tot_s = product.mrp_price - round(tot_amt)
            if product.total_saving != tot_s:
                product.total_saving = tot_s
            product.save(ignore_permissions=True)
            frappe.db.commit()
    return "Success"

@frappe.whitelist()
def error_log_api(title,error_response):
    data = frappe.new_doc('Error Log')
    data.method = title
    data.error = error_response
    data.insert()
    frappe.db.commit()
    return "Success"

@frappe.whitelist()
def category_list(category,mode,start,page_length):
    data = {}
    data["category"] =[]
    categorys = frappe.get_list('Doctors Category',fields={'name','images'},start=start,page_length=page_length)
    data["category"] = categorys
    data["doctor_list"] = []
    if len(category)!= 0:
        if mode == "Online":
            if category == "All":
                d_list = frappe.get_list('Registered Doctors',filters={'enable':1,'doctor_online':1},fields={'*'},start=start,page_length=page_length)
                data["doctor_list"] = d_list
                return data
            else:
                # d_list2 = frappe.get_list('Registered Doctors',filters={'doctors_category':category,'enable':1},fields={'*'})
                d_list2 = frappe.get_list('Registered Doctors',filters={'enable':1,'doctor_online':1,'doctors_category':category},fields={'*'},start=start,page_length=page_length)
                data["doctor_list"] = d_list2
                return data
        elif mode == "Offline":
            if category == "All":
                d_list = frappe.get_list('Registered Doctors',filters={'enable':1,'doctor_offline':1},fields={'*'},start=start,page_length=page_length)
                data["doctor_list"] = d_list
                return data
            else:
                # d_list2 = frappe.get_list('Registered Doctors',filters={'doctors_category':category,'enable':1},fields={'*'})
                d_list2 = frappe.get_list('Registered Doctors',filters={'enable':1,'doctor_offline':1,'doctors_category':category},fields={'*'},start=start,page_length=page_length)
                data["doctor_list"] = d_list2
                return data
    else:
        return "No Data"

@frappe.whitelist()
def doctor_category_list(category,start,page_length):
    data = frappe.get_list('Registered Doctors',filters={'category':category},fields={'*'},start=start,page_length=page_length)
    if len(data)!= 0:
        return data
    else:
        return "No Data"
    
@frappe.whitelist()
def delete_item_in_cart(item_id,cart_id):
    frappe.db.delete('Active Cart Item',item_id)
    cart = frappe.get_doc('Active Cart',cart_id)
    cart.reload()
    cart.save()
    return "Success"

@frappe.whitelist()
def urgent_delivery_call(cart_id,urgent_delivery):
    frappe.logger().info(f"=== Active Cart Issue Check ==={cart_id}----{urgent_delivery}")     
    data = frappe.get_doc('Active Cart',cart_id)    
    try :        
        data.reload()
        data.urgent_delivery = urgent_delivery    
        data.save()
    except Exception as e:
        frappe.logger().info(f"=== errorororororro ==={str(e)}")     
    return "Success"

def change_search_added():
    products = frappe.get_all("Product Master",filters={"search_added":1})

    for product in products:
        product = frappe.get_doc("Product Master",product.name)
        product.search_added = 0
        product.save()
        frappe.db.commit()

def run_cron_for_search():
    delete_collection("Product Master")
    payload = json.dumps({
    "name": "Product Master",
    "fields": [
        {
        "name": "product_name",
        "type": "string"
        },
        {
        "name": "search_product_name",
        "type": "string"
        },
        {
        "name": "brand_name",
        "type": "string"
        },
        {
        "name": "composition_salt",
        "type": "string"
        },
        {
        "name": "product_description",
        "type": "string"
        },
        {
        "name": "product_info",
        "type": "string"
        },
        {
        "name": "tagging",
        "type": "string"
        },
        {
        "name": "search_tagging",
        "type": "string"
        },
        {
        "name": "out_of_stock",
        "type": "int32"
        },
        {
        "name": "is_deleted",
        "type": "int32"
        },
        {
        "name": "search_orderby",
        "type": "int32",
        "sort": True
        }
    ]
    })    
    create_collection("Product Master",payload)
    print("create collection")
    send_products_to_elastic_search()

def send_products_to_elastic_search():
    products = frappe.get_all("Product Master",filters={"is_deleted":0,"invisible":0},fields=["name"])
    for product in products:
        product = frappe.get_doc("Product Master",product.name).as_dict()
        product["id"] = product["name"]
        del product["creation"]
        del product["modified"]
        del product["multiple_images"]
        if(product["search_tagging"] == None):
            product["search_tagging"] = ""
        if(not product["product_description"]):
            product["product_description"] = ""
        if(not product["composition_salt"]):
            product["composition_salt"] = ""
        if(not product["product_info"]):
            product["product_info"] = ""
        if(not product["tagging"]):
            product["tagging"] = ""
        if(not product["search_orderby"]):
            product["search_orderby"] = 0
        insert_document("Product Master",product)
        


def update_typesense_collection(doc,method):
    """Queue Typesense update to run in background - prevents save timeouts"""
    frappe.enqueue(
        'sindhiapp.custom_api._sync_typesense_document',
        queue='short',
        timeout=60,
        # run only after the save is committed, so the worker reads the updated price
        enqueue_after_commit=True,
        doc_name=doc.name,
        # invisible products are treated like deleted ones: removed from the search index
        is_deleted=doc.get('is_deleted') or doc.get('invisible'),
        out_of_stock=doc.get('out_of_stock')
    )

def _sync_typesense_document(doc_name, is_deleted=False, out_of_stock=False):
    """Background job to sync document to Typesense"""
    try:
        from sindhiapp.typesense_function import upsert_document, delete_document
        
        # out-of-stock products stay in the search index (flagged); only deleted products are removed
        if is_deleted:
            delete_document("Product Master", doc_name)
        else:
            doc = frappe.get_doc("Product Master", doc_name)
            product = doc.as_dict()
            product["id"] = product["name"]
            
            # Clean up fields
            for field in ["creation", "modified", "multiple_images"]:
                if field in product:
                    del product[field]
            
            # Set defaults for empty fields
            product["search_tagging"] = product.get("search_tagging") or ""
            product["product_description"] = product.get("product_description") or ""
            product["composition_salt"] = product.get("composition_salt") or ""
            product["product_info"] = product.get("product_info") or ""
            product["tagging"] = product.get("tagging") or ""
            
            upsert_document("Product Master", product)
    except Exception as e:
        frappe.log_error(f"Typesense sync failed for {doc_name}: {str(e)}", "Typesense Sync Error")    


def remove_invisible_products_from_search():
    """One-time backfill: drop already-invisible products from the Typesense index.

    Run off-peak:  bench --site <site> execute sindhiapp.custom_api.remove_invisible_products_from_search
    """
    from sindhiapp.typesense_function import delete_document
    names = frappe.get_all("Product Master", filters={"invisible": 1}, pluck="name")
    for name in names:
        delete_document("Product Master", name)
    print(f"Removed {len(names)} invisible products from the search index")
    return len(names)


def reindex_out_of_stock_products():
    """One-time backfill: add already-flagged out-of-stock products to the Typesense index.

    Run off-peak:  bench --site <site> execute sindhiapp.custom_api.reindex_out_of_stock_products
    """
    names = frappe.get_all("Product Master", filters={"out_of_stock": 1, "is_deleted": 0}, pluck="name")
    for name in names:
        _sync_typesense_document(name, is_deleted=False, out_of_stock=True)
    print(f"Re-indexed {len(names)} out-of-stock products")
    return len(names)

def reindex_all_products():
    """One-time backfill: re-sync every visible, non-deleted product to Typesense (fixes stale prices).

    Run off-peak:  bench --site <site> execute sindhiapp.custom_api.reindex_all_products
    """
    names = frappe.get_all("Product Master", filters={"is_deleted": 0, "invisible": 0}, pluck="name")
    for name in names:
        _sync_typesense_document(name, is_deleted=False)
    print(f"Re-indexed {len(names)} products")
    return len(names)

@frappe.whitelist(allow_guest=True)
def search_product(**args):
    print("="*80)
    print("SEARCH PRODUCT API CALLED")
    print("="*80)
    print("Incoming Args:", args)

    check_header = validate_request()

    if check_header['status'] == True:
        query = args.get('query', '')
        page_no = args.get('page', 1)

        print(f"Query: {query}")
        print(f"Page No: {page_no}")

        if not query:
            return api_response(False, "Invalid Search Input", [], "", 400)

        print(f"Calling search_document with collection='Product Master', query='{query}', page={page_no}")
        response = search_document('Product Master', query, page_no)
        print("DEBUG RESPONSE:", response)

        # ✅ HANDLE NONE (VERY IMPORTANT)
        if not response:
            return api_response(False, "Search service not responding", data=[])

        # ✅ HANDLE RESPONSE TYPE
        if isinstance(response, dict):
            data = response
        else:
            try:
                data = response.json()
            except Exception:
                return api_response(False, "Invalid response from search service", data=[])

        # ✅ SAFE ACCESS
        if data.get('found'):
            return api_response(True, "Products fetched successfully", data=data)
        else:
            return api_response(True, "Products not found", data=[])

    else:
        return api_response(
            check_header['status'],
            check_header['message'],
            [],
            check_header["error_type"],
            status_code=check_header['status_code']
        )
# def search_product(**args):
#     check_header = validate_request()
#     if check_header['status'] == True:
#         query = args.get('query', '')
#         page_no = args.get('page', '')
#         if not query:
#             return api_response(False, "Invalid Search Input",[],"",400)
#         response = search_document('Product Master',query, page_no)
#         print(response)
#         if response.json()['found'] :
#             return api_response(True, "Products fetched successfully", data=response.json())
#         else:
#             return api_response(True, "Products not found", data=[])
#     else :
#         return api_response(check_header['status'], check_header['message'], [],check_header["error_type"],  status_code=check_header['status_code'])

@frappe.whitelist()
def check_product_master_and_notify():
    # API endpoint
    url = "http://search-sindhi.katsamsoft.com:81/collections"
    
    # API Headers
    headers = {
        "X-TYPESENSE-API-KEY": "4tGvw3TVGT2rKyDpFWamHgoNB88z0a4qaskwFckFt4z9h8dK"
    }
    frappe.logger().info("=== Starting run_cron_to_check_products_in_search ===") 
    # Fetch collections
    response = requests.get(url, headers=headers)
    
    if response.status_code == 200:
        collections = response.json()
        
        # Find Product Master collection
        for collection in collections:
            if collection["name"] == "Product Master":
                num_documents = collection["num_documents"]
            
                send_email_notification_regular(num_documents)
                print("checking products in typesense",num_documents)
                # Check if documents are <= 2000
                if num_documents <= 12000:
                    print("Sending Emails")
                    send_email_notification_alert(num_documents)
    else:
        send_email_search_down()
    return
    
    # Log error if API request fails
    frappe.log_error("Failed to fetch collections", "Typesense API Error")

def send_email_search_down():
    recipients = ["caremaahealth@gmail.com","akhilkhatri1306@gmail.com"]
    subject = f"Alert: Search Cluster Down"
    message = f"Search not working"

    # Send email
    frappe.sendmail(
        recipients=recipients,
        sender="shubham.sindhiapp@gmail.com",
        subject=subject,
        message=message
    )



def send_email_notification_regular(num_documents):
    recipients = ["caremaahealth@gmail.com","akhilkhatri1306@gmail.com"]
    subject = f"Good: Product Master Document Count is {num_documents} in Search Cluster"
    message = f"The 'Product Master' collection has {num_documents} documents."
    
    # Send email
    frappe.sendmail(
        recipients=recipients,
        sender="shubham.sindhiapp@gmail.com",
        subject=subject,
        message=message
    )
   
def send_email_notification_alert(num_documents):
    recipients = ["caremaahealth@gmail.com","akhilkhatri1306@gmail.com"]
    subject = "Alert: Product Master Document Count Low in Search"
    message = f"The 'Product Master' collection has {num_documents} documents, which is below the threshold. Please investigate."
    
    # Send email
    frappe.sendmail(
        recipients=recipients,
        sender="hubham.sindhiapp@gmail.com",
        subject=subject,
        message=message
    )


@frappe.whitelist()
def update_last_order_date_for_customers():
    customers = frappe.get_all('Customer', fields=['name'])
    
    for customer in customers:
        last_order = frappe.db.get_value('Order', {'customer_id': customer.name}, 'order_date', order_by='order_date desc')
        
        if last_order:
            frappe.db.set_value('Customer', customer.name, 'last_order_date', last_order)

    frappe.db.commit()


@frappe.whitelist()
def update_repeat_order_cycle_for_customers():
    customers = frappe.get_all('Customer', fields=['name'])

    for customer in customers:
        orders = frappe.get_all(
            'Order',
            filters={'customer_id': customer.name},
            fields=['order_date'],
            order_by='order_date asc'
        )

        # Remove orders with NULL dates
        orders = [o for o in orders if o['order_date']]

        #consider min last 3 orders
        if len(orders) < 3:
            continue  # Not enough valid orders to calculate cycle

        date_diffs = []
        for i in range(1, len(orders)):
            d1 = orders[i]['order_date']
            d0 = orders[i-1]['order_date']

            if not d0 or not d1:
                continue  # Skip if any date is None

            diff = (d1 - d0).days
            date_diffs.append(diff)

        if not date_diffs:
            continue  # No valid differences to calculate

        avg_cycle = sum(date_diffs) / len(date_diffs)

        frappe.db.set_value('Customer', customer.name, 'repeat_order_cycle', round(avg_cycle, 2))

    frappe.db.commit()


def auto_create_repeat_cart_for_customers():
    try:
        today = datetime.today().date()
        print(f"{datetime.today()} ManishAutoCart: 🔄 Running cart automation for all customers on {today}")

        orders = frappe.db.get_all('Order',
            filters={
                'repeat_after_days': ['not in', ['', 'DontRepeat']],
                'delivery_date': ['>=', today - timedelta(days=90)],
                'workflow_state': 'Delivered'
            },
            fields=[
                'name', 'customer_id', 'customer_name',
                'delivery_date', 'repeat_after_days'
            ],
            order_by='delivery_date desc'
        )

        print(f"ManishAutoCart: 📦 Found {len(orders)} repeatable orders to evaluate {datetime.today()}")

        for order in orders:
            try:
                customer_id = order.customer_id
                repeat_days = int(order.repeat_after_days or 0)

                if repeat_days <= 0:
                    continue

                next_repeat_date = order.delivery_date + timedelta(days=repeat_days)
                cart_creation_date = next_repeat_date - timedelta(days=1)

                if today != cart_creation_date:
                    continue

                existing_cart_name = frappe.db.get_value(
                    "Active Cart",
                    {"customer_id": customer_id},
                    ["name", "modified"],
                    order_by="modified desc"
                )

                reuse_cart = False
                if existing_cart_name:
                    cart_doc = frappe.get_doc("Active Cart", existing_cart_name[0])
                    modified_date = existing_cart_name[1].date()

                    if (today - modified_date).days > 3:
                        print(f"ManishAutoCart: ♻️ Reusing old cart {cart_doc.name} for {customer_id}")
                        frappe.db.delete("Active Cart Item", {"parent": cart_doc.name})
                        frappe.db.set_value("Active Cart", cart_doc.name, {
                            "expected_delivery_date": next_repeat_date,
                            "modified": datetime.now()
                        })
                        reuse_cart = True
                    else:
                        print(f"{datetime.today()} ManishAutoCart: ⏩ Skipping — cart {cart_doc.name} for {customer_id} modified recently ({modified_date})")
                        continue
                else:
                    cart_doc = frappe.get_doc({
                        "doctype": "Active Cart",
                        "customer_id": customer_id,
                        "customer_name": order.customer_name or "",
                        "expected_delivery_date": next_repeat_date,
                        "delivery_mode": "Delivery",
                        "call_done": 0,
                        "urgent_delivery": 0,
                        "repeat_source_order": order.name
                    })
                    cart_doc.insert(ignore_permissions=True)
                    print(f"ManishAutoCart: ✅ New cart created: {cart_doc.name} for {customer_id}")

                order_items = frappe.get_all("Order Item",
                    filters={"parent": order.name},
                    fields=[
                        "product_id", "product_name", "product_image", "product_quantity",
                        "product_mrp", "product_sale_price", "loose_medicine",
                        "unit_master", "packing_unit_master"
                    ]
                )

                cart_total = 0.0
                total_mrp = 0.0
                for item in order_items:
                    qty = int(item.product_quantity or 1)
                    mrp = float(item.product_mrp or 0)
                    sale_price = float(item.product_sale_price or 0)
                    total_mrp += qty * mrp
                    cart_total += qty * sale_price

                frappe.db.set_value("Active Cart", cart_doc.name, {
                    "total_amount_payable": round(cart_total, 2),
                    "created_by": "System",
                    "call_done": 0,
                    "total_mrp": round(total_mrp, 2),
                    "discounted__amount": round(total_mrp - cart_total, 2)
                })
                print(f"ManishAutoCart: 💰 Cart total updated to ₹{round(cart_total, 2)}")

                for idx, item in enumerate(order_items, 1):
                    mrp = float(item.product_mrp or 0)
                    sale_price = float(item.product_sale_price or 0)
                    saving = round(mrp - sale_price, 2) if mrp and sale_price else 0.0

                    frappe.get_doc({
                        "doctype": "Active Cart Item",
                        "parent": cart_doc.name,
                        "parenttype": "Active Cart",
                        "parentfield": "item",
                        "idx": idx,
                        "product_id": item.product_id or "",
                        "product_name": item.product_name or "",
                        "product_image": item.product_image or "",
                        "product_quantity": item.product_quantity or "1",
                        "product_mrp": mrp,
                        "product_sale_price": sale_price,
                        "saving_amount": saving,
                        "product_p_c": "Medicine",
                        "loose_medicine": item.loose_medicine or 0,
                        "unit_master": item.unit_master or "",
                        "packing_unit_master": item.packing_unit_master or ""
                    }).insert(ignore_permissions=True)

                frappe.db.commit()
                action = "updated" if reuse_cart else "created"
                cart_items_count = frappe.db.count("Active Cart Item", {"parent": cart_doc.name})
                print(f"Cart '{cart_doc.name}' has {cart_items_count} item(s).")
                print(f"ManishAutoCart: ✅ Cart {action} and committed for order {order.name}")

            except Exception as e:
                print(f"ManishAutoCart: ❌ Error for {order.customer_id} from order {order.name}: {frappe.get_traceback()}")
    except Exception as outer_e:
        print(f"ManishAutoCart: ❌ Fatal error in job: {frappe.get_traceback()}")



def check_otp_last_30_min():
    """Return number of OTPs created in the last 30 minutes."""
    since_time = add_to_date(now_datetime(), minutes=-30)

    count = frappe.db.count(
        "OTP Logs",
        filters={"creation": (">", since_time)}
    )
    recipients = ["caremaahealth@gmail.com","akhilkhatri1306@gmail.com"]
    subject = f"OTP Send in last 30 Mins - {count}"
    message = f"OTP Send in last 30 Mins - {count}"

    # Send email
    frappe.sendmail(
        recipients=recipients,
        sender="shubham.sindhiapp@gmail.com",
        subject=subject,
        message=message
    )

    # Log the count so you can see it in the scheduler logs
    frappe.logger().info(f"OTPs triggered in last 30 min: {count}")
    return count   

@frappe.whitelist()
def get_wallet_balance(customer_id=None):
    #coins = frappe.get_value("MaaCoins Wallet", {"customer": customer_id}, "coins")
    #balance = coins if coins is not None else 0
    if customer_id:
        balance = {"summary": {"walletBalance": 1030, "totalRedeemed": 950},"status":200,"msg":""}
    else:
        balance = {"status":400,"msg":"Bad Request"}
    return balance

@frappe.whitelist()
def get_wallet_txns(customer_id=None):
    #coins = frappe.get_value("MaaCoins Wallet", {"customer": customer_id}, "coins")
    #balance = coins if coins is not None else 0
    if customer_id:
        txns = {"transactions":[{"transaction_type":"Debit","transaction_coins":385,"transaction_date":"31-08-2025","expiry_date":"30-09-2025","title":"Health Coins Redeemed!"},{"transaction_type":"Credit","transaction_coins":50,"transaction_date":"30-08-2025","expiry_date":"30-09-2025","title":"Health Coins Credited"},{"transaction_type":"Credit","transaction_coins":75,"transaction_date":"28-08-2025","expiry_date":"07-09-2025","title":"Health Coins Bonus! in case of Refer&earn"}],
                "status":200,"msg":""
                }
 
        return txns
    else:
        msg= {"status":400,"msg":""}
        return msg


# ==========================================
# PRESCRIPTION UPLOAD APIs (New UI)
# ==========================================


def get_uploaded_by(owner):
    """
    Determine who uploaded the prescription based on owner field
    Returns: "Uploaded by You" or "Uploaded by Pharmacy"
    
    Pharmacy users: Administrator, admin@*, pharmacy@*, or any user without @ (system users)
    Customer uploads: apiconnector@*, customer emails like user@gmail.com
    """
    if not owner:
        return "Uploaded by You"
    
    owner_lower = owner.lower().strip()
    
    # Explicit check for Administrator (backend admin)
    if owner_lower == "administrator":
        return "Uploaded by Pharmacy"
    
    # Check for admin/pharmacy keywords in email
    if "admin" in owner_lower and "@" in owner_lower:
        # admin@domain.com type emails are pharmacy
        return "Uploaded by Pharmacy"
    
    if "pharmacy" in owner_lower:
        return "Uploaded by Pharmacy"
    
    # System users without @ are considered pharmacy (except apiconnector which uses @)
    if "@" not in owner_lower:
        return "Uploaded by Pharmacy"
    
    # Everything else (apiconnector@*, customer emails) = Customer upload
    return "Uploaded by You"


@frappe.whitelist()
def get_all_saved_prescriptions(customer_id):
    """
    Get ALL saved prescriptions for "My Prescriptions" screen (Image: Your Prescriptions list)
    Shows ALL prescriptions with their status (Pending, Approved, Rejected)
    
    API: POST /api/method/sindhiapp.custom_api.get_all_saved_prescriptions
    Body: {"customer_id": "9876543210"} or {"customer_id": "CUST-00001"}
    """
    try:
        # Handle both mobile number and customer ID
        original_id = customer_id
        if customer_id and "CUST" not in str(customer_id).upper():
            customer_id = frappe.db.get_value("Customer", {"mobile_number": customer_id}, ['name'])
        
        if not customer_id:
            return {"status": 400, "message": f"Customer not found for: {original_id}", "data": []}
        
        # Get ALL prescriptions for this customer (all statuses)
        prescriptions = frappe.get_list(
            "Upload Prescription",
            filters={"customer_id": customer_id},
            fields=[
                "name", "prescription_details", "days", "workflow_state", 
                "creation", "modified", "owner", "modified_by", "rejected_reason"
            ],
            order_by='creation desc'
        )
        
        result = []
        for pres in prescriptions:
            uploaded_by = get_uploaded_by(pres.get("owner", ""))
            
            # Get prescription images
            images = frappe.get_list(
                "Refill Order Child Table",
                filters={"parent": pres.name},
                fields=["image", "idx"],
                order_by="idx asc"
            )
            
            # Format days display
            days_text = f"{pres.get('days', '1')} Days" if pres.get('days') else "1 Days"
            
            result.append({
                "prescription_id": pres.name,
                "prescription_name": pres.name,
                "days": days_text,
                "days_value": pres.get('days', '1'),
                "uploaded_by": uploaded_by,
                "workflow_state": pres.get("workflow_state", "Pending"),
                "rejected_reason": pres.get("rejected_reason", "") if pres.get("workflow_state") == "Rejected" else "",
                "prescription_details": pres.get("prescription_details", ""),
                "images": [img.get("image") for img in images if img.get("image")],
                "image_count": len(images),
                "creation": str(pres.get("creation", ""))[:10],
                "can_view": True
            })
        
        return {
            "status": 200,
            "message": "All prescriptions fetched successfully",
            "data": result,
            "count": len(result)
        }
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "Get All Saved Prescriptions Error")
        return {"status": 500, "message": str(e), "data": []}


@frappe.whitelist()
def get_approved_prescriptions_for_cart(customer_id):
    """
    Get ONLY APPROVED prescriptions for Cart "My Saved Prescriptions" selection
    Used when customer clicks "My Saved Prescriptions" in cart prescription modal (Image 3)
    
    API: POST /api/method/sindhiapp.custom_api.get_approved_prescriptions_for_cart
    Body: {"customer_id": "9876543210"} or {"customer_id": "CUST-00001"}
    """
    try:
        # Handle both mobile number and customer ID
        original_id = customer_id
        if customer_id and "CUST" not in str(customer_id).upper():
            customer_id = frappe.db.get_value("Customer", {"mobile_number": customer_id}, ['name'])
        
        if not customer_id:
            return {"status": 400, "message": f"Customer not found for: {original_id}", "data": []}
        
        # Get ONLY APPROVED prescriptions (for cart selection)
        prescriptions = frappe.get_list(
            "Upload Prescription",
            filters={
                "customer_id": customer_id,
                "workflow_state": "Approved"  # Only approved prescriptions
            },
            fields=[
                "name", "prescription_details", "days", "workflow_state", 
                "creation", "modified", "owner", "modified_by"
            ],
            order_by='creation desc'
        )
        
        result = []
        for pres in prescriptions:
            uploaded_by = get_uploaded_by(pres.get("owner", ""))
            
            # Get prescription images
            images = frappe.get_list(
                "Refill Order Child Table",
                filters={"parent": pres.name},
                fields=["image", "idx"],
                order_by="idx asc"
            )
            
            # Format days display
            days_text = f"{pres.get('days', '1')} Days" if pres.get('days') else "1 Days"
            
            result.append({
                "prescription_id": pres.name,
                "prescription_name": pres.name,
                "days": days_text,
                "days_value": pres.get('days', '1'),
                "uploaded_by": uploaded_by,
                "workflow_state": "Approved",
                "prescription_details": pres.get("prescription_details", ""),
                "images": [img.get("image") for img in images if img.get("image")],
                "image_count": len(images),
                "creation": str(pres.get("creation", ""))[:10],
                "can_select": True  # Can be selected for cart
            })
        
        return {
            "status": 200,
            "message": "Approved prescriptions fetched for cart selection",
            "data": result,
            "count": len(result)
        }
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "Get Approved Prescriptions For Cart Error")
        return {"status": 500, "message": str(e), "data": []}


@frappe.whitelist()
def view_prescription_details(prescription_id, customer_id=None):
    """
    Get detailed view of a single prescription (for "View Prescription" link)
    
    API: POST /api/method/sindhiapp.custom_api.view_prescription_details
    Body: {"prescription_id": "UP-00001", "customer_id": "9876543210"}
    """
    try:
        # Handle both mobile number and customer ID for verification
        if customer_id and "CUST" not in str(customer_id):
            customer_id = frappe.db.get_value("Customer", {"mobile_number": customer_id}, ['name'])
        
        # Get prescription
        pres = frappe.get_doc("Upload Prescription", prescription_id)
        
        # Verify ownership if customer_id provided
        if customer_id and pres.customer_id != customer_id:
            return {"status": 403, "message": "Prescription does not belong to this customer"}
        
        # Get all images
        images = frappe.get_list(
            "Refill Order Child Table",
            filters={"parent": prescription_id},
            fields=["image", "idx"],
            order_by="idx asc"
        )
        
        # Determine uploaded_by
        uploaded_by = "You"
        if pres.owner and ("admin" in pres.owner.lower() or "pharmacy" in pres.owner.lower()):
            uploaded_by = "Pharmacy"
        
        return {
            "status": 200,
            "message": "Prescription details fetched",
            "data": {
                "prescription_id": pres.name,
                "customer_id": pres.customer_id,
                "days": pres.days,
                "prescription_details": pres.prescription_details,
                "workflow_state": pres.workflow_state,
                "uploaded_by": uploaded_by,
                "creation_date": str(pres.creation)[:10],
                "images": [{"url": img.get("image"), "index": img.get("idx")} for img in images],
                "image_count": len(images)
            }
        }
    except frappe.DoesNotExistError:
        return {"status": 404, "message": "Prescription not found"}
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "View Prescription Details Error")
        return {"status": 500, "message": str(e)}


@frappe.whitelist()
def select_prescription_for_cart(customer_id, prescription_id):
    """
    Select a saved prescription for the current cart (from "My Saved Prescriptions")
    Called when user taps on a prescription and clicks "Continue & Pay"
    
    API: POST /api/method/sindhiapp.custom_api.select_prescription_for_cart
    Body: {"customer_id": "9876543210", "prescription_id": "UP-00001"}
    """
    try:
        # Handle both mobile number and customer ID
        original_id = customer_id
        if customer_id and "CUST" not in str(customer_id):
            customer_id = frappe.db.get_value("Customer", {"mobile_number": customer_id}, ['name'])
        
        if not customer_id:
            return {"status": 400, "message": f"Customer not found for: {original_id}"}
        
        # Verify prescription exists and belongs to customer
        pres = frappe.db.get_value(
            "Upload Prescription",
            {"name": prescription_id, "customer_id": customer_id},
            ["name", "workflow_state"],
            as_dict=True
        )
        
        if not pres:
            return {"status": 404, "message": "Prescription not found or doesn't belong to this customer"}
        
        # Find active cart
        cart_id = frappe.db.get_value("Active Cart", {"customer_id": customer_id}, "name")
        if not cart_id:
            return {"status": 404, "message": "No active cart found. Please add items to cart first."}
        
        # Attach prescription to cart
        frappe.db.set_value("Active Cart", cart_id, "upload_prescription_id", prescription_id)
        frappe.db.commit()
        
        return {
            "status": 200,
            "message": "Prescription selected for cart",
            "prescription_id": prescription_id,
            "cart_id": cart_id,
            "can_proceed_to_pay": True
        }
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "Select Prescription Error")
        return {"status": 500, "message": str(e)}


@frappe.whitelist()
def upload_new_prescription(customer_id, prescription=[], prescription_details="", days="1"):
    """
    Upload a new prescription (Take Photo / Gallery)
    
    API: POST /api/method/sindhiapp.custom_api.upload_new_prescription
    Body: {
        "customer_id": "9876543210",
        "prescription": [{"filedata": "base64_encoded_image"}],
        "prescription_details": "Notes",
        "days": "30"
    }
    """
    try:
        # Handle both mobile number and customer ID
        original_id = customer_id
        if customer_id and "CUST" not in str(customer_id):
            customer_id = frappe.db.get_value("Customer", {"mobile_number": customer_id}, ['name'])
        
        if not customer_id:
            return {"status": 400, "message": f"Customer not found for: {original_id}"}
        
        # Parse prescription images
        if isinstance(prescription, str):
            prescri = json.loads(prescription)
        else:
            prescri = prescription
        
        if not prescri or len(prescri) == 0:
            return {"status": 400, "message": "No prescription images provided"}
        
        # First create and insert prescription document to get its name
        new_doc = frappe.new_doc("Upload Prescription")
        new_doc.customer_id = customer_id
        new_doc.days = days or "1"
        new_doc.prescription_details = prescription_details
        new_doc.insert(ignore_permissions=True)
        frappe.db.commit()
        
        prescription_name = new_doc.name
        frappe.logger().info(f"Created prescription: {prescription_name}")
        
        # Upload each image
        characters = string.ascii_letters
        uploaded_images = []
        
        for idx, img in enumerate(prescri):
            # Handle case where img might be a string instead of dict
            if isinstance(img, str):
                try:
                    img = json.loads(img)
                except:
                    pass
            
            # Extract filedata - handle both dict and direct string
            if isinstance(img, dict):
                filedata = img.get('filedata', '')
            else:
                filedata = str(img)
            
            if not filedata:
                continue
            
            random_name = ''.join(random.choice(characters) for _ in range(8))
            name_png = random_name + ".png"
            
            try:
                # Use Frappe's native file handling instead of HTTP request
                import base64
                
                # Remove data URL prefix if present
                if ',' in filedata:
                    filedata = filedata.split(',')[1]
                
                # Decode base64 to bytes
                file_content = base64.b64decode(filedata)
                
                # Save file using Frappe's file manager - linked to the prescription doc
                from frappe.utils.file_manager import save_file
                
                file_doc = save_file(
                    fname=name_png,
                    content=file_content,
                    dt="Upload Prescription",
                    dn=prescription_name,
                    is_private=0
                )
                
                file_url = file_doc.file_url
                frappe.logger().info(f"File saved: {file_url}")
                
                if file_url:
                    uploaded_images.append(file_url)
                    
            except Exception as upload_err:
                frappe.log_error(f"Image upload failed: {str(upload_err)}\n{frappe.get_traceback()}", "Prescription Upload Error")
                continue
        
        if not uploaded_images:
            # Delete the prescription doc we created since no images uploaded
            frappe.delete_doc("Upload Prescription", prescription_name, force=True)
            frappe.db.commit()
            return {"status": 400, "message": "Failed to upload images. Check server logs for details."}
        
        # Re-fetch the prescription document and add image child records
        new_doc = frappe.get_doc("Upload Prescription", prescription_name)
        for file_url in uploaded_images:
            new_child = frappe.new_doc("Refill Order Child Table")
            new_child.update({"image": file_url})
            new_doc.append("prescription", new_child)
        
        new_doc.save(ignore_permissions=True)
        frappe.db.commit()
        
        # Attach to cart if exists
        cart_id = frappe.db.get_value("Active Cart", {"customer_id": customer_id}, "name")
        if cart_id:
            frappe.db.set_value("Active Cart", cart_id, "upload_prescription_id", new_doc.name)
            frappe.db.commit()
        
        # Get customer details for notification
        try:
            customer = frappe.get_doc("Customer", customer_id)
            notify_admin_prescription_upload(
                prescription_id=new_doc.name,
                customer_id=customer_id,
                customer_name=customer.full_name or customer.name,
                customer_mobile=customer.mobile_number or "",
                source="Cart Upload"
            )
        except Exception as notify_err:
            frappe.log_error(f"Admin notification failed: {str(notify_err)}", "Cart Prescription Notify")
        
        return {
            "status": 200,
            "message": "Prescription uploaded successfully",
            "prescription_id": new_doc.name,
            "images": uploaded_images,
            "cart_attached": cart_id is not None
        }
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "Upload New Prescription Error")
        return {"status": 500, "message": str(e)}


@frappe.whitelist()
def mark_no_prescription_needed(customer_id):
    """
    Mark that customer doesn't have a prescription ("I Don't have a prescription")
    
    API: POST /api/method/sindhiapp.custom_api.mark_no_prescription_needed
    Body: {"customer_id": "9876543210"}
    """
    try:
        # Handle both mobile number and customer ID
        original_id = customer_id
        if customer_id and "CUST" not in str(customer_id):
            customer_id = frappe.db.get_value("Customer", {"mobile_number": customer_id}, ['name'])
        
        if not customer_id:
            return {"status": 400, "message": f"Customer not found for: {original_id}"}
        
        # Find active cart
        cart_id = frappe.db.get_value("Active Cart", {"customer_id": customer_id}, "name")
        if not cart_id:
            return {"status": 404, "message": "No active cart found"}
        
        # Mark as no prescription
        frappe.db.set_value("Active Cart", cart_id, "upload_prescription_id", "NO_PRESCRIPTION")
        frappe.db.commit()
        
        return {
            "status": 200,
            "message": "Marked as no prescription needed",
            "cart_id": cart_id,
            "can_proceed_to_pay": True
        }
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "Mark No Prescription Error")
        return {"status": 500, "message": str(e)}


@frappe.whitelist()
def debug_update_prescription_required(product_name, value):
    """
    Debug API to test updating invisible field
    
    API: POST /api/method/sindhiapp.custom_api.debug_update_prescription_required
    Body: {"product_name": "PRO00162", "value": 0}
    """
    try:
        value = int(value)
        
        # Step 1: Check current value in DB
        before_value = frappe.db.get_value("Product Master", product_name, "invisible")
        print(f"[DEBUG] Before update - invisible: {before_value}")
        
        # Step 2: Get the document
        doc = frappe.get_doc("Product Master", product_name)
        print(f"[DEBUG] Doc loaded - invisible: {doc.invisible}")
        
        # Step 3: Update the field
        doc.invisible = value
        print(f"[DEBUG] After assignment - invisible: {doc.invisible}")
        
        # Step 4: Save (this will trigger on_update hooks)
        doc.save(ignore_permissions=True)
        frappe.db.commit()
        print(f"[DEBUG] After save and commit")
        
        # Step 5: Check value in DB again
        after_value = frappe.db.get_value("Product Master", product_name, "invisible")
        print(f"[DEBUG] After update - invisible in DB: {after_value}")
        
        # Step 6: Direct SQL check
        sql_value = frappe.db.sql(
            "SELECT invisible FROM `tabProduct Master` WHERE name = %s",
            (product_name,),
            as_dict=True
        )
        print(f"[DEBUG] Direct SQL result: {sql_value}")
        
        return {
            "status": "success",
            "product_name": product_name,
            "requested_value": value,
            "before_value": before_value,
            "after_value": after_value,
            "sql_value": sql_value[0]["invisible"] if sql_value else None,
            "match": after_value == value
        }
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "Debug Update Error")
        return {
            "status": "error",
            "message": str(e)
        }


@frappe.whitelist()
def debug_direct_sql_update(product_name, value):
    """
    Debug API to test direct SQL update (bypasses all hooks)
    
    API: POST /api/method/sindhiapp.custom_api.debug_direct_sql_update
    Body: {"product_name": "PRO00162", "value": 0}
    """
    try:
        value = int(value)
        
        # Direct SQL update
        frappe.db.sql(
            "UPDATE `tabProduct Master` SET invisible = %s WHERE name = %s",
            (value, product_name)
        )
        frappe.db.commit()
        
        # Verify
        result = frappe.db.sql(
            "SELECT invisible FROM `tabProduct Master` WHERE name = %s",
            (product_name,),
            as_dict=True
        )
        
        return {
            "status": "success",
            "product_name": product_name,
            "requested_value": value,
            "db_value": result[0]["invisible"] if result else None
        }
    except Exception as e:
        return {
            "status": "error",
            "message": str(e)
        }

