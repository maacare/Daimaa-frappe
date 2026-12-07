import frappe
import pytz
from datetime import datetime
from sindhiapp.utils.validate_request import validate_request
from sindhiapp.utils.api_response import api_response
from sindhiapp.utils.common_util import validate_mobile_no
import traceback
import json

@frappe.whitelist()
def delivery_slot_api(cart_id=None, pincode=None, customer_id=None, address_id=None):
    try:
        tz_kolkata = pytz.timezone("Asia/Kolkata")
        now = datetime.now(tz_kolkata)
        current_time_str = now.strftime("%H:%M:%S")
        day_name = now.strftime("%A")
        #Test
        urgent_delivery_slot = []
        today_delivery_slot = []
        tomorrow_delivery_slot = []
        standard_delivery_slot = False

        # ✅ Check Pincode Master
        pincode_doc = frappe.db.get_value(
            "Pincode Master",
            {"pincode": str(pincode), "enable": 1},
            ["name", "urgent_delivery_available", "delivery_charge"],
            as_dict=True
        )

        if pincode_doc:
            # ✅ Urgent delivery available
            if pincode_doc.get("urgent_delivery_available"):
                # Urgent Delivery Slot
                urgent_slots = urgent_delivery_slot_api()
                if urgent_slots:
                    urgent_slot = urgent_slots[0]
                    urgent_delivery_slot = [{
                        "title": urgent_slot.get("name1"),
                        "delivery_charge": urgent_slot.get("delivery_charge", 0)
                    }]

                # ✅ Today slots
                if day_name != "Sunday":
                    today_delivery_slot = frappe.get_list(
                        "Delivery Slots",
                        filters={
                            "enable": 1,
                            "start_time": [">=", current_time_str]
                        },
                        fields=["tittle as title", "delivery_charge"],
                        order_by="end_time"
                    )
                else:
                    today_delivery_slot = frappe.get_list(
                        "Delivery Slots",
                        filters={
                            "enable": 1,
                            "start_time": [">=", current_time_str],
                            "end_time": ["<=", "17:00:00"]
                        },
                        fields=["tittle as title", "delivery_charge"],
                        order_by="end_time"
                    )

                # ✅ Tomorrow slots (all available slots for next day)
                tomorrow_delivery_slot = frappe.get_list(
                    "Delivery Slots",
                    filters={"enable": 1},
                    fields=["tittle as title", "delivery_charge"],
                    order_by="end_time"
                )
            else:
                # ✅ Only standard delivery
                standard_delivery_slot = True
        else:
            # ✅ If pincode not found, fallback to standard
            standard_delivery_slot = True

        # Self pickup from Store Settings (admin-configurable)
        self_pickup_slot = []
        try:
            store_settings = frappe.get_single("Store Settings")
            if store_settings.self_pickup_enabled:
                self_pickup_slot = [{
                    "title": store_settings.self_pickup_title or "10AM - 07PM",
                    "delivery_charge": store_settings.self_pickup_delivery_charge or 0
                }]
        except Exception:
            pass

        return {
            "self_pickup": self_pickup_slot,
            "standard": standard_delivery_slot,
            "urgent": urgent_delivery_slot,
            "today": today_delivery_slot,
            "tomorrow": tomorrow_delivery_slot
            
        }

    except Exception as e:
        #test 6
        frappe.log_error(message=str(e), title="Delivery Slot API Error")
        return {"error": str(e)}

@frappe.whitelist()
def urgent_delivery_slot_api(day_name=None, current_time_str=None):
    try:
        # if called directly without args → compute again
        if not day_name or not current_time_str:
            tz_kolkata = pytz.timezone('Asia/Kolkata')
            now = datetime.now(tz_kolkata)
            current_time_str = now.strftime("%H:%M:%S")
            day_name = now.strftime("%A")

        available_day = "Mon-Sat" if day_name != "Sunday" else "Sunday"
        slots = frappe.get_list(
            'Urgent Delivery Slot',
            filters={
                'enable': 1,
                'available_days': available_day,
                'start_time': ["<=", current_time_str],
                'end_time': [">=", current_time_str]
            },
            fields=["name1", "available_days", "delivery_charge"]
        )

        return slots

    except Exception as e:
        frappe.log_error(message=str(e), title="Urgent Delivery Slot API Error")
        return {"error": str(e)}

@frappe.whitelist()
def get_order_slot_options(pincode=None, delivery_date=None):
    """Delivery slot options for the Order form (Frappe desk only).

    Mirrors delivery_slot_api: urgent only while its live window is open and
    only for today, today's slots only from the current time, all slots for a
    later date, plus self pickup and standard delivery.
    """
    try:
        now = datetime.now(pytz.timezone("Asia/Kolkata"))
        current_time_str = now.strftime("%H:%M:%S")
        day_name = now.strftime("%A")
        is_today = not delivery_date or str(delivery_date)[:10] == now.strftime("%Y-%m-%d")

        options = []

        def add(title, charge, kind):
            if title and not any(o["title"] == title for o in options):
                options.append({"title": title, "delivery_charge": charge or 0, "type": kind})

        pincode_doc = None
        if pincode:
            pincode_doc = frappe.db.get_value(
                "Pincode Master",
                {"pincode": str(pincode), "enable": 1},
                ["name", "urgent_delivery_available", "delivery_charge"],
                as_dict=True
            )

        if pincode_doc and pincode_doc.get("urgent_delivery_available"):
            if is_today:
                urgent_slots = urgent_delivery_slot_api(day_name, current_time_str)
                if urgent_slots and isinstance(urgent_slots, list):
                    add(urgent_slots[0].get("name1"), urgent_slots[0].get("delivery_charge"), "urgent")

            filters = {"enable": 1}
            if is_today:
                filters["start_time"] = [">=", current_time_str]
                if day_name == "Sunday":
                    filters["end_time"] = ["<=", "17:00:00"]
            for s in frappe.get_list(
                "Delivery Slots",
                filters=filters,
                fields=["tittle as title", "delivery_charge"],
                order_by="end_time"
            ):
                add(s.get("title"), s.get("delivery_charge"), "today" if is_today else "tomorrow")
        else:
            standard_charge = pincode_doc.get("delivery_charge") if pincode_doc else None
            if standard_charge is None:
                fallback = frappe.db.get_value(
                    "Pincode Master", {"pincode": "000000", "enable": 1}, "delivery_charge"
                )
                standard_charge = fallback or 0
            add("Standard Delivery", standard_charge, "standard")

        try:
            store_settings = frappe.get_single("Store Settings")
            if store_settings.self_pickup_enabled:
                add(
                    store_settings.self_pickup_title or "10AM - 07PM",
                    store_settings.self_pickup_delivery_charge or 0,
                    "self_pickup"
                )
        except Exception:
            pass

        return options

    except Exception as e:
        frappe.log_error(message=str(e), title="Order Slot Options Error")
        return []

@frappe.whitelist()
def update_cart_data(cart_id=None, pincode=None, customer_id=None, address_id=None, selected_slot=None, standard=False, body=None):
    try:
        # 🔍 DEBUG: Log raw input
        frappe.logger().info(f"update_cart_data - RAW INPUT: cart_id={cart_id}, customer_id={customer_id}, body={body}")

        # ✅ Handle "body" wrapper format from mobile app
        if body and isinstance(body, dict):
            cart_id = body.get('cart_id', cart_id)
            pincode = body.get('pincode', pincode)
            customer_id = body.get('customer_id', customer_id)
            address_id = body.get('address_id', address_id)
            selected_slot = body.get('selected_slot', selected_slot)
            standard = body.get('standard', standard)
        elif body and isinstance(body, str):
            try:
                body_dict = json.loads(body)
                cart_id = body_dict.get('cart_id', cart_id)
                pincode = body_dict.get('pincode', pincode)
                customer_id = body_dict.get('customer_id', customer_id)
                address_id = body_dict.get('address_id', address_id)
                selected_slot = body_dict.get('selected_slot', selected_slot)
                standard = body_dict.get('standard', standard)
            except json.JSONDecodeError:
                pass

        # 🔍 DEBUG: Log after body parsing
        frappe.logger().info(f"update_cart_data - AFTER PARSE: cart_id={cart_id}, customer_id={customer_id}")

        check_header = validate_request()
        delivery_charge = 0
        slot_data = {}

        # ✅ Validate request header
        if check_header['status'] != True:
            return api_response(
                check_header['status'],
                check_header['message'],
                [],
                check_header["error_type"],
                status_code=check_header['status_code']
            )

        # ✅ Validate and fetch customer (supports mobile number, email, or customer ID)
        try:
            # Early validation - customer_id is required
            if not customer_id:
                return api_response(False, "Customer ID is required", [], "VALIDATION_ERROR", 400)

            customer = None
            frappe.logger().info(f"update_cart_data - Received customer_id: {customer_id}")

            # Case 1: Check if customer_id is a valid mobile number
            if validate_mobile_no(customer_id):
                frappe.logger().info(f"update_cart_data - Case 1: Mobile number lookup")
                customer = frappe.get_list('Customer', filters={'mobile_number': customer_id}, fields=['name'])

            # Case 2: Check if customer_id is an email (for Gmail/social login users)
            elif customer_id and '@' in customer_id:
                frappe.logger().info(f"update_cart_data - Case 2: Email lookup for {customer_id}")
                customer = frappe.get_list('Customer', filters={'email': customer_id}, fields=['name'])
                frappe.logger().info(f"update_cart_data - Email lookup result: {customer}")

            # Case 3: Check if customer_id is a direct Customer ID (for social login users)
            elif customer_id and frappe.db.exists('Customer', customer_id):
                frappe.logger().info(f"update_cart_data - Case 3: Direct Customer ID lookup")
                customer = [{'name': customer_id}]

            # Case 4: Check if customer_id is a Child Customer ID (CHILD-xxx)
            # Resolve to parent_customer_id so all cart/order logic works unchanged
            elif customer_id and str(customer_id).upper().startswith('CHILD-'):
                frappe.logger().info(f"update_cart_data - Case 4: Child Customer ID lookup for {customer_id}")
                parent_id = frappe.db.get_value('Child Customer', customer_id, 'parent_customer_id')
                if parent_id:
                    frappe.logger().info(f"update_cart_data - Case 4: Resolved {customer_id} -> {parent_id}")
                    customer = [{'name': parent_id}]
                else:
                    frappe.logger().warning(f"update_cart_data - Case 4: Child Customer {customer_id} not found or has no parent")

            frappe.logger().info(f"update_cart_data - Final customer result: {customer}")

            if not customer:
                frappe.logger().warning(f"update_cart_data - No customer found for: {customer_id}")
                return api_response(False, "Invalid User", [], "", 400)
            customer_id = customer[0]['name']  # Fixed: dict access instead of .name
        except Exception as e:
            frappe.logger().error(f"update_cart_data - Error fetching customer: {str(e)}")
            frappe.logger().error(f"update_cart_data - Traceback: {traceback.format_exc()}")
            return api_response(False, "Error fetching customer", [], "DB_ERROR", 500)

        # ✅ Fetch cart
        try:
            cart = frappe.get_list('Active Cart', filters={'customer_id': customer_id}, fields=["*"])
            if not cart:
                return api_response(False, "No active cart found", [], "", 404)
            active_cart = frappe.get_doc('Active Cart', cart[0]['name'])
        except Exception as e:
            frappe.logger().error(f"update_cart_data - Error fetching cart: {str(e)}")
            return api_response(False, "Error fetching cart", [], "DB_ERROR", 500)

        # ✅ Case 1: Standard slot
        if standard:
            try:
                pincode_doc = frappe.db.get_value(
                    "Pincode Master",
                    {"pincode": str(pincode), "enable": 1},
                    ["name", "urgent_delivery_available", "delivery_charge"],
                    as_dict=True
                )
                if not pincode_doc:
                    # fallback pincode (000000)
                    pincode_doc = frappe.db.get_value(
                        "Pincode Master",
                        {"pincode": "000000", "enable": 1},
                        ["name", "urgent_delivery_available", "delivery_charge"],
                        as_dict=True
                    )
                if pincode_doc:
                    delivery_charge = pincode_doc.get("delivery_charge", 0)

                slot_data["standard"] = {
                    "title": "Standard Delivery",
                    "delivery_charge": delivery_charge,
                    "pincode": pincode,
                    "standard": True
                }
            except Exception as e:
                frappe.logger().error(f"update_cart_data - Error fetching standard slot: {str(e)}")

        # ✅ Case 2: Custom slots
        elif selected_slot:
            try:
                # Parse JSON string if passed as string
                if isinstance(selected_slot, str):
                    selected_slot = json.loads(selected_slot)

                # List of dicts like [{"tomorrow": {...}}, {"urgent": {...}}]
                if isinstance(selected_slot, list):
                    for slot_dict in selected_slot:
                        if isinstance(slot_dict, dict):
                            key = list(slot_dict.keys())[0]  # today/tomorrow/urgent
                            slot_info = slot_dict[key]
                            delivery_charge = slot_info.get("delivery_charge", 0)
                            slot_title = slot_info.get("title", "")

                            slot_data[key] = {
                                "title": slot_title,
                                "delivery_charge": delivery_charge,
                                "pincode": pincode,
                                "standard": False
                            }

                # Single dict {"tomorrow": {...}}
                elif isinstance(selected_slot, dict):
                    key = list(selected_slot.keys())[0]
                    slot_info = selected_slot[key]
                    delivery_charge = slot_info.get("delivery_charge", 0)
                    slot_title = slot_info.get("title", "")

                    slot_data[key] = {
                        "title": slot_title,
                        "delivery_charge": delivery_charge,
                        "pincode": pincode,
                        "standard": False
                    }

            except Exception as e:
                frappe.logger().error(f"update_cart_data - Error parsing selected_slot: {str(e)}")

        # ✅ Update cart
        try:
            active_cart.reload()
            active_cart.slot_data = json.dumps(slot_data)
            active_cart.save()
        except Exception as e:
            frappe.logger().error(f"update_cart_data - Error updating cart: {str(e)}")
            return api_response(False, "Error updating cart", [], "SAVE_ERROR", 500)

        return api_response(True, "Delivery Charge has been Updated", data=[])

    except Exception as e:
        frappe.logger().critical(f"update_cart_data - Unexpected error: {str(e)}")
        frappe.logger().error(traceback.format_exc())
        return api_response(False, "Unexpected error occurred", [], "UNKNOWN_ERROR", 500)


@frappe.whitelist(allow_guest=True)
def get_urgent_delivery_info(pincode=None):
    """
    Get urgent delivery availability and charge for a pincode.
    Returns:
        - is_available: Whether urgent delivery is available
        - charge: The urgent delivery charge amount from DB
        - message: Display message for the checkbox
    """
    try:
        tz_kolkata = pytz.timezone("Asia/Kolkata")
        now = datetime.now(tz_kolkata)
        current_time_str = now.strftime("%H:%M:%S")
        day_name = now.strftime("%A")

        # Get urgent delivery slot based on current time and day
        available_day = "Mon-Sat" if day_name != "Sunday" else "Sunday"
        urgent_slot = frappe.get_list(
            'Urgent Delivery Slot',
            filters={
                'enable': 1,
                'available_days': available_day,
                'start_time': ["<=", current_time_str],
                'end_time': [">=", current_time_str]
            },
            fields=["name", "name1", "delivery_charge"],
            ignore_permissions=True
        )

        if not urgent_slot:
            return {
                "status": True,
                "message": "Urgent delivery not available at this time",
                "data": {
                    "is_available": False,
                    "charge": 0,
                    "display_message": ""
                }
            }

        slot = urgent_slot[0]
        slot_name = slot.get("name")

        # Check if pincode is serviceable for this urgent delivery slot
        urgent_pincodes = frappe.get_all(
            'Urgent Delivery Pincode',
            filters={'parent': slot_name, 'parenttype': 'Urgent Delivery Slot'},
            fields=['pincode'],
            ignore_permissions=True
        )

        # If pincodes are configured, check if user's pincode is in the list
        if urgent_pincodes:
            allowed_pincodes = [p.get('pincode') for p in urgent_pincodes]
            if pincode and str(pincode) not in allowed_pincodes:
                return {
                    "status": True,
                    "message": "Urgent delivery not available for this pincode",
                    "data": {
                        "is_available": False,
                        "charge": 0,
                        "display_message": ""
                    }
                }

        charge = slot.get("delivery_charge", 0)
        time_label = slot.get("name1", "Express")

        return {
            "status": True,
            "message": "Urgent delivery info fetched",
            "data": {
                "is_available": True,
                "charge": charge,
                "slot_name": time_label,
                "display_message": f"Delivery under {time_label} will cost you {charge} Rupees"
            }
        }
        
    except Exception as e:
        frappe.log_error(message=traceback.format_exc(), title="Get Urgent Delivery Info Error")
        return {
            "status": False,
            "message": "Error fetching urgent delivery info",
            "data": [],
            "error": str(e)
        }


@frappe.whitelist()
def toggle_urgent_delivery(cart_id=None, customer_id=None, urgent_delivery=0, pincode=None):
    """
    Toggle urgent delivery for a cart and recalculate totals.
    Args:
        cart_id: Active cart ID
        customer_id: Customer mobile number
        urgent_delivery: 1 to enable, 0 to disable
        pincode: Customer's pincode for delivery charge calculation
    Returns:
        Updated cart totals with urgent delivery charge applied/removed
    """
    try:
        check_header = validate_request()
        if check_header['status'] != True:
            return api_response(
                check_header['status'],
                check_header['message'],
                [],
                check_header["error_type"],
                status_code=check_header['status_code']
            )
        
        resolved_customer_id = None
        active_cart = None

        # Resolve customer by mobile number, Customer ID, or Child Customer ID
        try:
            if customer_id:
                if validate_mobile_no(customer_id):
                    customer = frappe.get_list('Customer', filters={'mobile_number': customer_id}, fields=['name'])
                    if not customer:
                        return api_response(False, "Invalid User", [], "", 400)
                    resolved_customer_id = customer[0]['name']
                elif str(customer_id).upper().startswith('CHILD-'):
                    # Case 4: Child Customer ID — resolve to parent
                    parent_id = frappe.db.get_value('Child Customer', customer_id, 'parent_customer_id')
                    if parent_id:
                        resolved_customer_id = parent_id
                else:
                    customer_name = frappe.db.get_value('Customer', {'name': customer_id}, 'name')
                    if customer_name:
                        resolved_customer_id = customer_name
        except Exception as e:
            frappe.logger().error(f"toggle_urgent_delivery - Error fetching customer: {str(e)}")
            return api_response(False, "Error fetching customer", [], "DB_ERROR", 500)

        # Fetch cart (prefer cart_id when provided)
        try:
            if cart_id:
                cart_name = frappe.db.get_value(
                    'Active Cart',
                    {'name': cart_id},
                    'name',
                    ignore_permissions=True
                )
                if not cart_name:
                    return api_response(False, "No active cart found", [], "", 404)
                active_cart = frappe.get_doc('Active Cart', cart_name)
                if not resolved_customer_id:
                    resolved_customer_id = active_cart.customer_id
                elif active_cart.customer_id != resolved_customer_id:
                    return api_response(False, "Cart does not belong to customer", [], "", 400)
            else:
                if not resolved_customer_id:
                    return api_response(False, "Invalid mobile number", [], "", 400)
                cart_list = frappe.get_list(
                    'Active Cart',
                    filters={'customer_id': resolved_customer_id},
                    fields=["name"],
                    ignore_permissions=True
                )
                if not cart_list:
                    return api_response(False, "No active cart found", [], "", 404)
                active_cart = frappe.get_doc('Active Cart', cart_list[0]['name'])
        except Exception as e:
            frappe.logger().error(f"toggle_urgent_delivery - Error fetching cart: {str(e)}")
            return api_response(False, "Error fetching cart", [], "DB_ERROR", 500)

        customer_id = resolved_customer_id

        # Get urgent delivery charge from DB
        urgent_charge = 0
        if int(urgent_delivery) == 1:
            tz_kolkata = pytz.timezone("Asia/Kolkata")
            now = datetime.now(tz_kolkata)
            current_time_str = now.strftime("%H:%M:%S")
            day_name = now.strftime("%A")
            available_day = "Mon-Sat" if day_name != "Sunday" else "Sunday"

            urgent_slot = frappe.get_list(
                'Urgent Delivery Slot',
                filters={
                    'enable': 1,
                    'available_days': available_day,
                    'start_time': ["<=", current_time_str],
                    'end_time': [">=", current_time_str]
                },
                fields=["name", "delivery_charge"]
            )

            if urgent_slot:
                slot = urgent_slot[0]
                slot_name = slot.get("name")

                # Check if pincode is serviceable for this urgent delivery slot
                urgent_pincodes = frappe.get_all(
                    'Urgent Delivery Pincode',
                    filters={'parent': slot_name, 'parenttype': 'Urgent Delivery Slot'},
                    fields=['pincode'],
                    ignore_permissions=True
                )

                # If pincodes are configured, validate the pincode
                if urgent_pincodes:
                    allowed_pincodes = [p.get('pincode') for p in urgent_pincodes]
                    if pincode and str(pincode) not in allowed_pincodes:
                        return api_response(False, "Express delivery not available for this pincode", [], "", 400)

                urgent_charge = slot.get("delivery_charge", 0)
            else:
                return api_response(False, "Express delivery not available at this time", [], "", 400)
        
        # Get base delivery charge from pincode
        base_delivery_charge = 0
        if pincode:
            pincode_doc = frappe.db.get_value(
                "Pincode Master",
                {"pincode": str(pincode), "enable": 1},
                ["delivery_charge", "handling_charge", "low_cart_charge"],
                as_dict=True
            )
            if pincode_doc:
                # Use existing logic for base delivery charge
                cart_total = float(active_cart.total_mrp or 0) - float(active_cart.discounted__amount or 0)
                if cart_total < 199:
                    base_delivery_charge = pincode_doc.get("delivery_charge", 0)
                else:
                    base_delivery_charge = pincode_doc.get("handling_charge", 0)
        
        # Calculate total delivery charge
        total_delivery_charge = base_delivery_charge + urgent_charge
        
        # Update cart
        try:
            active_cart.reload()
            active_cart.urgent_delivery = int(urgent_delivery)
            active_cart.delivery_charges = round(total_delivery_charge)
            
            # Recalculate total amount payable
            total_mrp = float(active_cart.total_mrp or 0)
            discounted_amount = float(active_cart.discounted__amount or 0)
            maa_coins = float(active_cart.maa_coins or 0)
            
            subtotal = total_mrp - discounted_amount + total_delivery_charge
            total_payable = max(0, subtotal - maa_coins)

            # Deduct wallet balance so the saved amount matches what cart_data_string shows
            wallet_used = 0
            try:
                from sindhiapp.services.wallet_service import get_wallet_balance
                wallet_balance = get_wallet_balance(customer_id)
                wallet_used = min(wallet_balance, total_payable)
                total_payable = max(0, total_payable - wallet_used)
            except Exception:
                pass

            active_cart.total_amount_payable = round(total_payable)
            active_cart.save(ignore_permissions=True)

            return api_response(True, "Urgent delivery updated successfully", data={
                "urgent_delivery": int(urgent_delivery),
                "urgent_charge": urgent_charge,
                "base_delivery_charge": base_delivery_charge,
                "total_delivery_charge": total_delivery_charge,
                "total_mrp": round(total_mrp),
                "discounted_amount": round(discounted_amount),
                "total_amount_payable": round(total_payable),
                "maa_coins_used": round(maa_coins),
                "wallet_used": round(wallet_used),
                "is_cancellable": 0 if int(urgent_delivery) == 1 else 1
            })
            
        except Exception as e:
            frappe.logger().error(f"toggle_urgent_delivery - Error updating cart: {str(e)}")
            return api_response(False, "Error updating cart", [], "SAVE_ERROR", 500)
        
    except Exception as e:
        frappe.logger().critical(f"toggle_urgent_delivery - Unexpected error: {str(e)}")
        frappe.logger().error(traceback.format_exc())
        return api_response(False, "Unexpected error occurred", [], "UNKNOWN_ERROR", 500)
