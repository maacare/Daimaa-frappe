import frappe, json ,datetime ,requests
import http.client
import random
from datetime import date

# MSG91 credentials
MSG91_AUTH_KEY = "469709AJknqWnY5C6568cc0d1cP1"
MSG91_TEMPLATE_ID = "6a29131cd0bd3306ca086a32"
MSG91_SENDER_ID = "DAIMAH"
from datetime import datetime


def _get_allowed_order_statuses():
    """
    Returns the list of Order workflow state names where view_in_customer_app = 1,
    scoped to the currently ACTIVE workflow for the Order doctype only.
    """
    try:
        rows = frappe.db.sql("""
            SELECT wds.state
            FROM `tabWorkflow Document State` wds
            INNER JOIN `tabWorkflow` w ON w.name = wds.parent
            WHERE w.document_type = 'Order'
              AND w.is_active = 1
              AND wds.view_in_customer_app = 1
            ORDER BY wds.idx ASC
        """, as_dict=False)
        return [r[0] for r in rows]
    except Exception as e:
        frappe.log_error(frappe.get_traceback(), "_get_allowed_order_statuses failed")
        return []


def _build_customer_status_map():
    """
    Builds a dict mapping every workflow state → nearest customer-visible state.
    Hidden states (view_in_customer_app=0) are mapped to the last visible state
    that appears before them in the workflow sequence (by idx).
    If no visible predecessor exists, falls back to the state itself.
    """
    try:
        rows = frappe.db.sql("""
            SELECT wds.state, wds.view_in_customer_app
            FROM `tabWorkflow Document State` wds
            INNER JOIN `tabWorkflow` w ON w.name = wds.parent
            WHERE w.document_type = 'Order'
              AND w.is_active = 1
            ORDER BY wds.idx ASC
        """, as_dict=True)
        mapping = {}
        last_visible = None
        for row in rows:
            if row["view_in_customer_app"]:
                last_visible = row["state"]
            mapping[row["state"]] = last_visible if last_visible else row["state"]
        return mapping
    except Exception:
        frappe.log_error(frappe.get_traceback(), "_build_customer_status_map failed")
        return {}


@frappe.whitelist()
def debug_workflow_state_flags():
    """Temporary debug: shows view_in_customer_app value for every Order workflow state."""
    try:
        rows = frappe.db.sql("""
            SELECT wds.state, wds.view_in_customer_app, wds.idx, w.name as workflow_name, w.is_active
            FROM `tabWorkflow Document State` wds
            INNER JOIN `tabWorkflow` w ON w.name = wds.parent
            WHERE w.document_type = 'Order'
              AND w.is_active = 1
            ORDER BY wds.idx ASC
        """, as_dict=True)
        return {"rows": rows, "count": len(rows), "status_map": _build_customer_status_map()}
    except Exception as e:
        return {"error": str(e)}
from dateutil.tz import gettz
import pytz
from datetime import datetime, timedelta
import json
import string
import re
import traceback
from sindhiapp.utils.common_util import validate_mobile_no


# Default App Hash for SMS Retriever API (Android auto-fetch OTP)
# This should be replaced with your actual release build app hash
DEFAULT_APP_HASH = "FA+9qCX9VSu"


def get_urgent_delivery_charge():
    """
    Get urgent delivery charge from Urgent Delivery Slot doctype.
    Returns the charge amount based on current time and day.
    Falls back to 30 if no slot is found.
    """
    try:
        tz_kolkata = pytz.timezone('Asia/Kolkata')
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
            fields=["delivery_charge"]
        )
        
        if urgent_slot:
            return urgent_slot[0].get("delivery_charge", 30)
        return 30  # Default fallback
    except Exception as e:
        frappe.log_error(message=str(e), title="Get Urgent Delivery Charge Error")
        return 30  # Default fallback


@frappe.whitelist()
def get_del_last_location(dt):
    dt = frappe.get_all("Delivery Tracker",filters={"delivery_trip":dt})
    if(len(dt) > 0):
        new_dt = frappe.get_doc("Delivery Tracker",dt[0]['name'])
        return new_dt.locations[-1]
    return dt

@frappe.whitelist()
def deliveery_slot_api():
    del_slots = {}
    tz_NY = pytz.timezone('Asia/Kolkata')   
    datetime_NY = datetime.now(tz_NY)  
    time_data = datetime_NY.strftime("%H:%M:%S")
    now = datetime.now()
    day_name = now.strftime("%A")
    slots = frappe.get_list('Delivery Slots',filters={'enable':1},fields={"tittle"},order_by='end_time')
    del_slot = frappe.get_list('Delivery Slots',filters={'enable':1,'start_time':[">=",time_data]},fields={"tittle"},order_by='end_time')
    del_slots['tomm_next'] = slots  
    if day_name != "Sunday":
        del_slots['today'] = del_slot             
    elif day_name == "Sunday":
        time_str = "17:00:00"
        time_obj = datetime.strptime(time_str, "%H:%M:%S")
        formatted_time = time_obj.strftime("%H:%M:%S")
        del_slot_s = frappe.get_list('Delivery Slots',filters={'enable':1,'start_time':[">=",time_data],'end_time':["<=",formatted_time]},fields={"tittle"},order_by='end_time')
        del_slots['today'] = del_slot_s

    return del_slots

@frappe.whitelist()
def urgent_deliveery_slot_api():
    del_slots = []
    tz_NY = pytz.timezone('Asia/Kolkata')   
    datetime_NY = datetime.now(tz_NY)  
    time_data = datetime_NY.strftime("%H:%M:%S")
    now = datetime.now()
    day_name = now.strftime("%A")
    del_slot_a = frappe.get_list('Urgent Delivery Slot',filters={'enable':1,'available_days':"Mon-Sat",'start_time':["<=",time_data],'end_time':[">=",time_data]},fields={"name1"})
    for i in del_slot_a:
        if day_name != "Sunday":
            del_slots.append(i)             
    del_slot_s = frappe.get_list('Urgent Delivery Slot',filters={'enable':1,'available_days':"Sunday",'start_time':["<=",time_data],'end_time':[">=",time_data]},fields={"name1"})
    for j in del_slot_s:
        if day_name == "Sunday":
            del_slots.append(j)   
    return del_slots

@frappe.whitelist()
def active_cart(customer,items_array=[]):
    # Resolve customer: keep child_customer_id separate for cart isolation
    child_customer_id = ""
    if customer and str(customer).upper().startswith('CHILD-'):
        child_customer_id = customer
        customer = frappe.db.get_value('Child Customer', customer, 'parent_customer_id') or customer
    elif "CUST" not in str(customer):
        print("customer_id",customer)
        customer = frappe.db.get_value("Customer",{"mobile_number":customer},['name'])
        print("new customer_id",customer)
    if child_customer_id:
        cart = frappe.get_all('Active Cart', filters={'customer_id': customer, 'child_customer_id': child_customer_id}, fields=["*"])
    else:
        cart = frappe.db.sql("""
            SELECT * FROM `tabActive Cart`
            WHERE customer_id = %s AND (child_customer_id = '' OR child_customer_id IS NULL)
        """, customer, as_dict=True)
    items = json.loads(items_array)

    # Out-of-stock products cannot be added or have their quantity increased.
    # Reducing / removing them (and re-sending an unchanged quantity) is still allowed.
    from sindhiapp.stock_utils import get_out_of_stock_product_ids, get_invisible_product_ids
    # Invisible (admin-hidden) products cannot be added or updated at all
    invisible_ids = get_invisible_product_ids([it["product_id"] for it in items])
    if invisible_ids:
        names = [frappe.db.get_value("Product Master", b, "product_name") or b for b in invisible_ids]
        return {
            "status": "failed",
            "message": "Product not available: " + ", ".join(names),
            "unavailable_items": list(invisible_ids)
        }
    existing_qty = {}
    if len(cart) != 0:
        for c in frappe.get_list("Active Cart Item", filters={'parent': cart[0]['name']}, fields=["product_id", "product_quantity"]):
            existing_qty[c["product_id"]] = existing_qty.get(c["product_id"], 0) + float(c["product_quantity"] or 0)
    oos_ids = get_out_of_stock_product_ids([it["product_id"] for it in items])
    if oos_ids:
        blocked = [it["product_id"] for it in items
                   if it["product_id"] in oos_ids and float(it["product_quantity"] or 0) > existing_qty.get(it["product_id"], 0)]
        if blocked:
            names = [frappe.db.get_value("Product Master", b, "product_name") or b for b in blocked]
            return {
                "status": "failed",
                "message": "Out of stock: " + ", ".join(names),
                "out_of_stock_items": blocked
            }
        # unchanged out-of-stock lines are already in the cart; do not add them again
        items = [it for it in items
                 if not (it["product_id"] in oos_ids and it["product_id"] in existing_qty
                         and float(it["product_quantity"] or 0) == existing_qty[it["product_id"]])]

    if(len(cart) == 0):
        new_doc = frappe.new_doc("Active Cart")
        new_doc.customer_id = customer
        # Sync contact_number from Customer
        contact_num = frappe.db.get_value("Customer", customer, "contact_number")
        if contact_num:
            new_doc.contact_number = contact_num
        new_doc.child_customer_id = child_customer_id
        for i in items:
            product_pr = frappe.get_doc('Product Master',i["product_id"])
            product = i["product_id"]
            qty = i["product_quantity"]
            child = frappe.new_doc("Active Cart Item")
            child.update({"product_id" : product ,"product_quantity": qty,"product_mrp":product_pr.mrp_price ,"product_sale_price":product_pr.sale_price ,"unit_master":product_pr.unit_master , "packing_unit_master":product_pr.packing_unit_master})
            new_doc.append("item",child)
        # new_doc.insert()
        try:
            add_val = new_doc.insert()
            frappe.db.commit()
            parent1 = add_val.name
            item_count = frappe.get_list("Active Cart Item",filters={'parent':parent1},fields={"name"})
            return "Success",len(item_count)
        except frappe.UniqueValidationError:
            # Race condition: another concurrent request already created the cart.
            # Reload the existing cart and fall through to the update path.
            frappe.db.rollback()
            if child_customer_id:
                cart = frappe.get_all('Active Cart', filters={'customer_id': customer, 'child_customer_id': child_customer_id}, fields=["*"])
            else:
                cart = frappe.db.sql("""
                    SELECT * FROM `tabActive Cart`
                    WHERE customer_id = %s AND (child_customer_id = '' OR child_customer_id IS NULL)
                """, customer, as_dict=True)
            if not cart:
                frappe.throw("Failed to create or retrieve Active Cart for customer {0}".format(customer))

    else:
        child = frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"*"})
        to_add_list = []
        to_add_qty = []
        to_update_list = []
        to_update_qty = []

        for i in items:
            for j in child:
                if(i["product_id"] == j["product_id"]):
                    if(i["product_quantity"] != j["product_quantity"]):
                        to_update_list.append(i["product_id"])
                        to_update_qty.append(i["product_quantity"])

        for item in items:
            if(item["product_id"] not in to_update_list):
                to_add_list.append(item["product_id"])
                to_add_qty.append(item["product_quantity"])

    new_cart = cart[0]
    carts = frappe.get_doc("Active Cart", cart[0]['name'])
    
    i = 0
    
    for item in to_add_list:
        product_pr = frappe.get_doc('Product Master',item)
        carts.append("item",{
            "product_id" : item,
            "product_quantity": to_add_qty[i],
            "product_mrp":product_pr.mrp_price ,
            "product_sale_price":product_pr.sale_price ,
            "unit_master":product_pr.unit_master , 
            "packing_unit_master":product_pr.packing_unit_master
        })
        i = i+1
        if to_add_list:
            try:
                carts.save(ignore_permissions=True)
            except Exception as e:
                return e
    i=0
    for item in child:
        print(item["product_id"])
        if(item["product_id"] in to_update_list):
            print(to_update_qty)
            if(to_update_qty[i] == 0):
                frappe.db.delete("Active Cart Item",item["name"])
            else:
                doc = frappe.get_doc("Active Cart Item",item["name"])
                doc.product_quantity = to_update_qty[i]
                doc.save(ignore_permissions=True)
            i = i+1 
    print(new_cart)

    # cart.save()
    active_cart_amounts(new_cart,"update")
    
    from sindhiapp.stock_utils import drop_invisible_items
    item_count = drop_invisible_items(frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"name","product_id"}))
    return "Success",len(item_count)

@frappe.whitelist()
def cart_data(customer):
    data = {}
    item_count = []
    child_get = []
    # Resolve customer: keep child_customer_id separate for cart isolation
    child_customer_id = ""
    if customer and str(customer).upper().startswith('CHILD-'):
        child_customer_id = customer
        customer = frappe.db.get_value('Child Customer', customer, 'parent_customer_id') or customer
    elif "CUST" not in str(customer):
        print("customer_id",customer)
        customer = frappe.db.get_value("Customer",{"mobile_number":customer},['name'])
        print("new customer_id",customer)

    data["cart_data"] = []
    if child_customer_id:
        cart = frappe.get_all('Active Cart', filters={'customer_id': customer, 'child_customer_id': child_customer_id}, fields=["*"])
    else:
        cart = frappe.db.sql("""
            SELECT * FROM `tabActive Cart`
            WHERE customer_id = %s AND (child_customer_id = '' OR child_customer_id IS NULL)
        """, customer, as_dict=True)
    # Stored totals may be stale if a product was flagged out of stock after the last cart save
    from sindhiapp.stock_utils import mark_out_of_stock, refresh_cart_totals_if_out_of_stock, drop_invisible_items
    if cart and refresh_cart_totals_if_out_of_stock(cart[0]['name']):
        cart = frappe.get_all('Active Cart', filters={'name': cart[0]['name']}, fields=["*"])
    # Add wallet balance calculation to each cart item
    for i in cart:
        try:
            from sindhiapp.services.wallet_service import get_wallet_balance
            wallet_balance = get_wallet_balance(customer)
            amt = float(i.get('total_amount_payable') or 0)
            wallet_used = min(wallet_balance, amt)
            i["wallet_balance"] = wallet_balance
            i["wallet_used"] = wallet_used
        except Exception:
            i["wallet_balance"] = 0.0
            i["wallet_used"] = 0.0
    data["cart_data"] = cart
    # for i in cart:
    #     total = round(i['total_mrp'])
    #     disc = round(i['discounted__amount'])
    #     savee = round(i['total_saving'])
    #     deli = round(i['delivery_charges'])
    #     amt = round(i['total_amount_payable'])
    #     i["total_mrp"] = str(total) 
    #     i["discounted__amount"] = str(disc) 
    #     i["total_saving"] = str(savee) 
    #     i["delivery_charges"] = str(deli) 
    #     i["total_amount_payable"] = str(amt) 
           
    #     data["cart_data"].append(i)
    
    if cart != {}:
        child_get = frappe.get_list("Active Cart Item",filters=[["parent","=",cart[0]['name']],["product_p_c","!=","Medicine"],["received_by","!=","Upload Prescription"]],fields={"*"})
        data["child_get"] = child_get
        child_get_medicine = frappe.get_list("Active Cart Item",filters=[["parent","=",cart[0]['name']],["product_p_c","=","Medicine"],["received_by","!=","Upload Prescription"]],fields={"*"})
        data["child_medicine"] = child_get_medicine
        child_get_up = frappe.get_list("Active Cart Item",filters=[["parent","=",cart[0]['name']],["received_by","=","Upload Prescription"]],fields={"*"})
        data["child_up"] = child_get_up
        # Admin-hidden (invisible) products never show in the cart
        child_get = drop_invisible_items(child_get)
        child_get_medicine = drop_invisible_items(child_get_medicine)
        child_get_up = drop_invisible_items(child_get_up)
        data["child_get"] = child_get
        data["child_medicine"] = child_get_medicine
        data["child_up"] = child_get_up
        mark_out_of_stock(child_get + child_get_medicine + child_get_up)
        data["item_count"] = len(child_get)+len(child_get_medicine)+len(child_get_up)
    else:
        data["child_get"] = "NO Data"
        data["item_count"] = "No Data"
    return data

    # if cart != {}:
    #     data["child_get"] = []
    #     data["child_medicine"] = []
    #     data["child_up"] = []
    #     child_get = frappe.get_list("Active Cart Item",filters=[["parent","=",cart[0].name],["product_p_c","!=","Medicine"],["received_by","!=","Upload Prescription"]],fields={"*"})
    #     for c in child_get:
    #         pro_mrp = round(c['product_mrp'])
    #         sales_p = round(c['product_sale_price'])
    #         c['product_mrp'] = str(pro_mrp)
    #         c['product_sale_price'] = str(sales_p)
    #         data["child_get"].append(c)
    #     child_get_medicine = frappe.get_list("Active Cart Item",filters=[["parent","=",cart[0].name],["product_p_c","=","Medicine"],["received_by","!=","Upload Prescription"]],fields={"*"})
    #     for me in child_get_medicine:
    #         pro_mrp = round(me['product_mrp'])
    #         sales_p = round(me['product_sale_price'])
    #         c['product_mrp'] = str(pro_mrp)
    #         c['product_sale_price'] = str(sales_p)
    #         data["child_medicine"].append(me)
    #     # data["child_medicine"] = child_get_medicine
    #     child_get_up = frappe.get_list("Active Cart Item",filters=[["parent","=",cart[0].name],["received_by","=","Upload Prescription"]],fields={"*"})
    #     for up in child_get_up:
    #         pro_mrp = round(up['product_mrp'])
    #         sales_p = round(up['product_sale_price'])
    #         c['product_mrp'] = str(pro_mrp)
    #         c['product_sale_price'] = str(sales_p)
    #         data["child_up"].append(up)
    #     data["item_count"] = len(child_get)+len(child_get_medicine)+len(child_get_up)
    # else:
    #     data["child_get"] = "NO Data"
    #     data["item_count"] = "No Data"
    # return data



# @frappe.whitelist()
# def cart_data_string(customer):
#     data = {}
#     item_count = []
#     child_get = []

#     data["cart_data"] = []
#     cart = frappe.get_list('Active Cart',filters={'customer_id':customer},fields={"*"})
#     # data["cart_data"] = cart
#     for i in cart:
#         total = round(i['total_mrp'])
#         disc = round(i['discounted__amount'])
#         savee = round(i['total_saving'])
#         deli = round(i['delivery_charges'])
#         amt = round(i['total_amount_payable'])
#         i["total_mrp"] = str(total) 
#         i["discounted__amount"] = str(disc) 
#         i["total_saving"] = str(savee) 
#         i["delivery_charges"] = str(deli) 
#         i["total_amount_payable"] = str(amt) 
           
#         data["cart_data"].append(i)
    
#     # if cart != {}:
#     #     child_get = frappe.get_list("Active Cart Item",filters=[["parent","=",cart[0].name],["product_p_c","!=","Medicine"],["received_by","!=","Upload Prescription"]],fields={"*"})
#     #     data["child_get"] = child_get
#     #     child_get_medicine = frappe.get_list("Active Cart Item",filters=[["parent","=",cart[0].name],["product_p_c","=","Medicine"],["received_by","!=","Upload Prescription"]],fields={"*"})
#     #     data["child_medicine"] = child_get_medicine
#     #     child_get_up = frappe.get_list("Active Cart Item",filters=[["parent","=",cart[0].name],["received_by","=","Upload Prescription"]],fields={"*"})
#     #     data["child_up"] = child_get_up
#     #     data["item_count"] = len(child_get)+len(child_get_medicine)+len(child_get_up)
#     # else:
#     #     data["child_get"] = "NO Data"
#     #     data["item_count"] = "No Data"
#     # return data

#     if cart != {}:
#         data["child_get"] = []
#         data["child_medicine"] = []
#         data["child_up"] = []
#         child_get = frappe.get_list("Active Cart Item",filters=[["parent","=",cart[0].name],["product_p_c","!=","Medicine"],["received_by","!=","Upload Prescription"]],fields={"*"})
#         for c in child_get:
#             prod = frappe.get_doc('Product Master',c['product_id'])
#             pro_mrp = round(c['product_mrp'])
#             sales_p = round(c['product_sale_price'])
#             c['product_mrp'] = str(pro_mrp)
#             c['product_sale_price'] = str(sales_p)
#             c['unit_master'] = prod.unit_master
#             c['packing_unit_master'] = prod.packing_unit_master
#             data["child_get"].append(c)
#         child_get_medicine = frappe.get_list("Active Cart Item",filters=[["parent","=",cart[0].name],["product_p_c","=","Medicine"],["received_by","!=","Upload Prescription"]],fields={"*"})
#         for me in child_get_medicine:
#             prod = frappe.get_doc('Product Master',me['product_id'])
#             pro_mrp = round(me['product_mrp'])
#             sales_p = round(me['product_sale_price'])
#             me['product_mrp'] = str(pro_mrp)
#             me['product_sale_price'] = str(sales_p)
#             me['unit_master'] = prod.unit_master
#             me['packing_unit_master'] = prod.packing_unit_master
#             data["child_medicine"].append(me)
#         child_get_up = frappe.get_list("Active Cart Item",filters=[["parent","=",cart[0].name],["received_by","=","Upload Prescription"]],fields={"*"})
#         for up in child_get_up:
#             prod = frappe.get_doc('Product Master',up['product_id'])
#             pro_mrp = round(up['product_mrp'])
#             sales_p = round(up['product_sale_price'])
#             up['product_mrp'] = str(pro_mrp)
#             up['product_sale_price'] = str(sales_p)
#             up['unit_master'] = prod.unit_master
#             up['packing_unit_master'] = prod.packing_unit_master
#             data["child_up"].append(up)
#         data["item_count"] = len(child_get)+len(child_get_medicine)+len(child_get_up)
#     else:
#         data["child_get"] = "NO Data"
#         data["item_count"] = "No Data"
#     return data

@frappe.whitelist()
def cart_data_string(customer):
    # Resolve customer: keep child_customer_id separate for cart isolation
    child_customer_id = ""
    if customer and str(customer).upper().startswith('CHILD-'):
        child_customer_id = customer
        customer = frappe.db.get_value('Child Customer', customer, 'parent_customer_id') or customer
    elif "CUST" not in str(customer):
        print("customer_id",customer)
        customer = frappe.db.get_value("Customer",{"mobile_number":customer},['name'])
        print("new customer_id",customer)
    data = {}
    item_count = []
    child_get = []

    data["cart_data"] = []
    if child_customer_id:
        cart = frappe.get_all('Active Cart', filters={'customer_id': customer, 'child_customer_id': child_customer_id}, fields=["*"])
    else:
        cart = frappe.db.sql("""
            SELECT * FROM `tabActive Cart`
            WHERE customer_id = %s AND (child_customer_id = '' OR child_customer_id IS NULL)
        """, customer, as_dict=True)
    # data["cart_data"] = cart
    # Stored totals may be stale if a product was flagged out of stock after the last cart save
    from sindhiapp.stock_utils import refresh_cart_totals_if_out_of_stock
    if cart and refresh_cart_totals_if_out_of_stock(cart[0]['name']):
        cart = frappe.get_all('Active Cart', filters={'name': cart[0]['name']}, fields=["*"])
    for i in cart:
        total = round(i['total_mrp'])
        disc = round(i['discounted__amount'])
        savee = round(i['total_saving'])
        deli = round(i['delivery_charges'])
        amt = round(i['total_amount_payable'])
        i["total_mrp"] = str(total)
        i["discounted__amount"] = str(disc)
        i["total_saving"] = str(savee)
        i["delivery_charges"] = str(deli)

        # Deduct wallet balance from total_amount_payable directly
        # Return wallet info in API response (for display), but DON'T save to cart
        # create_order will calculate wallet deduction fresh based on current balance
        try:
            from sindhiapp.services.wallet_service import get_wallet_balance
            wallet_balance = get_wallet_balance(customer)
            wallet_used = min(wallet_balance, amt)
            adjusted_amt = max(0, amt - wallet_used)
            i["wallet_balance"] = wallet_balance
            i["wallet_used"] = wallet_used
            i["total_amount_payable"] = str(adjusted_amt)
        except Exception as e:
            frappe.log_error(f"cart_data_string: Wallet calculation error for {customer}: {str(e)}", "Cart Wallet Error")
            i["wallet_balance"] = 0.0
            i["wallet_used"] = 0.0
            i["total_amount_payable"] = str(amt)

        data["cart_data"].append(i)
    
    # if cart != {}:
    #     child_get = frappe.get_list("Active Cart Item",filters=[["parent","=",cart[0].name],["product_p_c","!=","Medicine"],["received_by","!=","Upload Prescription"]],fields={"*"})
    #     data["child_get"] = child_get
    #     child_get_medicine = frappe.get_list("Active Cart Item",filters=[["parent","=",cart[0].name],["product_p_c","=","Medicine"],["received_by","!=","Upload Prescription"]],fields={"*"})
    #     data["child_medicine"] = child_get_medicine
    #     child_get_up = frappe.get_list("Active Cart Item",filters=[["parent","=",cart[0].name],["received_by","=","Upload Prescription"]],fields={"*"})
    #     data["child_up"] = child_get_up
    #     data["item_count"] = len(child_get)+len(child_get_medicine)+len(child_get_up)
    # else:
    #     data["child_get"] = "NO Data"
    #     data["item_count"] = "No Data"
    # return data

    if cart != {}:
        data["child_get"] = []
        data["child_medicine"] = []
        data["child_up"] = []
        
        # Get ALL cart items and categorize based on Product Master's p_r field
        all_cart_items = frappe.get_list("Active Cart Item", filters=[["parent", "=", cart[0]['name']]], fields={"*"})
        
        from sindhiapp.stock_utils import drop_invisible_items
        all_cart_items = drop_invisible_items(all_cart_items)

        for item in all_cart_items:
            # Fetch product details to check p_r (prescription required) flag
            prod = frappe.get_doc('Product Master', item['product_id'])
            
            # Format prices
            pro_mrp = round(item['product_mrp'])
            sales_p = round(item['product_sale_price'])
            item['product_mrp'] = str(pro_mrp)
            item['product_sale_price'] = str(sales_p)
            item['unit_master'] = prod.unit_master
            item['packing_unit_master'] = prod.packing_unit_master
            item['apc'] = prod.coupon_code
            item['out_of_stock'] = 1 if prod.out_of_stock else 0
            
            # Check Product Master's p_r field to determine prescription requirement
            # p_r = 0 means NO prescription required (OTC) - goes to child_medicine
            # p_r = 1 means prescription IS required - goes to child_up
            
            # Get p_r value directly from product - NO DEFAULT
            prescription_required = None
            
            # Debug: Check what value p_r has
            if hasattr(prod, 'p_r'):
                raw_p_r = prod.p_r
                frappe.log_error(f"Product {item['product_id']}: p_r exists with raw value: '{raw_p_r}' (type: {type(raw_p_r).__name__})", "DEBUG p_r Raw Value")
                prescription_required = int(prod.p_r) if prod.p_r is not None else None
            else:
                frappe.log_error(f"Product {item['product_id']}: p_r field NOT FOUND in Product Master", "DEBUG p_r Missing")
            
            # If p_r field doesn't exist or is None, skip categorization logic
            if prescription_required is None:
                # Field not found - treat as OTC for medicines, regular for non-medicines
                frappe.log_error(f"Product {item['product_id']}: p_r is None, using fallback logic → {'child_medicine' if item['product_p_c'] == 'Medicine' else 'child_get'}", "DEBUG Fallback")
                if item['product_p_c'] == "Medicine":
                    data["child_medicine"].append(item)
                else:
                    data["child_get"].append(item)
                continue
            
            # Log what's happening
            frappe.log_error(f"Product {item['product_id']}: p_r={prescription_required}, product_p_c={item.get('product_p_c')}", "DEBUG Before Logic")
            
            if prescription_required == 1:
                # p_r = 1 means PRESCRIPTION REQUIRED - goes to child_up (Upload Prescription)
                frappe.log_error(f"Product {item['product_id']}: p_r=1 → child_up (prescription required)", "DEBUG Route")
                # Update prices from Product Master for prescription items
                item['product_mrp'] = prod.mrp_price
                item['product_sale_price'] = prod.sale_price
                item['saving_amount'] = prod.total_saving
                
                # Handle loose medicine quantity calculation
                if item.get('loose_medicine') == 1:
                    mrp_qty = float(item['product_mrp']) * int(item['product_quantity'])
                    sale_qty = float(item['product_sale_price']) * int(item['product_quantity'])
                    item['qty_product_mrp'] = round(mrp_qty)
                    item['qty_product_sale_price'] = round(sale_qty)
                    item['qty_saving_amount'] = round(mrp_qty) - round(sale_qty)
                
                data["child_up"].append(item)
                
            elif item['product_p_c'] == "Medicine" and prescription_required == 0:
                # p_r = 0 means NO prescription required (OTC) - goes to child_medicine
                frappe.log_error(f"Product {item['product_id']}: p_r=0 → child_medicine (OTC)", "DEBUG Route")
                data["child_medicine"].append(item)
                
            else:
                # Non-medicine products - goes to child_get
                frappe.log_error(f"Product {item['product_id']}: → child_get (non-medicine or other)", "DEBUG Route")
                data["child_get"].append(item)
        
        
        data["item_count"] = len(data["child_get"]) + len(data["child_medicine"]) + len(data["child_up"])
    else:
        data["child_get"] = "NO Data"
        data["item_count"] = "No Data"
    return data


@frappe.whitelist()
def send_otp_v2(mobile, fcm_token="", app_hash=""):
    """
    Send OTP to mobile number via MSG91 with optional app_hash for Android SMS auto-fetch.
    
    Args:
        mobile: Mobile number to send OTP
        fcm_token: Firebase Cloud Messaging token (optional)
        app_hash: Android app hash for SMS Retriever API auto-fetch (optional)
                  Frontend should get this using SmsRetriever.getAppHash()
    
    Returns:
        JSON response with OTP send status
    """
    try:
        otp = random.randint(1000, 9999)
        mobile = str(mobile).replace(" ", "")
        
        # Use provided app_hash or default
        sms_app_hash = app_hash if app_hash else DEFAULT_APP_HASH
        
        # Validate mobile number
        if not validate_mobile_no(mobile):
            frappe.log_error(message="Invalid mobile number.", title="Invalid Mobile")
            return json.dumps({"message": "Invalid mobile number.", "type": "error"})
        
        # Check if OTP was already sent in last 1 minute and not used
        last_otp = frappe.db.get_value(
            "OTP Logs",
            filters={
                "mobile": mobile,
                "verified": 0,
                "creation": [">=", frappe.utils.add_to_date(frappe.utils.now(), minutes=-1)]
            },
            fieldname=["name", "otp", "creation"],
            as_dict=True
        )

        if last_otp:
            return "OTP already sent. Please wait 1 minute before requesting again."

        # For testing specific number (can be removed later)
        if mobile == "9870567441":
            otp = 8989
        
        # Prepare request to MSG91 API with app_hash in template
        # MSG91 template should be: "<#> Your OTP is ##OTP##\n##APP_HASH##"
        conn = http.client.HTTPSConnection("control.msg91.com")
        payload = json.dumps({
            "widgetId": "3569726d4b52323538353236"
        })
        headers = {"Content-Type": "application/json"}
        
        try:
            # Send OTP request to API
            # Note: Update template_id to your new template that includes app_hash
            conn.request(
                "POST",
                f"/api/v5/otp?mobile=91{mobile}&authkey={MSG91_AUTH_KEY}"
                f"&otp={otp}&otp_expiry=1&template_id={MSG91_TEMPLATE_ID}&sender={MSG91_SENDER_ID}&realTimeResponse=1",
                payload,
                headers,
            )
            res = conn.getresponse()
            data = res.read().decode("utf-8")
            data_dict = json.loads(data)
            
            # Save OTP log to DB (plain OTP for verification)
            otp_doc = frappe.get_doc({
                "doctype": "OTP Logs",
                "mobile": mobile,
                "otp": otp,  # Store plain OTP
                "verified": 0
            }).insert(ignore_permissions=True)
            frappe.db.commit()
            return data_dict
        except Exception as api_error:
            # Catch API-specific errors
            frappe.log_error(message=str(api_error), title="OTP API Request Failed")
            return json.dumps({"message": "Failed to send OTP", "type": "error", "error": str(api_error)})
    
    except Exception as e:
        # Catch any errors in the outer try-except block
        frappe.log_error(message=str(e), title="Send OTP Failed")
        return json.dumps({"message": "Something went wrong", "type": "error", "error": str(e)})


@frappe.whitelist()
def send_otp(mobile,fcm_token=""):
    otp = str(random.randint(1000,9999))
    mob = str(mobile)
    mobile = mob.replace(" ", "")
    is_valid_mobile = validate_mobile_no(mobile)
    if not is_valid_mobile :
        return "{\"message\":\"Invalid mobile number.\",\"type\":\"error\"}"    
    today = date.today()
    cust = frappe.get_list('Customer',filters={'mobile_number':mobile},fields={"*"})
    frappe.logger().info(f"Login Customer: {cust}")
    if len(cust)==0:
        res = send_otp_v2(mobile, fcm_token)
        frappe.logger().info(f"Login Customer: {cust}")
        if res.get('type') == 'success':
            new_doc=frappe.new_doc("Customer")
            new_doc.mobile_number = mobile
            if len(fcm_token) != 0 and fcm_token != None and fcm_token != "":
                new_doc.fcm_token = fcm_token
            new_doc.insert()
            frappe.db.commit()
        return json.dumps(res)
    else:
        # Bypass OTP limit for test number
        if mobile == "9870567441":
            return json.dumps({"type": "success", "message": "OTP sent successfully"})
        
        if cust[0]['otp_count'] == {}:
            print(" 1 Please call when free")
            customer = frappe.get_doc('Customer', cust[0]['name'])
            customer.otp_count = 1
            customer.otp_date = today
            customer.fcm_token = fcm_token
            response = send_otp_v2(mobile, fcm_token)
            customer.save()
            return json.dumps(response)
        elif cust[0]['otp_date'] != today:
            print(" 2 Please call when free")
            customer = frappe.get_doc('Customer', cust[0]['name'])
            customer.otp_count = 1
            customer.otp_date = today
            customer.fcm_token = fcm_token
            response = send_otp_v2(mobile, fcm_token)
            customer.save()
            return json.dumps(response)
        elif int(cust[0]['otp_count']) < 7 and cust[0]['otp_date'] == today:
            print(" 3 Please call when free")
            customer = frappe.get_doc('Customer', cust[0]['name'])
            customer.otp_count = int(cust[0]['otp_count']) + 1
            customer.otp_date = today
            customer.fcm_token = fcm_token
            response = send_otp_v2(mobile, fcm_token)
            frappe.logger().info(f"Test OTP for lOgin: {response}")
            frappe.logger().info(f"Test OTP for lOgin: {response}")
            customer.save()            
            return json.dumps(response)
        elif int(cust[0]['otp_count']) == 7 and cust[0]['otp_date'] == today:
            return "Limit Exceed"

@frappe.whitelist()
def verify_otp(otp, mobile, fcm_token=""):
    """
    Verify OTP entered by user.

    Args:
        otp: Plain OTP entered by user (auto-fetched or manual)
        mobile: Mobile number
        fcm_token: Firebase Cloud Messaging token for push notifications

    Returns:
        JSON response with verification status, existing flag, customer_id, and promo_code
    """
    import string
    import random

    # Check if customer exists, fetch promo_code field too
    cust = frappe.get_list('Customer', filters={'mobile_number': mobile}, fields=["name", "promo_code"])
    customer_exists = True if len(cust) > 0 else False
    customer_id = None

    otps = str(otp)
    mob = str(mobile)

    # Helper function to generate unique promo code
    def generate_unique_promo_code():
        while True:
            promo_code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
            existing = frappe.db.exists("Customer", {"promo_code": promo_code})
            if not existing:
                return promo_code

    # Initialize promo_code
    promo_code = ""

    # Handle test number with static OTP
    if mob == "9870567441" and otps == "8989":
        if customer_exists and len(cust) > 0:
            customer_id = cust[0]['name']
            customer_doc = frappe.get_doc("Customer", customer_id)

            # Update FCM token if provided
            if fcm_token:
                customer_doc.fcm_token = fcm_token
                customer_doc.save(ignore_permissions=True)
                frappe.db.commit()

            # Handle promo_code - use direct SQL UPDATE to bypass Frappe field validation
            if not cust[0].get('promo_code'):
                promo_code = generate_unique_promo_code()
                # Direct SQL update to set promo_code
                frappe.db.sql(
                    "UPDATE `tabCustomer` SET `promo_code` = %s WHERE `name` = %s",
                    (promo_code, customer_id)
                )
                frappe.db.commit()
            else:
                promo_code = cust[0].get('promo_code')
        else:
            # Create new customer for test number if doesn't exist
            new_customer = frappe.new_doc("Customer")
            new_customer.mobile_number = mob
            if fcm_token:
                new_customer.fcm_token = fcm_token
            promo_code = generate_unique_promo_code()
            new_customer.promo_code = promo_code
            new_customer.insert(ignore_permissions=True)
            frappe.db.commit()
            customer_id = new_customer.name
            customer_exists = True

        # Get is_existing from database (if customer exists, get stored value; else 0)
        is_existing_value = 0
        profile_data = None
        if customer_exists and customer_id:
            is_existing_value = frappe.db.get_value("Customer", customer_id, "is_existing") or 0

            # If existing customer, fetch complete profile data
            if is_existing_value:
                customer_doc = frappe.get_doc("Customer", customer_id)
                profile_data = {
                    "customer_id": customer_doc.name,
                    "full_name": customer_doc.get("full_name") or "",
                    "email": customer_doc.get("email") or "",
                    "date_of_birth": str(customer_doc.get("date_of_birth") or ""),
                    "gender": customer_doc.get("gender") or "",
                    "marital_status": customer_doc.get("marital_status") or ""
                }

        response = {
            "type": "success",
            "message": "OTP verified successfully",
            "existing": bool(is_existing_value),
            "customer_id": customer_id,
            "promo_code": promo_code
        }

        # Add profile_data if existing customer
        if profile_data:
            response["profile_data"] = profile_data

        return json.dumps(response)

    # Verify via MSG91 API
    url = f"https://control.msg91.com/api/verifyRequestOTP.php?authkey={MSG91_AUTH_KEY}&mobile=91{mob}&otp={otps}"
    try:
        response = requests.get(url)
        resp_text = response.text
        frappe.logger().info(f"OTP Verify Response for {mobile}: {resp_text}")

        try:
            resp_json = response.json()
        except Exception:
            # Fallback if not valid JSON
            resp_json = {}

        # If MSG91 response shows success, update local log
        if resp_json.get("type") == "success":
            log = frappe.get_all(
                "OTP Logs",
                filters={"mobile": mob, "otp": otps, "verified": 0},
                fields=["name"],
                order_by="creation desc",
                limit=1
            )
            if log:
                frappe.db.set_value("OTP Logs", log[0]['name'], "verified", 1)
                frappe.db.commit()

            # Update FCM token and generate promo_code for existing customer OR create new customer
            if customer_exists and len(cust) > 0:
                customer_id = cust[0]['name']
                customer_doc = frappe.get_doc("Customer", customer_id)

                # Update FCM token if provided
                if fcm_token:
                    customer_doc.fcm_token = fcm_token
                    customer_doc.save(ignore_permissions=True)
                    frappe.db.commit()

                # Generate promo_code if it doesn't exist - use direct SQL UPDATE
                if not cust[0].get('promo_code'):
                    promo_code = generate_unique_promo_code()
                    # Direct SQL update to set promo_code
                    frappe.db.sql(
                        "UPDATE `tabCustomer` SET `promo_code` = %s WHERE `name` = %s",
                        (promo_code, customer_id)
                    )
                    frappe.db.commit()
                else:
                    promo_code = cust[0].get('promo_code')
            else:
                # Create new customer if doesn't exist
                new_customer = frappe.new_doc("Customer")
                new_customer.mobile_number = mob
                if fcm_token:
                    new_customer.fcm_token = fcm_token
                promo_code = generate_unique_promo_code()
                new_customer.promo_code = promo_code
                new_customer.insert(ignore_permissions=True)
                frappe.db.commit()
                customer_id = new_customer.name
                customer_exists = True

            # Get is_existing from database instead of computing it
            is_existing_value = 0
            profile_data = None
            if customer_exists and customer_id:
                is_existing_value = frappe.db.get_value("Customer", customer_id, "is_existing") or 0

                # If existing customer, fetch complete profile data
                if is_existing_value:
                    customer_doc = frappe.get_doc("Customer", customer_id)
                    profile_data = {
                        "customer_id": customer_doc.name,
                        "full_name": customer_doc.get("full_name") or "",
                        "email": customer_doc.get("email") or "",
                        "date_of_birth": str(customer_doc.get("date_of_birth") or ""),
                        "gender": customer_doc.get("gender") or "",
                        "marital_status": customer_doc.get("marital_status") or ""
                    }

            # Add existing flag, customer_id, and promo_code to successful response
            try:
                resp_json["existing"] = bool(is_existing_value)
                resp_json["customer_id"] = customer_id
                resp_json["promo_code"] = promo_code

                # Add profile_data if existing customer
                if profile_data:
                    resp_json["profile_data"] = profile_data

                return json.dumps(resp_json)
            except Exception:
                # If response is not JSON-serializable, return custom response
                response = {
                    "type": "success",
                    "message": "OTP verified successfully",
                    "existing": bool(is_existing_value),
                    "customer_id": customer_id,
                    "promo_code": promo_code
                }

                # Add profile_data if existing customer
                if profile_data:
                    response["profile_data"] = profile_data

                return json.dumps(response)

    except Exception as e:
        frappe.log_error(message=str(e), title="Verify OTP Failed")
        return json.dumps({
            "message": "Error verifying OTP",
            "type": "error",
            "error": str(e),
            "existing": customer_exists,
            "customer_id": customer_id or "",
            "promo_code": ""
        })

    return resp_text

@frappe.whitelist()
def pharma_customer_registration(mobile,fcm_token):
    cus_data=frappe.get_list("Customer",filters={'name':mobile },fields={"name"})
    if(len(cus_data) == 0):
        new_doc=frappe.new_doc("Customer")
        new_doc.mobile_number = mobile
        new_doc.fcm_token = fcm_token
        new_doc.insert()
        frappe.db.commit()
    else:
        new_doc="Already exists"
    return new_doc

@frappe.whitelist()
def profile_update(full_name,email,mobile_number,gender,marital_status,date_of_birth):
    cus_data=frappe.get_list("Customer",filters={'name':mobile_number },fields={"name"})
    new_doc=frappe.get_doc("Customer",cus_data[0]['name'])
    new_doc.mobile_number = mobile_number
    new_doc.full_name = full_name
    new_doc.gender = gender
    new_doc.marital_status = marital_status
    new_doc.date_of_birth = date_of_birth
    new_doc.email = email
    new_doc.save()
    return new_doc

@frappe.whitelist()
def get_oreder_list_api(customer_id):
    print("Order List Customer ",customer_id)
    child_customer_id = ""
    if customer_id and str(customer_id).upper().startswith('CHILD-'):
        child_customer_id = customer_id
        customer_id = frappe.db.get_value('Child Customer', customer_id, 'parent_customer_id') or customer_id
    elif "CUST" not in str(customer_id):
        print("customer_id",customer_id)
        customer_id = frappe.db.get_value("Customer",{"mobile_number":customer_id},['name'])
        print("new customer_id",customer_id)

    if child_customer_id:
        # Child caller — only that child's orders (existing behaviour, unchanged)
        order = frappe.db.sql("""
            SELECT name, workflow_state, address, total_amount_payable, order_date, order_type,
                   delivery_time, delivery_date, delivery_type, child_customer_id
            FROM `tabOrder`
            WHERE customer_id = %s AND child_customer_id = %s
            ORDER BY creation DESC
        """, (customer_id, child_customer_id), as_dict=True)
    else:
        # Parent caller — own orders AND all child orders under this parent
        order = frappe.db.sql("""
            SELECT name, workflow_state, address, total_amount_payable, order_date, order_type,
                   delivery_time, delivery_date, delivery_type, child_customer_id
            FROM `tabOrder`
            WHERE customer_id = %s
            ORDER BY creation DESC
        """, customer_id, as_dict=True)

    # Batch-fetch relation for every distinct child_customer_id appearing in this
    # result — single extra query, same technique used in list_subscriptions.
    child_ids_in_orders = list({
        o.get('child_customer_id') for o in order if o.get('child_customer_id')
    })
    child_relation_map = {}
    if child_ids_in_orders:
        child_rows = frappe.get_all(
            "Child Customer",
            filters={"name": ["in", child_ids_in_orders]},
            fields=["name", "relation"],
        )
        child_relation_map = {r.name: r.relation or "" for r in child_rows}
    all_data = {}
    all_data['order'] = []
    # all_data['items'] = 0
    # items = [0]
    if len(order)!= 0:
        from datetime import datetime, timedelta
        CANCELLATION_WINDOW_HOURS = 24  # Hardcoded 24 hours limit
        _status_map = _build_customer_status_map()

        for i in order:
            item = frappe.get_list('Order Item',filters={'parent':i.name},fields={"*"})
            i["items"]=len(item)

            # Stamp child relation so parent can identify which child placed the order.
            # For parent-only orders (no child_customer_id) both fields are None/empty.
            cid = i.get("child_customer_id") or None
            i["child_customer_id"] = cid
            i["child_relation"] = child_relation_map.get(cid, "") if cid else None

            # Express delivery orders cannot be cancelled
            is_urgent = i.get("delivery_time") == "30 Min Delivery"
            # Check if Razorpay order is older than 24 hours
            is_razorpay_expired = False
            if i.get("payment_mode") == "Razorpay" and i.get("creation"):
                time_difference = datetime.now() - i.get("creation")
                if time_difference > timedelta(hours=CANCELLATION_WINDOW_HOURS):
                    is_razorpay_expired = True
            i["is_cancellable"] = 1 if (i["workflow_state"] == "Order Placed" and not is_urgent and not is_razorpay_expired) else 0

            # Check if order has been reviewed
            feedback = frappe.get_list(
                "Order Feedback",
                filters={"order_id": i["name"], "customer_id": customer_id},
                fields=["is_reviewed"]
            )
            i["is_reviewed"] = 1 if feedback and feedback[0].get("is_reviewed") else 0

            # Post-delivery rider states must never show to the customer.
            # Order freezes at "Delivered" once the rider marks it delivered.
            _POST_DELIVERY = {"Return to Store", "Awaiting New Order", "Arrived at store"}
            _raw_ws = i.get("workflow_state", "")

            # Check if order is delivered (including post-delivery rider states)
            i["is_delivered"] = 1 if (_raw_ws == "Delivered" or _raw_ws in _POST_DELIVERY) else 0

            # Replace workflow_state with the nearest customer-visible state.
            # Post-delivery states resolve to "Delivered"; other internal states
            # (Rider Alert Sent, Rider Not Assigned, etc.) use the status map.
            i["workflow_state"] = "Delivered" if _raw_ws in _POST_DELIVERY else _status_map.get(_raw_ws, _raw_ws)

            # payable_amount: amount user still needs to pay (0 if already paid online)
            wallet_debit = frappe.db.get_value(
                "Wallet Transaction",
                {"transaction_type": "Debit", "reference_type": "Order",
                 "reference_id": i["name"], "status": "Success"},
                "amount"
            ) or 0
            # total_amount_payable is already NET of the wallet deduction — do
            # NOT subtract wallet_debit again (that double-counts it).
            payable = max(0, round(i.get("total_amount_payable", 0)))
            # If Razorpay payment was captured, the remaining was already paid online
            rzp_status = frappe.db.get_value("Order", i["name"], "razorpay_payment_status")
            if rzp_status == "Captured":
                payable = 0
            i["payable_amount"] = payable
            all_data['order'].append(i)
            # items = len(item)
            # all_data["order"].append(items)
            # i["items"].append(len(item))
            # all_data['items']= len(item)
        all_data['allowed_order_statuses'] = _get_allowed_order_statuses()
        return all_data
    else:
        return "No Data Found"

@frappe.whitelist()
def get_oreder_details_api(name):
    order = frappe.get_list('Order',filters={'name':name},fields={"name","workflow_state","address","types","flat_number","lane_number","payment_mode","state","city","pincode","total_amount_payable","total_saving","discounted_amount","order_date","order_type","delivery_date","delivery_time","delivery_type",'address_line2',"total_mrp","delivery_charges","maa_coins","creation","prescription","upload_prescription","call_customer","p_f","delivery_otp"})
    all_data = {}
    all_data['order'] = 0
    all_data['items'] = 0
    if len(order)!= 0:
        from datetime import datetime, timedelta
        CANCELLATION_WINDOW_HOURS = 24  # Hardcoded 24 hours limit
        _status_map = _build_customer_status_map()

        for item in order:
            if(item["delivery_time"] == "30 Min Delivery"):
                item["is_urgent"] = 1
            else:
                item["is_urgent"] = 0
            # Check if Razorpay order is older than 24 hours
            is_razorpay_expired = False
            if item.get("payment_mode") == "Razorpay" and item.get("creation"):
                time_difference = datetime.now() - item.get("creation")
                if time_difference > timedelta(hours=CANCELLATION_WINDOW_HOURS):
                    is_razorpay_expired = True
            # Express delivery orders and Razorpay orders older than 24 hours cannot be cancelled
            item["is_cancellable"] = 1 if (item["workflow_state"] == "Order Placed" and item["is_urgent"] == 0 and not is_razorpay_expired) else 0
            
            # Check if order contains prescription-required medicines
            order_items = frappe.get_list('Order Item', filters={'parent': item['name']}, fields={"product_id"})
            prescription_required_items = False
            
            for order_item in order_items:
                try:
                    product = frappe.get_doc('Product Master', order_item['product_id'])
                    # Check if product requires prescription (p_r = 1)
                    if hasattr(product, 'p_r') and product.p_r is not None:
                        p_r_value = int(product.p_r)
                        if p_r_value == 1:
                            prescription_required_items = True
                            break
                except Exception as e:
                    frappe.log_error(f"Error checking product {order_item['product_id']}: {str(e)}", "get_oreder_details_api")
                    continue
            
            # Only add prescription information if order contains prescription-required items
            if prescription_required_items:
                # Get prescription URL from multiple sources
                prescription_url = ""
                
                # Method 1: Check direct prescription field (image URL)
                prescription_value = item.get("prescription")
                if prescription_value and prescription_value.strip() and prescription_value.strip().lower() != "null":
                    prescription_url = prescription_value.strip()
                
                # Method 2: Check upload_prescription field (prescription ID)
                upload_prescription_value = item.get("upload_prescription")
                if not prescription_url and upload_prescription_value and upload_prescription_value.strip().lower() != "null":
                    try:
                        upload_prescription_id = upload_prescription_value.strip()
                        # Fetch prescription URL from Upload Prescription doctype
                        prescription_doc = frappe.get_doc("Upload Prescription", upload_prescription_id)
                        if hasattr(prescription_doc, 'prescription_image') and prescription_doc.prescription_image:
                            prescription_url = prescription_doc.prescription_image
                        elif hasattr(prescription_doc, 'prescription') and prescription_doc.prescription:
                            prescription_url = prescription_doc.prescription
                    except Exception as e:
                        frappe.log_error(f"Error fetching Upload Prescription {upload_prescription_id}: {str(e)}", "get_oreder_details_api")
                
                # Get call_customer value safely (field might not exist yet)
                call_customer = 0
                try:
                    call_customer = int(frappe.db.get_value("Order", item['name'], "call_customer") or 0)
                except Exception:
                    call_customer = 0
                
                if prescription_url:
                    # Prescription uploaded - show "View Prescription"
                    item["prescription_status"] = "View Prescription"
                    item["prescription_url"] = prescription_url
                    item["prescription_action"] = "view"
                elif call_customer == 1:
                    # Customer said "I don't have prescription" - show "Pending"
                    item["prescription_status"] = "Pending"
                    item["prescription_url"] = ""
                    item["prescription_action"] = "pending"
                else:
                    # No prescription and customer didn't indicate lack of prescription - show "Prescription Required"
                    item["prescription_status"] = "Prescription Required"
                    item["prescription_url"] = ""
                    item["prescription_action"] = "required"
            else:
                # No prescription-required items - don't show prescription check
                item["prescription_status"] = None
                item["prescription_url"] = None
                item["prescription_action"] = None

            # Always include uploaded prescription image in response
            item["prescription_image"] = item.get("prescription") or ""

            # Include delivery OTP so customer can share it with rider on delivery
            item["delivery_otp"] = item.get("delivery_otp") or ""

            # Only include call_customer if p_f=1 (prescription flow)
            if int(item.get("p_f") or 0) == 1:
                item["call_customer"] = int(item.get("call_customer") or 0)
            else:
                item.pop("call_customer", None)
            
            # payable_amount: amount user still needs to pay (0 if already paid online)
            wallet_debit = frappe.db.get_value(
                "Wallet Transaction",
                {"transaction_type": "Debit", "reference_type": "Order",
                 "reference_id": item["name"], "status": "Success"},
                "amount"
            ) or 0
            # total_amount_payable is already NET of the wallet deduction — do
            # NOT subtract wallet_debit again (that double-counts it).
            payable = max(0, round(item.get("total_amount_payable", 0)))
            # If Razorpay payment was captured, the remaining was already paid online
            rzp_status = frappe.db.get_value("Order", item["name"], "razorpay_payment_status")
            if rzp_status == "Captured":
                payable = 0
            item["payable_amount"] = payable
            item["wallet"] = wallet_debit
            # Replace workflow_state with the nearest customer-visible state.
            # Post-delivery rider states (Return to Store, Awaiting New Order, Arrived at store)
            # must show as "Delivered" — never as "Out for Delivery".
            _POST_DELIVERY_D = {"Return to Store", "Awaiting New Order", "Arrived at store"}
            _raw_ws_d = item.get("workflow_state", "")
            item["workflow_state"] = "Delivered" if _raw_ws_d in _POST_DELIVERY_D else _status_map.get(_raw_ws_d, _raw_ws_d)
            # Show user-friendly label for wallet payments in response
            if item.get("payment_mode") == "Wallet payment":
                item["payment_mode"] = "Paid by wallet"
            address = frappe.get_doc("Address",item["address"])
            if(address):
                if(address.latitude and address.longitude):
                    item["destinationCoordinates"] = {
                        "latitude":address.latitude,
                        "longitude": address.longitude
                    }
        # Fetch order items and add p_r field from Product Master
        items = frappe.get_list('Order Item', filters={'parent': order[0]['name']}, fields={"*"})
        
        # Add p_r field to each item from Product Master
        for order_item in items:
            try:
                product = frappe.get_doc('Product Master', order_item['product_id'])
                # Add p_r field to item (0 = OTC, 1 = prescription required)
                if hasattr(product, 'p_r') and product.p_r is not None:
                    order_item['p_r'] = int(product.p_r)
                else:
                    order_item['p_r'] = 0  # Default to OTC if not specified
            except Exception as e:
                frappe.log_error(f"Error fetching p_r for product {order_item.get('product_id')}: {str(e)}", "get_oreder_details_api")
                order_item['p_r'] = 0  # Default to OTC on error
        
        all_data['order'] = order
        all_data['items'] = items
        # --- Subscription block (API spec §8) ---
        # Append only when this order was generated by a subscription.
        # Returns None for all regular orders → client renders screen exactly as today.
        try:
            from sindhiapp.subscription_api import get_subscription_block_for_order
            all_data['subscription'] = get_subscription_block_for_order(order[0]['name'])
        except Exception:
            all_data['subscription'] = None

        # Only statuses with view_in_customer_app = 1 should be shown in the customer app timeline.
        all_data['allowed_order_statuses'] = _get_allowed_order_statuses()

        return all_data
    else:
        return "No Data Found"
    #test3

# def update_carts(doc,method):
#     if doc.workflow_state == "Approved":
#         notifi = frappe.new_doc('Pharma Notification')
#         notifi.customer_id = doc.customer_id
#         notifi.appontment_id = doc.name
#         notifi.doctype_name = doc.doctype
#         notifi.date = date.today()
#         notifi.title = "Items Is Added In Your Cart Please Check."
#         notifi.save(ignore_permissions=True)
#         frappe.db.commit()

#     getting_doc = frappe.get_list('Active Cart',filters={'customer_id':doc.customer_id},fields={"*"})
#     if(len(getting_doc)== 0):
#         new_document = frappe.new_doc("Active Cart")
#         new_document.customer_id = doc.customer_id
#         new_document.upload_prescription_id = doc.name
#         itemm = frappe.get_all('Upload Prescription Item',filters={'parent':doc.name},fields={"*"})
#         for i in itemm:
#             product = i["product_id"]
#             quantity = i["product_quantity"]
#             child = frappe.new_doc("Active Cart Item")
#             child.update({"product_id" : product ,
#                         "product_quantity": quantity,
#                         'product_name':i["product_name"],
#                         'product_mrp':i["product_mrp"],
#                         'product_sale_price':i["product_sale_price"],
#                         'product_image':i["product_image"],
#                         'received_by':"Upload Prescription"
#             })
#             new_document.append("item",child)
#         new_document.insert()
#         frappe.db.commit()
#     elif (len(getting_doc)!= 0):
#         cart_check = frappe.get_list('Active Cart Item',filters={'parent':getting_doc[0].name},fields={"product_id"})
#         upload_item = frappe.get_all('Upload Prescription Item',filters={'parent':doc.name},fields={"*"})
#         ac_list = []
#         active_item = frappe.get_list('Active Cart Item',filters={'parent':getting_doc[0].name},fields={"*"})
#         for itemsss in active_item:
#             acproduct = itemsss.product_id
#             ac_list.append(acproduct)
#             acd_list = ac_list
#         if(len(cart_check) == 0):
#             new_document = frappe.get_doc("Active Cart",getting_doc[0].name)
#             itemm = frappe.get_all('Upload Prescription Item',filters={'parent':doc.name},fields={"*"})
#             new_document.upload_prescription_id = doc.name
#             for i in itemm:
#                 product = i["product_id"]
#                 quantity = i["product_quantity"]
#                 child = frappe.new_doc("Active Cart Item")
#                 child.update({"product_id" : product ,
#                             "product_quantity": quantity,
#                             'product_name':i["product_name"],
#                             'product_mrp':i["product_mrp"],
#                             'product_sale_price':i["product_sale_price"],
#                             'product_image':i["product_image"],
#                             'received_by':"Upload Prescription"
#                              })
#                 new_document.append("item",child)
#             new_document.save() 
#         if(len(cart_check) != 0):
#             for j in upload_item:
#                 for k in active_item:
#                     child = frappe.get_doc("Active Cart Item",k.name)
#                     product = child.product_id
#                     if(j["product_id"] == k["product_id"]):
#                         child.product_quantity =j["product_quantity"]
#                         child.save()
#                     else:
#                         print("")
#                 if (j["product_id"] in acd_list):
#                     print("")           
#                 else:
#                     if(j["product_id"] not in acd_list):                          
#                         parent = frappe.get_doc('Active Cart',getting_doc[0].name )
#                         parent.upload_prescription_id = doc.name
#                         parent.append("item", {
#                         'product_id': j["product_id"],
#                         'product_quantity':j["product_quantity"],
#                         'product_name':j["product_name"],
#                         'product_mrp':j["product_mrp"],
#                         'product_sale_price':j["product_sale_price"],
#                         'product_image':j["product_image"],                        
#                         'received_by':"Upload Prescription"
#                         })
#                         parent.save()
#                         frappe.db.commit()
#                     index = len(acd_list)
#                     acd_list.insert(index,j["product_id"])

def update_carts(doc,method):
    if doc.workflow_state == "Approved":
        notifi = frappe.new_doc('Pharma Notification')
        notifi.customer_id = doc.customer_id
        notifi.appontment_id = doc.name
        notifi.doctype_name = doc.doctype
        notifi.date = date.today()
        notifi.title = "Items Is Added In Your Cart Please Check."
        notifi.save(ignore_permissions=True)
        frappe.db.commit()

        getting_doc = frappe.get_list('Active Cart',filters={'customer_id':doc.customer_id},fields={"*"})
        if(len(getting_doc)== 0):
            new_document = frappe.new_doc("Active Cart")
            new_document.customer_id = doc.customer_id
            # Sync contact_number from Customer
            contact_num = frappe.db.get_value("Customer", doc.customer_id, "contact_number")
            if contact_num:
                new_document.contact_number = contact_num
            new_document.upload_prescription_id = doc.name
            itemm = frappe.get_all('Upload Prescription Item',filters={'parent':doc.name},fields={"*"})
            for i in itemm:
                product = i["product_id"]
                quantity = i["product_quantity"]
                child = frappe.new_doc("Active Cart Item")
                if i['tablet'] == 1:
                    amt_d = int(i["tablet_single_mrp_price"]) - int(i["tablet_single_sales_price"])
                    saving_amt = 0
                    if amt_d > 0:
                        saving_amt = amt_d

                    child.update({"product_id" : product ,
                    "product_quantity": i["tablet_quantity"],
                    'product_name':i["product_name"],
                    'product_mrp':i["tablet_single_mrp_price"],
                    'product_sale_price':i["tablet_single_sales_price"],
                    'product_image':i["product_image"],
                    'unit_master':i["unit_master"],
                    'packing_unit_master':i["packing_unit_master"],
                    'loose_medicine':1,
                    'saving_amount': saving_amt,
                    'received_by':"Upload Prescription"
                    })
                else:
                    tot_d = frappe.get_doc('Product Master',i["product_id"])
                    child.update({"product_id" : product ,
                    "product_quantity": quantity,
                    'product_name':i["product_name"],
                    'product_mrp':i["product_mrp"],
                    'product_sale_price':i["product_sale_price"],
                    'product_image':i["product_image"],
                    'unit_master':i["unit_master"],
                    'packing_unit_master':i["packing_unit_master_s"],
                    'saving_amount': tot_d.total_saving,
                    'received_by':"Upload Prescription"
                    })
                new_document.append("item",child)
            new_document.insert()
            frappe.db.commit()
        elif (len(getting_doc)!= 0):
            cart_check = frappe.get_list('Active Cart Item',filters={'parent':getting_doc[0]['name']},fields={"product_id"})
            upload_item = frappe.get_all('Upload Prescription Item',filters={'parent':doc.name},fields={"*"})
            ac_list = []
            active_item = frappe.get_list('Active Cart Item',filters={'parent':getting_doc[0]['name']},fields={"*"})
            for itemsss in active_item:
                acproduct = itemsss.product_id
                ac_list.append(acproduct)
                acd_list = ac_list
            if(len(cart_check) == 0):
                new_document = frappe.get_doc("Active Cart",getting_doc[0]['name'])
                itemm = frappe.get_all('Upload Prescription Item',filters={'parent':doc.name},fields={"*"})
                new_document.upload_prescription_id = doc.name
                for i in itemm:
                    product = i["product_id"]
                    quantity = i["product_quantity"]
                    child = frappe.new_doc("Active Cart Item")
                    if i['tablet'] == 1:
                        amt_d = int(i["tablet_single_mrp_price"]) - int(i["tablet_single_sales_price"])
                        saving_amt = 0
                        if amt_d > 0:
                            saving_amt = amt_d
                        child.update({"product_id" : product , 
                        "product_quantity": i["tablet_quantity"],
                        'product_name':i["product_name"],
                        'product_mrp':i["tablet_single_mrp_price"],
                        'product_sale_price':i["tablet_single_sales_price"],
                        'product_image':i["product_image"],
                        'unit_master':i["unit_master"],
                        'packing_unit_master':i["packing_unit_master"],
                        'saving_amount':saving_amt,
                        'loose_medicine':1,
                        'received_by':"Upload Prescription"
                        })
                    else:
                        tot_d = frappe.get_doc('Product Master',i["product_id"])
                        child.update({"product_id" : product ,
                        "product_quantity": quantity,
                        'product_name':i["product_name"],
                        'product_mrp':i["product_mrp"],
                        'product_sale_price':i["product_sale_price"],
                        'product_image':i["product_image"],
                        'unit_master':i["unit_master"],
                        'packing_unit_master':i["packing_unit_master_s"],
                        'saving_amount':tot_d.total_saving,
                        'received_by':"Upload Prescription"
                        })
                    new_document.append("item",child)
                new_document.save() 
            if(len(cart_check) != 0):
                for j in upload_item:
                    for k in active_item:
                        child = frappe.get_doc("Active Cart Item",k.name)
                        product = child.product_id
                        if(j["product_id"] == k["product_id"]):
                            if j['tablet'] == 1:
                                amt_d = int(j["tablet_single_mrp_price"]) - int(j["tablet_single_sales_price"])
                                saving_amt = 0
                                if amt_d > 0:
                                    saving_amt = amt_d
                                child.product_quantity = j["tablet_quantity"]
                                print("=======================================")
                                print("uuuuuuuuuuuuuuppppppppdaaaaateeeeeeeee")
                                print("****************************************")
                                child.product_mrp =j["tablet_single_mrp_price"]
                                child.product_sale_price =j["tablet_single_sales_price"]
                                child.unit_master = j["unit_master"]
                                child.loose_medicine = 1
                                child.packing_unit_master = j["packing_unit_master"]
                                child.saving_amount = saving_amt
                                child.save()
                            else:
                                child.product_quantity =j["product_quantity"]
                                child.save()
                            cart_save = frappe.get_doc('Active Cart',getting_doc[0]['name'])
                            cart_save.save()
                            
                        else:
                            print("")
                    if (j["product_id"] in acd_list):
                        print("")           
                    else:
                        if(j["product_id"] not in acd_list):                          
                            parent = frappe.get_doc('Active Cart',getting_doc[0]['name'] )
                            parent.upload_prescription_id = doc.name
                            if j['tablet'] == 1:
                                amt_d = int(j["tablet_single_mrp_price"]) - int(j["tablet_single_sales_price"])
                                saving_amt = 0
                                if amt_d > 0:
                                    saving_amt = amt_d
                                parent.append("item", {
                                'product_id': j["product_id"],
                                "product_quantity": j["tablet_quantity"],
                                'product_name':j["product_name"],
                                'product_mrp':j["tablet_single_mrp_price"],
                                'product_sale_price':j["tablet_single_sales_price"],
                                'product_image':j["product_image"],
                                'unit_master':j["unit_master"],
                                'packing_unit_master':j["packing_unit_master_s"],
                                'saving_amount':saving_amt,
                                'loose_medicine':1,
                                'received_by':"Upload Prescription"
                                })
                            else:
                                tot_d = frappe.get_doc('Product Master',j["product_id"])
                                parent.append("item", {
                                'product_id': j["product_id"],
                                'product_quantity':j["product_quantity"],
                                'product_name':j["product_name"],
                                'product_mrp':j["product_mrp"],
                                'product_sale_price':j["product_sale_price"],
                                'product_image':j["product_image"],
                                'unit_master':j["unit_master"],
                                'packing_unit_master':j["packing_unit_master_s"],
                                'saving_amount':tot_d.total_saving,
                                'received_by':"Upload Prescription"
                                })
                            parent.save()
                            frappe.db.commit()
                        index = len(acd_list)
                        acd_list.insert(index,j["product_id"])
            cart_save = frappe.get_doc('Active Cart',getting_doc[0]['name'])
            cart_save.applied_coupon_code = ""
            cart_save.discounted_amount = 0
            cart_save.save()
# @frappe.whitelist()
# def upload_prescription_post(customer_id,prescription_details,prescription=[]):
#     new_doc=frappe.new_doc("Upload Prescription")
#     new_doc.customer_id = customer_id
#     # new_doc.image = image
#     new_doc.prescription_details = prescription_details 
#     prescri = json.loads(prescription)
#     for i in prescri:
#         new_child = frappe.new_doc("Refill Order Child Table")
#         new_child.update({"image":i["image"]})
#         new_doc.append("prescription",new_child)
#     new_doc.insert()
#     frappe.db.commit()
#     return new_doc

@frappe.whitelist()
def upload_get_list(customer_id):
    new_doc = frappe.get_list('Upload Prescription',filters={'customer_id':customer_id},fields=['image','docstatus','customer_id','creation'],order_by='creation desc')
    return new_doc

@frappe.whitelist()
def get_dashboard_details(customer_id):
    child_customer_id = ""
    if customer_id and str(customer_id).upper().startswith('CHILD-'):
        child_customer_id = customer_id
        customer_id = frappe.db.get_value('Child Customer', customer_id, 'parent_customer_id') or customer_id
    elif "CUST" not in str(customer_id):
        print("customer_id", customer_id)
        customer_id = frappe.db.get_value("Customer", {"mobile_number": customer_id}, ['name'])
        if not customer_id:
            print("no customer found")
            return 0
        print("new customer_id", customer_id)

    item_count = {}

    if child_customer_id:
        get_active = frappe.get_all('Active Cart', filters={'customer_id': customer_id, 'child_customer_id': child_customer_id}, fields=['name'])
    else:
        get_active = frappe.db.sql("""SELECT name FROM `tabActive Cart` WHERE customer_id = %s AND (child_customer_id = '' OR child_customer_id IS NULL)""", customer_id, as_dict=True)

    if not get_active:
        print("no active cart")
        return 0

    from sindhiapp.stock_utils import drop_invisible_items
    get_item = drop_invisible_items(frappe.get_list('Active Cart Item', filters={'parent': get_active[0]['name']}, fields=['*']))
    items = len(get_item)
    item_count['items'] = items
    return item_count

@frappe.whitelist()
def reorder_api(customer_id,order_id):
    from sindhiapp.stock_utils import drop_invisible_items
    order_list = frappe.get_list('Order',filters={'name':order_id},fields={"*"})
    if len(order_list) != 0:
        print("0")
        get_doc_order = frappe.get_doc('Order',order_id)
        get_child_order = frappe.get_list('Order Item',filters={'parent':get_doc_order.name},fields={"*"})
        getting_doc = frappe.get_list('Active Cart',filters={'customer_id':customer_id},fields={"*"})
        if len(getting_doc) != 0:
            print("1")
            cart_check = frappe.get_list('Active Cart Item',filters={'parent':getting_doc[0]['name']},fields={"product_id"})
            if get_doc_order.customer_id == getting_doc[0]['customer_id']:
                print("2")
                order_item = drop_invisible_items(frappe.get_list('Order Item',filters={'parent':order_id},fields={"*"}))
                ac_list = []
                active_item = frappe.get_list('Active Cart Item',filters={'parent':getting_doc[0]['name']},fields={"*"})
                for itemsss in active_item:
                    acproduct = itemsss['product_id']
                    ac_list.append(acproduct)
                    acd_list = ac_list
                if(len(cart_check) == 0):
                    print("3")
                    new_document = frappe.get_doc("Active Cart",getting_doc[0]['name'])
                    itemm = drop_invisible_items(frappe.get_list('Order Item',filters={'parent':order_id},fields={"*"}))
                    for i in itemm:
                        product = i["product_id"]
                        quantity = i["product_quantity"]
                        namee = i["product_name"]
                        mrp = i["product_mrp"]
                        sale_price = i["product_sale_price"]
                        image = i["product_image"]
                        child = frappe.new_doc("Active Cart Item")
                        child.update({"product_id" : product ,"product_quantity": quantity,"product_image":image,"product_sale_price":sale_price,"product_mrp":mrp,"product_name":namee })
                        new_document.append("item",child)
                    new_document.save() 
                elif(len(cart_check) != 0):
                    print("4---")
                    for j in order_item:
                        for k in active_item:
                            child = frappe.get_doc("Active Cart Item",k.name)
                            product = child.product_id
                            if(j["product_id"] == k["product_id"]):
                                print("5")
                                child.product_quantity =j["product_quantity"]
                                child.save()                       
                        if(j["product_id"] not in acd_list): 
                            print("6")                         
                            parent = frappe.get_doc('Active Cart',getting_doc[0]['name'] )
                            parent.append("item", {
                            'product_id': j["product_id"],
                            'product_quantity':j["product_quantity"],
                            'product_name':j["product_name"],
                            'product_mrp':j["product_mrp"],
                            'product_sale_price':j["product_sale_price"],
                            'product_image':j["product_image"],
                            })
                            parent.save()
                            frappe.db.commit()
                        index = len(acd_list)
                        acd_list.insert(index,j["product_id"])                
                return "Success"
            elif len(getting_doc) == 0:
                print("7")
                return "No Cart Found"  
    elif len(order_list) == 0: 
        print("8")
        return "No Order Found"

def product_api(doc,method):
    act_cart = frappe.get_doc("Active Cart",doc.name)
    act_item = frappe.get_list("Active Cart Item",filters={"parent":act_cart.name},fields={"*"})
    product_list = frappe.get_list("Product Master",order_by='out_of_stock asc, modified desc',filters={'invisible':0,'is_deleted':0},fields={"*"})
    for i in act_item:
        for j in product_list:
            if i.product_id == j.product_id:
                child = frappe.get_doc("Product Master", j.name)
                act_child = frappe.get_doc("Active Cart Item",i.name)
                act_child.product_mrp = child.mrp_price
                act_child.product_sale_price = child.sale_price
                act_child.saving_amount = child.total_saving
                act_child.product_image = child.image
                act_child.product_p_c = child.parent_category_name
                act_child.save()
    act_cart.save(ignore_permissions=True)

# @frappe.whitelist()
def refill_order():
    refill = frappe.get_list("Refill Schedule Order",fields={"*"})
    for i in refill:
        orders = frappe.get_list("Order",filters={"refill_schedule":i.name},fields={"order_date"})   
        if len(orders) != 0:
            a = orders[0]['order_date']
            refill_doc = frappe.get_doc("Refill Schedule Order",i.name)
            if refill_doc.enable == 1 and refill_doc.workflow_state == "Approved":
                if refill_doc.frequency == "Weekly":
                    weekly = (a + timedelta(days=7))  - timedelta(days=2)
                    if weekly == date.today():
                        re_get_doc = frappe.get_doc("Refill Schedule Order",i.name)
                        or_new_doc = frappe.new_doc("Order")
                        or_new_doc.customer_id = re_get_doc.customer_id
                        or_new_doc.customer_mob_no = re_get_doc.mobile_no
                        # Sync contact_number from Customer
                        contact_num = frappe.db.get_value("Customer", re_get_doc.customer_id, "contact_number")
                        if contact_num:
                            or_new_doc.contact_number = contact_num
                        or_new_doc.address = re_get_doc.address
                        or_new_doc.refill_schedule = re_get_doc.name
                        or_new_doc.payment_mode = re_get_doc.payment_mode
                        or_new_doc.order_type = "Refill Order"
                        or_new_doc.order_date = date.today()
                        re_item_doc = frappe.get_list("Active Cart Item",filters={"parent":i.name},fields={"*"})
                        for k in re_item_doc:
                            new_child = frappe.new_doc("Order Item")
                            new_child.update({ "product_id" : k["product_id"] ,"product_quantity": k["product_quantity"],"product_image":k["product_image"],"product_sale_price":k["product_sale_price"],"product_mrp":k["product_mrp"],"product_name":k["product_name"]})
                            or_new_doc.append("item",new_child)
                        or_new_doc.insert()
                        frappe.db.commit()
                if refill_doc.frequency == "Fortnight":
                    weekly = (a + timedelta(days=14)) - timedelta(days=2)
                    if weekly == date.today():
                        re_get_doc = frappe.get_doc("Refill Schedule Order",i.name)
                        or_new_doc = frappe.new_doc("Order")
                        or_new_doc.customer_id = re_get_doc.customer_id
                        or_new_doc.customer_mob_no = re_get_doc.mobile_no
                        # Sync contact_number from Customer
                        contact_num = frappe.db.get_value("Customer", re_get_doc.customer_id, "contact_number")
                        if contact_num:
                            or_new_doc.contact_number = contact_num
                        or_new_doc.address = re_get_doc.address
                        or_new_doc.refill_schedule = re_get_doc.name
                        or_new_doc.payment_mode = re_get_doc.payment_mode
                        or_new_doc.order_type = "Refill Order"
                        or_new_doc.order_date = date.today()
                        re_item_doc = frappe.get_list("Active Cart Item",filters={"parent":i.name},fields={"*"})
                        for k in re_item_doc:
                            new_child = frappe.new_doc("Order Item")
                            new_child.update({ "product_id" : k["product_id"] ,"product_quantity": k["product_quantity"],"product_image":k["product_image"],"product_sale_price":k["product_sale_price"],"product_mrp":k["product_mrp"],"product_name":k["product_name"]})
                            or_new_doc.append("item",new_child)
                        or_new_doc.insert()
                        frappe.db.commit()
                if refill_doc.frequency == "Monthly":
                    weekly = (a + timedelta(days=30)) - timedelta(days=2)
                    if weekly == date.today():
                        re_get_doc = frappe.get_doc("Refill Schedule Order",i.name)
                        or_new_doc = frappe.new_doc("Order")
                        or_new_doc.customer_id = re_get_doc.customer_id
                        or_new_doc.customer_mob_no = re_get_doc.mobile_no
                        # Sync contact_number from Customer
                        contact_num = frappe.db.get_value("Customer", re_get_doc.customer_id, "contact_number")
                        if contact_num:
                            or_new_doc.contact_number = contact_num
                        or_new_doc.address = re_get_doc.address
                        or_new_doc.refill_schedule = re_get_doc.name
                        or_new_doc.payment_mode = re_get_doc.payment_mode
                        or_new_doc.order_type = "Refill Order"
                        or_new_doc.order_date = date.today()
                        re_item_doc = frappe.get_list("Active Cart Item",filters={"parent":i.name},fields={"*"})
                        for k in re_item_doc:
                            new_child = frappe.new_doc("Order Item")
                            new_child.update({ "product_id" : k["product_id"] ,"product_quantity": k["product_quantity"],"product_image":k["product_image"],"product_sale_price":k["product_sale_price"],"product_mrp":k["product_mrp"],"product_name":k["product_name"]})
                            or_new_doc.append("item",new_child)
                        or_new_doc.insert()
                        frappe.db.commit()
        elif len(orders) == 0:
            refill_doc = frappe.get_doc("Refill Schedule Order",i.name)
            if refill_doc.enable == 1 and refill_doc.workflow_state == "Approved":
                if refill_doc.frequency == "Weekly":
                    weekly = (refill_doc.start_date + timedelta(days=7)) - timedelta(days=2)
                    if weekly == date.today():
                        re_get_doc = frappe.get_doc("Refill Schedule Order",i.name)
                        or_new_doc = frappe.new_doc("Order")
                        or_new_doc.customer_id = re_get_doc.customer_id
                        or_new_doc.customer_mob_no = re_get_doc.mobile_no
                        # Sync contact_number from Customer
                        contact_num = frappe.db.get_value("Customer", re_get_doc.customer_id, "contact_number")
                        if contact_num:
                            or_new_doc.contact_number = contact_num
                        or_new_doc.address = re_get_doc.address
                        or_new_doc.refill_schedule = re_get_doc.name
                        or_new_doc.payment_mode = re_get_doc.payment_mode
                        or_new_doc.order_type = "Refill Order"
                        or_new_doc.order_date = date.today()
                        re_item_doc = frappe.get_list("Active Cart Item",filters={"parent":i.name},fields={"*"})
                        for k in re_item_doc:
                            new_child = frappe.new_doc("Order Item")
                            new_child.update({ "product_id" : k["product_id"] ,"product_quantity": k["product_quantity"],"product_image":k["product_image"],"product_sale_price":k["product_sale_price"],"product_mrp":k["product_mrp"],"product_name":k["product_name"]})
                            or_new_doc.append("item",new_child)
                        or_new_doc.insert()
                        frappe.db.commit()
                if refill_doc.frequency == "Fortnight":
                    weekly = (refill_doc.start_date + timedelta(days=14)) - timedelta(days=2)
                    if weekly == date.today():
                        re_get_doc = frappe.get_doc("Refill Schedule Order",i.name)
                        or_new_doc = frappe.new_doc("Order")
                        or_new_doc.customer_id = re_get_doc.customer_id
                        or_new_doc.customer_mob_no = re_get_doc.mobile_no
                        # Sync contact_number from Customer
                        contact_num = frappe.db.get_value("Customer", re_get_doc.customer_id, "contact_number")
                        if contact_num:
                            or_new_doc.contact_number = contact_num
                        or_new_doc.address = re_get_doc.address
                        or_new_doc.refill_schedule = re_get_doc.name
                        or_new_doc.payment_mode = re_get_doc.payment_mode
                        or_new_doc.order_type = "Refill Order"
                        or_new_doc.order_date = date.today()
                        re_item_doc = frappe.get_list("Active Cart Item",filters={"parent":i.name},fields={"*"})
                        for k in re_item_doc:
                            new_child = frappe.new_doc("Order Item")
                            new_child.update({ "product_id" : k["product_id"] ,"product_quantity": k["product_quantity"],"product_image":k["product_image"],"product_sale_price":k["product_sale_price"],"product_mrp":k["product_mrp"],"product_name":k["product_name"]})
                            or_new_doc.append("item",new_child)
                        or_new_doc.insert()
                        frappe.db.commit()
                if refill_doc.frequency == "Monthly":
                    weekly = (refill_doc.start_date + timedelta(days=30)) - timedelta(days=2)
                    if weekly == date.today():
                        re_get_doc = frappe.get_doc("Refill Schedule Order",i.name)
                        or_new_doc = frappe.new_doc("Order")
                        or_new_doc.customer_id = re_get_doc.customer_id
                        or_new_doc.customer_mob_no = re_get_doc.mobile_no
                        # Sync contact_number from Customer
                        contact_num = frappe.db.get_value("Customer", re_get_doc.customer_id, "contact_number")
                        if contact_num:
                            or_new_doc.contact_number = contact_num
                        or_new_doc.address = re_get_doc.address
                        or_new_doc.refill_schedule = re_get_doc.name
                        or_new_doc.payment_mode = re_get_doc.payment_mode
                        or_new_doc.order_type = "Refill Order"
                        or_new_doc.order_date = date.today()
                        re_item_doc = frappe.get_list("Active Cart Item",filters={"parent":i.name},fields={"*"})
                        for k in re_item_doc:
                            new_child = frappe.new_doc("Order Item")
                            new_child.update({ "product_id" : k["product_id"] ,"product_quantity": k["product_quantity"],"product_image":k["product_image"],"product_sale_price":k["product_sale_price"],"product_mrp":k["product_mrp"],"product_name":k["product_name"]})
                            or_new_doc.append("item",new_child)
                        or_new_doc.insert()
                        frappe.db.commit()

 

# new_logic
# def active_cart_amounts(doc,method):
#     act_item = frappe.get_list('Active Cart Item',filters={'parent':doc.name},fields=["*"]) 
#     cart = frappe.get_doc("Active Cart",doc.name)
#     total_p = cart.total_amount_payable
#     total_mrp = 0
#     total_mrp_show = 0
#     sale_price = 0
#     tot_sav = 0
#     delivery_c = 0
#     for i in act_item:
#         multiply = float(i.product_sale_price) * float(i.product_quantity)
#         multiply_mrp = float(i.product_mrp) * float(i.product_quantity)
#         total_mrp += multiply
#         total_mrp_show +=multiply_mrp
        
#         sale_price = float(i.product_mrp) - float(i.product_sale_price)
#         tot_sav += sale_price * float(i.product_quantity)
#     delivery_c = 0
#     def_add = frappe.get_list('Customer',filters={'name':doc.customer_id},fields=["default_address"])
#     if len(def_add) != 0:
#         addres = frappe.get_list('Address',filters={'name':def_add[0].default_address},fields=["state","city","pincode"])
#         if len(addres) != 0 and addres[0].state != None and addres[0].state != "":
#             state = frappe.get_list('State',filters={'state_name':addres[0].state},fields=["delivery_charge"])
#             print("pincodeeeeeeeeeeeee",addres[0].pincode)
#             if addres[0].pincode == "251002"  or addres[0].pincode == "251001":
#                 if total_mrp == 0 :        
#                     delivery_c = 0    
#                 elif total_mrp < 199 :        
#                     delivery_c = 30
#                 elif total_mrp > 199 :
#                     delivery_c = 0
#             elif addres[0].pincode != "251002" and addres[0].pincode != "251001" and len(state) != 0 and state[0].delivery_charge != 0:
#                 if total_mrp == 0 :        
#                     delivery_c = 0    
#                 elif total_mrp < 1999 :        
#                     delivery_c = state[0].delivery_charge
#                 elif total_mrp > 1999 :
#                     delivery_c = 0
#         else:
#             if total_mrp == 0 :        
#                 delivery_c = 0    
#             elif total_mrp < 199:        
#                 delivery_c = 30
#             elif total_mrp > 199:
#                 delivery_c = 0
#     else:
#             if total_mrp == 0 :        
#                 delivery_c = 0    
#             elif total_mrp < 199:        
#                 delivery_c = 30
#             elif total_mrp > 199:
#                 delivery_c = 0

#     charge = 0
#     #  and addres[0].pincode == "251002"  or addres[0].pincode == "251001"
#     if doc.urgent_delivery == 1:
#         charge =  delivery_c + 30
#     else:
#         charge =  delivery_c
#     delivery_c = charge


#     # if  doc.applied_coupon_code == None:
#     if doc.applied_coupon_code ==None or doc.applied_coupon_code == "":
#         print("callllllll ifffffff")
#         cart.delivery_charges = round(delivery_c)
#         to_amt_pay = float(total_mrp + delivery_c )
#         cart.total_mrp = round(total_mrp_show)
#         cart.total_amount_payable = round(to_amt_pay)
#         cart.total_saving = round(tot_sav)
#         cart.discounted__amount = round(tot_sav)
#         cart.call_done = 0
#         if doc.total_amount_payable != round(to_amt_pay) :
#             # cart.total_amount_payable = to_amt_pay
#             # cart.total_amount_payable = to_amt_pay
#             cart.save()
#     elif doc.applied_coupon_code != None or doc.applied_coupon_code != "":
#         print("calllll elseeeeee")
#         total_mrp_it = 0
#         total_mrp_show_it = 0
#         sale_price_it = 0
#         tot_sav_it = 0
#         tot_sav_it_med = 0
#         total_mrp_it_med = 0
#         total_mrp_show_it_med = 0
#         coupon = frappe.get_doc("Coupon Code",cart.applied_coupon_code)
#         if coupon.is_secret == 1:
#             for it in act_item:
#                 prod = frappe.get_doc('Product Master',it.product_id)
#                 # if prod.parent_category_name == "Medicine" and coupon.amount_or_percentage >= prod.sales_percentage and prod.coupon_code == 1:
#                 if prod.parent_category_name == "Medicine" and prod.coupon_code == 1 and 15 >= int(prod.sales_percentage):
#                     multiply_it = float(it.product_sale_price) * float(it.product_quantity)
#                     multiply_mrp_it = float(it.product_mrp) * float(it.product_quantity)
#                     total_mrp_it_med += multiply_it
#                     total_mrp_show_it_med += multiply_mrp_it
                    
#                     sale_price_it_med = float(it.product_mrp) - float(it.product_sale_price)
#                     tot_sav_it_med += sale_price_it_med * float(it.product_quantity)
#                 else:
#                     multiply_it = float(it.product_sale_price) * float(it.product_quantity)
#                     multiply_mrp_it = float(it.product_mrp) * float(it.product_quantity)
#                     total_mrp_it += multiply_it
#                     total_mrp_show_it += multiply_mrp_it
                    
#                     sale_price_it = float(it.product_mrp) - float(it.product_sale_price)
#                     tot_sav_it += sale_price_it * float(it.product_quantity)
#             if coupon.offer_type == "Percentage":
#                 cart = frappe.get_doc("Active Cart",doc.name)
#                 cart.delivery_charges = delivery_c
#                 cart.total_mrp = round(total_mrp_show)
#                 cart.total_saving = round(tot_sav)
                
                
#                 # amt = total_mrp_show - tot_sav
#                 # to_amt_pay = amt + delivery_c
#                 # percent = 0
#                 # if coupon.discount_of == "SALES PRICE":
#                 #     print(coupon.discount_of,"diiiiiiisssss111111111")
#                 #     print("saless priceee")
#                 #     percent = total_mrp_it_med * coupon.amount_or_percentage / 100
#                 # elif coupon.discount_of == "MRP PRICE":
#                 #     print(coupon.discount_of,"diiiiiiisssss222222")
#                 #     print("mrp priceee")
#                 #     percent = total_mrp_show_it_med * coupon.amount_or_percentage / 100
                
#                 # total_a = to_amt_pay - percent
#                 # if cart.discounted__amount != round(tot_sav + percent) :
#                 #     # cart.total_amount_payable != round(to_amt_pay) and
#                 #     cart.discounted__amount = round(tot_sav + percent)
#                 #     cart.total_amount_payable = round(total_a)
#                 #     cart.save()

                
#                 percent = 0
#                 if coupon.discount_of == "SALES PRICE":
#                     print(coupon.discount_of,"diiiiiiisssss111111111")
#                     print("saless priceee")
#                     amt = total_mrp_show - tot_sav
#                     to_amt_pay = amt + delivery_c
#                     percent = total_mrp_it_med * coupon.amount_or_percentage / 100
#                     total_a = to_amt_pay - percent
#                     if cart.discounted__amount != round(tot_sav + percent) :
#                         # cart.total_amount_payable != round(to_amt_pay) and
#                         cart.discounted__amount = round(tot_sav + percent)
#                         cart.total_amount_payable = round(total_a)
#                         cart.call_done = 0
#                         cart.save()
                    
#                 elif coupon.discount_of == "MRP PRICE":
#                     print(coupon.discount_of,"diiiiiiisssss222222")
#                     print("mrp priceee")
#                     amt = total_mrp_show_it_med + total_mrp_it
#                     to_amt_pay = amt + delivery_c
#                     percent = total_mrp_show_it_med * coupon.amount_or_percentage / 100               
#                     total_a = to_amt_pay - percent 
#                     if cart.discounted__amount != round(percent + tot_sav_it) :
#                         # cart.total_amount_payable != round(to_amt_pay) and
#                         cart.discounted__amount = round(percent + tot_sav_it)
#                         cart.total_amount_payable = round(total_a)
#                         cart.call_done = 0
#                         cart.save()
            
#         if coupon.coupon_applied_for == "Medicine" and coupon.is_secret != 1:
#             for it in act_item:
#                 prod = frappe.get_doc('Product Master',it.product_id)
#                 # if prod.parent_category_name == "Medicine" and prod.todays_deals == 0 and prod.hot_selling == 0:
#                 # if prod.parent_category_name == "Medicine" and coupon.amount_or_percentage >= prod.sales_percentage and prod.coupon_code == 1:
#                 if prod.parent_category_name == "Medicine" and prod.coupon_code == 1 and 15 >= int(prod.sales_percentage):
#                     multiply_it = float(it.product_sale_price) * float(it.product_quantity)
#                     multiply_mrp_it = float(it.product_mrp) * float(it.product_quantity)
#                     total_mrp_it_med += multiply_it
#                     total_mrp_show_it_med += multiply_mrp_it
                    
#                     sale_price_it_med = float(it.product_mrp) - float(it.product_sale_price)
#                     tot_sav_it_med += sale_price_it_med * float(it.product_quantity)
#                 else:
#                     multiply_it = float(it.product_sale_price) * float(it.product_quantity)
#                     multiply_mrp_it = float(it.product_mrp) * float(it.product_quantity)
#                     total_mrp_it += multiply_it
#                     total_mrp_show_it += multiply_mrp_it
                    
#                     sale_price_it = float(it.product_mrp) - float(it.product_sale_price)
#                     tot_sav_it += sale_price_it * float(it.product_quantity)

#             cart = frappe.get_doc("Active Cart",doc.name)
#             cart.delivery_charges = round(delivery_c)
#             cart.total_mrp = round(total_mrp_show)
#             cart.total_saving = round(tot_sav)
#             # coupon = frappe.get_doc("Coupon Code",cart.applied_coupon_code)
#             if coupon.offer_type == "Amount":
#                 amt = 0
                
#                 if coupon.discount_of == "MRP PRICE":
#                     tot_am = total_mrp_show_it_med + total_mrp_show_it
#                     amt = tot_am - coupon.amount_or_percentage
                    
#                 elif coupon.discount_of == "SALES PRICE":
#                     tot_am = total_mrp_it_med + total_mrp_it
#                     amt =  tot_am - coupon.amount_or_percentage 
                     
#                 to_amt_pay = amt + delivery_c - tot_sav_it
#                 if cart.total_amount_payable != round(to_amt_pay) :
#                     cart.total_amount_payable = round(to_amt_pay)
#                     cart.discounted__amount = coupon.amount_or_percentage + round(tot_sav_it)
#                     cart.call_done = 0
#                     cart.save()
#             elif coupon.offer_type == "Percentage":
#                 cart = frappe.get_doc("Active Cart",doc.name)
#                 cart.delivery_charges = delivery_c
#                 cart.total_mrp = round(total_mrp_show)
#                 cart.total_saving = round(tot_sav)
#                 percent = 0
#                 tot_am = 0
#                 if coupon.discount_of == "MRP PRICE":
#                     percent = total_mrp_show_it_med * coupon.amount_or_percentage / 100
#                     tot_am = total_mrp_show_it_med + total_mrp_show_it
#                 elif coupon.discount_of == "SALES PRICE":
#                     percent = total_mrp_it_med * coupon.amount_or_percentage / 100
#                     tot_am = total_mrp_it_med + total_mrp_it
#                 cart.discounted__amount = round(percent + tot_sav_it)
#                 amt = tot_am - percent - tot_sav_it
#                 to_amt_pay = amt + delivery_c
#                 if cart.total_amount_payable != round(to_amt_pay) :
#                     cart.total_amount_payable = round(to_amt_pay)
#                     cart.call_done = 0
#                     cart.save()
#         elif coupon.coupon_applied_for == "All Products" and coupon.is_secret != 1:
#             multiply_all = 0
#             multiply_mrp_all = 0
#             total_mrp_all = 0
#             total_mrp_show_all = 0
#             for i in act_item:
#                 prod = frappe.get_doc('Product Master',i.product_id)
#                 # if prod.parent_category_name == "Medicine" and prod.todays_deals == 0 and prod.hot_selling == 0:
#                 # if coupon.amount_or_percentage >= prod.sales_percentage and prod.coupon_code == 1:
#                 if prod.coupon_code == 1 and 15 >= int(prod.sales_percentage):
#                     multiply_all = float(i.product_sale_price) * float(i.product_quantity)
#                     multiply_mrp_all = float(i.product_mrp) * float(i.product_quantity)
#                     total_mrp_all += multiply_all
#                     total_mrp_show_all +=multiply_mrp_all
#             cart = frappe.get_doc("Active Cart",doc.name)
#             cart.delivery_charges = round(delivery_c)
#             cart.total_mrp = round(total_mrp_show)
#             cart.total_saving = round(tot_sav)
#             # coupon = frappe.get_doc("Coupon Code",cart.applied_coupon_code)
#             if coupon.offer_type == "Amount":
#                 amt = 0
#                 if coupon.discount_of == "MRP PRICE":
#                     amt = total_mrp_show_all - coupon.amount_or_percentage - tot_sav_it
#                 elif coupon.discount_of == "SALES PRICE":
#                     amt = total_mrp_all - coupon.amount_or_percentage - tot_sav_it
#                 # amt = total_mrp_show - coupon.amount_or_percentage - tot_sav
#                 to_amt_pay = amt + delivery_c 
#                 if cart.total_amount_payable != round(to_amt_pay) :
#                     cart.total_amount_payable = round(to_amt_pay)
#                     cart.discounted__amount = round(coupon.amount_or_percentage + tot_sav)
#                     cart.call_done = 0
#                     cart.save()
#             elif coupon.offer_type == "Percentage":
#                 cart = frappe.get_doc("Active Cart",doc.name)
#                 cart.delivery_charges = delivery_c
#                 cart.total_mrp = round(total_mrp_show)
#                 cart.total_saving = round(tot_sav)
#                 percent = 0
#                 if coupon.discount_of == "MRP PRICE":
#                     percent = total_mrp_show_all * coupon.amount_or_percentage / 100
#                 elif coupon.discount_of == "SALES PRICE":
#                     percent = total_mrp_all * coupon.amount_or_percentage / 100
#                 cart.discounted__amount = round(percent + tot_sav)
#                 amt = total_mrp_show - percent - tot_sav
#                 to_amt_pay = amt + delivery_c
#                 if cart.total_amount_payable != round(to_amt_pay):
#                     cart.total_amount_payable = round(to_amt_pay)
#                     cart.call_done = 0
#                     cart.save()
def test_active_cart():
    doc = frappe.get_doc("Active Cart","ACart1234")
    doc.delivery_charges = 10
    doc.save()
    # active_cart_amounts(doc,"update")

def _coupon_discount(coupon, elig_mrp, elig_sale):
    # Discount is computed on eligible lines' sale price or MRP, as set in coupon.discount_of
    # (empty -> SALES PRICE), and always capped by maximum_discount.
    basis = elig_mrp if coupon.discount_of == "MRP PRICE" else elig_sale
    if coupon.offer_type == "Percentage":
        disc = basis * coupon.amount_or_percentage / 100
    else:
        disc = min(coupon.amount_or_percentage, basis)
    if coupon.maximum_discount and disc > coupon.maximum_discount:
        disc = coupon.maximum_discount
    return disc

def _apply_coupon_pricing(cart, total_mrp_show, tot_sav, elig_sav, coupon_disc, delivery_c, coins_available, discount_of="SALES PRICE"):
    # MRP PRICE: eligible lines are priced at MRP - coupon discount (their product discount is dropped).
    # SALES PRICE: every line keeps its product discount and the coupon comes off the sale price.
    # Other lines stay at sale price. Delivery and wallet are applied on top as usual.
    kept_sav = tot_sav - elig_sav if discount_of == "MRP PRICE" else tot_sav
    before_wallet = round(total_mrp_show - kept_sav - coupon_disc + delivery_c)
    discounted = round(kept_sav + coupon_disc)
    if before_wallet - coins_available > 0:
        payable = before_wallet - coins_available
    else:
        payable = 0
    db_disc, db_pay, db_del = frappe.db.get_value("Active Cart", cart.name, ["discounted__amount", "total_amount_payable", "delivery_charges"])
    if float(db_disc or 0) != discounted or float(db_pay or 0) != payable or float(db_del or 0) != round(delivery_c):
        cart.discounted__amount = discounted
        if payable == 0:
            cart.maa_coins = before_wallet
        cart.total_amount_payable = payable
        cart.call_done = 0
        cart.save()

def active_cart_amounts(doc,method):
    frappe.logger().info(f"Admin Change Check  : {doc}{method}")
    act_item = frappe.get_list('Active Cart Item',filters={'parent':doc.name},fields=["*"])
    # Out-of-stock items stay in the cart but are excluded from every amount below
    from sindhiapp.stock_utils import split_cart_items
    act_item, _oos_items = split_cart_items(act_item)
    cart = frappe.get_doc("Active Cart",doc.name)
    total_p = cart.total_amount_payable
    total_mrp = 0
    total_mrp_show = 0
    sale_price = 0
    tot_sav = 0
    delivery_c = 0
    coins_available = 0
    if(doc.use_maa_coins == 1):
        wallet_coins = frappe.get_all("MAA Coins Wallet",filters={"customer":doc.customer_id},fields=["*"])
        if(len(wallet_coins) > 0):
            wallet = wallet_coins[0]
            coins_available = wallet.coins
            cart.maa_coins = coins_available
            print(wallet)
    for i in act_item:
        multiply = float(i.product_sale_price) * float(i.product_quantity)
        multiply_mrp = float(i.product_mrp) * float(i.product_quantity)
        total_mrp += multiply
        total_mrp_show +=multiply_mrp
        
        sale_price = float(i.product_mrp) - float(i.product_sale_price)
        tot_sav += sale_price * float(i.product_quantity)
    delivery_c = 0
    def_add = frappe.get_list('Customer',filters={'name':doc.customer_id},fields=["default_address"])
    frappe.logger().info(f"Step1 : {def_add}")
    selected_address = cart.address or (def_add[0]['default_address'] if len(def_add) != 0 else "")
    if cart.slot_data:
        try:
            slot_data = json.loads(cart.slot_data)
            # Detect which index key is used (standard, today, tomorrow, urgent)
            slot_key = next(iter(slot_data), None)  # e.g. "standard" / "tomorrow"
            slot_info = slot_data.get(slot_key, {})
            delivery_charge = slot_info.get("delivery_charge", 0)
            title = slot_info.get("title", "")
            pincode = slot_info.get("pincode", "")
            standard = slot_info.get("standard", False)
            
            # Default standard charge
            standard_charge = 0

            if standard:                
                # Get Pincode Master Doc
                pincode_doc = frappe.db.get_value(
                    "Pincode Master",
                    {"pincode": pincode, "enable": 1},
                    ["name", "urgent_delivery_available", "delivery_charge","handling_charge","low_cart_charge"],
                    as_dict=True
                )
                # If not found, fallback to default pincode
                if not pincode_doc:
                    pincode_doc_common = frappe.db.get_value(
                        "Pincode Master",
                        {"pincode": "000000", "enable": 1},
                        ["name", "urgent_delivery_available", "delivery_charge","handling_charge","low_cart_charge"],
                        as_dict=True
                    )
                    if pincode_doc_common:
                        standard_charge = pincode_doc_common.get("delivery_charge", 0)
                else :
                    standard_charge = pincode_doc.get("delivery_charge", 0)

                # Update slot_data to always have correct standard charge
                slot_data = {
                    "standard": {
                        "title": "Standard Delivery",
                        "delivery_charge": standard_charge,
                        "pincode": pincode,
                        "standard": True
                    }
                }
                if total_mrp == 0 :        
                    delivery_c = 0    
                elif total_mrp < 1999 :        
                    delivery_c = standard_charge
                elif total_mrp > 1999 :
                    delivery_c = 0
            else :
                # Self pickup — use static delivery charge as-is, no backend override
                if slot_key == "self_pickup":
                    delivery_c = delivery_charge

                # For today, tomorrow, urgent — keep as is but normalize
                elif slot_key in ["today", "tomorrow", "urgent"]:
                    slot_data = {
                        slot_key: {
                            "title": title,
                            "delivery_charge": delivery_charge,
                            "pincode": pincode,
                            "standard": False
                        }
                    }
                else:
                    # If unknown key, fallback safely
                    slot_data = {
                        "custom": {
                            "title": title,
                            "delivery_charge": delivery_charge,
                            "pincode": pincode,
                            "standard": False
                        }
                    }

                if slot_key != "self_pickup":
                    slot_key = next(iter(slot_data), None)
                    slot_info = slot_data.get(slot_key, {}) if slot_key else {}
                    delivery_charge = slot_info.get("delivery_charge", 0)
                    title = slot_info.get("title", "")
                    pincode = slot_info.get("pincode", "")
                    standard = slot_info.get("standard", False)
                    pincode_doc = frappe.db.get_value(
                            "Pincode Master",
                            {"pincode": pincode, "enable": 1},
                            ["name", "urgent_delivery_available", "delivery_charge","handling_charge","low_cart_charge"],
                            as_dict=True
                    )

                    if total_mrp_show - cart.discounted__amount == 0 :
                        delivery_c = 0
                    elif total_mrp_show - cart.discounted__amount < 199 :
                        delivery_c = delivery_charge + (pincode_doc.get("low_cart_charge")  if pincode_doc and pincode_doc.get("low_cart_charge") is not None else 0)
                    else :
                        delivery_c = delivery_charge


                    if slot_key == 'urgent' :
                        if total_mrp_show - cart.discounted__amount < 199 :
                            delivery_c = pincode_doc.get("delivery_charge")  if pincode_doc and pincode_doc.get("delivery_charge") is not None else 0
                            delivery_c = delivery_c + delivery_charge
                        elif total_mrp_show - cart.discounted__amount > 199 :
                            delivery_c = delivery_charge                        

            frappe.logger().info(
                f"  : {slot_key}, Title: {title}, Charge: {delivery_charge}, "
                f"Pincode: {pincode}, Standard: {standard}"
            )
        except Exception as e:
            frappe.log_error(message=str(e), title="Slot Data Parsing Error")
    else :
        if selected_address:
            addres = frappe.get_list('Address',filters={'name':selected_address},fields=["state","city","pincode"])
            if len(addres) != 0 and addres[0]['state'] != None and addres[0]['state'] != "":
                state = frappe.get_list('State',filters={'state_name':addres[0]['state']},fields=["delivery_charge"])
                print("pincodeeeeeeeeeeeee",addres[0]['pincode'])
                pincode_doc = frappe.db.get_value(
                    "Pincode Master",
                    {"pincode": str(addres[0]['pincode']), "enable": 1},
                    ["name", "urgent_delivery_available", "delivery_charge","handling_charge","low_cart_charge"],
                    as_dict=True
                )
                frappe.logger().info(f"Pincode pincode_doc : {pincode_doc}")
                if addres[0]['pincode'] == "251002"  or addres[0]['pincode'] == "251001" or addres[0]['pincode'] == "251003":
                    if total_mrp_show - cart.discounted__amount == 0 :
                        delivery_c = 0
                    elif total_mrp_show - cart.discounted__amount < 199 :
                        if pincode_doc:
                            delivery_c = (pincode_doc.get("delivery_charge")  if pincode_doc and pincode_doc.get("delivery_charge") is not None else 30)
                        else :
                            delivery_c = 30
                    elif total_mrp_show - cart.discounted__amount > 199 :
                        if pincode_doc:
                            handling_charge = pincode_doc.get("handling_charge")
                            if handling_charge is None or float(handling_charge or 0) == 0:
                                delivery_c = (pincode_doc.get("delivery_charge") if pincode_doc.get("delivery_charge") is not None else 0)
                            else:
                                delivery_c = handling_charge
                        else :
                            delivery_c = 0
                    print(total_mrp_show,cart.discounted__amount,total_mrp_show - cart.discounted__amount)
                    print(delivery_c)
                    print(total_p)
                elif addres[0]['pincode'] != "251002" and addres[0]['pincode'] != "251001" and addres[0]['pincode'] != "251003" and len(state) != 0 and state[0]['delivery_charge'] != 0:
                    print(total_mrp,total_mrp_show,cart.discounted__amount,total_mrp_show - cart.discounted__amount)
                    if total_mrp == 0 :
                        delivery_c = 0
                    elif total_mrp < 1999 :
                        delivery_c = state[0]['delivery_charge']
                    elif total_mrp > 1999 :
                        delivery_c = 0
            else:
                pincode_doc = frappe.db.get_value(
                    "Pincode Master",
                    {"pincode": str(251001), "enable": 1},
                    ["name", "urgent_delivery_available", "delivery_charge","handling_charge","low_cart_charge"],
                    as_dict=True
                )            
                if total_mrp_show - cart.discounted__amount == 0 :        
                    delivery_c = 0    
                elif total_mrp_show - cart.discounted__amount < 199:        
                    if pincode_doc:
                        delivery_c = (pincode_doc.get("delivery_charge")  if pincode_doc and pincode_doc.get("delivery_charge") is not None else 30)
                    else :
                        delivery_c = 30
                elif total_mrp_show - cart.discounted__amount > 199:
                    if pincode_doc:
                        handling_charge = pincode_doc.get("handling_charge")
                        if handling_charge is None or float(handling_charge or 0) == 0:
                            delivery_c = (pincode_doc.get("delivery_charge") if pincode_doc.get("delivery_charge") is not None else 0)
                        else:
                            delivery_c = handling_charge
                    else :
                        delivery_c = 0
        else:
                pincode_doc = frappe.db.get_value(
                    "Pincode Master",
                    {"pincode": str(251001), "enable": 1},
                    ["name", "urgent_delivery_available", "delivery_charge","handling_charge","low_cart_charge"],
                    as_dict=True
                )
                if total_mrp_show - cart.discounted__amount == 0 :        
                    delivery_c = 0    
                elif total_mrp_show - cart.discounted__amount < 199:        
                    if pincode_doc:
                        delivery_c = (pincode_doc.get("delivery_charge")  if pincode_doc and pincode_doc.get("delivery_charge") is not None else 30)
                    else :
                        delivery_c = 30
                elif total_mrp_show - cart.discounted__amount > 199:
                    if pincode_doc:
                        handling_charge = pincode_doc.get("handling_charge")
                        if handling_charge is None or float(handling_charge or 0) == 0:
                            delivery_c = (pincode_doc.get("delivery_charge") if pincode_doc.get("delivery_charge") is not None else 0)
                        else:
                            delivery_c = handling_charge
                    else :
                        delivery_c = 0

        charge = 0
        if doc.urgent_delivery == 1:
            charge =  delivery_c + get_urgent_delivery_charge()
        else:
            charge =  delivery_c
        delivery_c = charge

        print(delivery_c)
    # if  doc.applied_coupon_code == None:
    if doc.applied_coupon_code ==None or doc.applied_coupon_code == "":
        print("callllllll ifffffff")
        cart.delivery_charges = round(delivery_c)
        if(float(total_mrp + delivery_c ) - coins_available > 0):
            to_amt_pay = float(total_mrp + delivery_c ) - coins_available
        else:
            cart.maa_coins = float(total_mrp + delivery_c)
            to_amt_pay = 0
        cart.total_mrp = round(total_mrp_show)
        cart.total_amount_payable = round(to_amt_pay)
        cart.total_saving = round(tot_sav)
        cart.discounted__amount = round(tot_sav)
        cart.call_done = 0
        if doc.total_amount_payable != round(to_amt_pay) :
            # cart.total_amount_payable = to_amt_pay
            # cart.total_amount_payable = to_amt_pay
            cart.save()
    elif doc.applied_coupon_code != None or doc.applied_coupon_code != "":
        print("calllll elseeeeee")
        total_mrp_it = 0
        total_mrp_show_it = 0
        sale_price_it = 0
        tot_sav_it = 0
        tot_sav_it_med = 0
        total_mrp_it_med = 0
        total_mrp_show_it_med = 0
        coupon = frappe.get_doc("Coupon Code",cart.applied_coupon_code)
        if coupon.is_secret == 1:
            for it in act_item:
                prod = frappe.get_doc('Product Master',it.product_id)
                # if prod.parent_category_name == "Medicine" and coupon.amount_or_percentage >= prod.sales_percentage and prod.coupon_code == 1:
                if (prod.parent_category_name == "Medicine" or coupon.coupon_applied_for == "All Products") and prod.coupon_code == 1 and 15 >= int(prod.sales_percentage) and it['loose_medicine'] != 1:
                    multiply_it = float(it.product_sale_price) * float(it.product_quantity)
                    multiply_mrp_it = float(it.product_mrp) * float(it.product_quantity)
                    total_mrp_it_med += multiply_it
                    total_mrp_show_it_med += multiply_mrp_it
                    
                    sale_price_it_med = float(it.product_mrp) - float(it.product_sale_price)
                    tot_sav_it_med += sale_price_it_med * float(it.product_quantity)
                else:
                    multiply_it = float(it.product_sale_price) * float(it.product_quantity)
                    multiply_mrp_it = float(it.product_mrp) * float(it.product_quantity)
                    total_mrp_it += multiply_it
                    total_mrp_show_it += multiply_mrp_it
                    
                    sale_price_it = float(it.product_mrp) - float(it.product_sale_price)
                    tot_sav_it += sale_price_it * float(it.product_quantity)
            cart = frappe.get_doc("Active Cart",doc.name)
            cart.delivery_charges = delivery_c
            cart.total_mrp = round(total_mrp_show)
            cart.total_saving = round(tot_sav)
            coupon_amt = _coupon_discount(coupon, total_mrp_show_it_med, total_mrp_it_med)
            _apply_coupon_pricing(cart, total_mrp_show, tot_sav, tot_sav_it_med, coupon_amt, delivery_c, coins_available, coupon.discount_of)
            
        if coupon.coupon_applied_for == "Medicine" and coupon.is_secret != 1:
            for it in act_item:
                prod = frappe.get_doc('Product Master',it.product_id)
                # if prod.parent_category_name == "Medicine" and prod.todays_deals == 0 and prod.hot_selling == 0:
                # if prod.parent_category_name == "Medicine" and coupon.amount_or_percentage >= prod.sales_percentage and prod.coupon_code == 1:
                if prod.parent_category_name == "Medicine" and prod.coupon_code == 1 and 15 >= int(prod.sales_percentage) and it['loose_medicine'] != 1:
                    multiply_it = float(it.product_sale_price) * float(it.product_quantity)
                    multiply_mrp_it = float(it.product_mrp) * float(it.product_quantity)
                    total_mrp_it_med += multiply_it
                    total_mrp_show_it_med += multiply_mrp_it
                    
                    sale_price_it_med = float(it.product_mrp) - float(it.product_sale_price)
                    tot_sav_it_med += sale_price_it_med * float(it.product_quantity)
                else:
                    multiply_it = float(it.product_sale_price) * float(it.product_quantity)
                    multiply_mrp_it = float(it.product_mrp) * float(it.product_quantity)
                    total_mrp_it += multiply_it
                    total_mrp_show_it += multiply_mrp_it
                    
                    sale_price_it = float(it.product_mrp) - float(it.product_sale_price)
                    tot_sav_it += sale_price_it * float(it.product_quantity)

            cart = frappe.get_doc("Active Cart",doc.name)
            cart.delivery_charges = round(delivery_c)
            cart.total_mrp = round(total_mrp_show)
            cart.total_saving = round(tot_sav)
            # coupon = frappe.get_doc("Coupon Code",cart.applied_coupon_code)
            coupon_amt = _coupon_discount(coupon, total_mrp_show_it_med, total_mrp_it_med)
            _apply_coupon_pricing(cart, total_mrp_show, tot_sav, tot_sav_it_med, coupon_amt, delivery_c, coins_available, coupon.discount_of)
        elif coupon.coupon_applied_for == "All Products" and coupon.is_secret != 1:
            multiply_all = 0
            multiply_mrp_all = 0
            total_mrp_all = 0
            total_mrp_show_all = 0
            for i in act_item:
                prod = frappe.get_doc('Product Master',i.product_id)
                # if prod.parent_category_name == "Medicine" and prod.todays_deals == 0 and prod.hot_selling == 0:
                # if coupon.amount_or_percentage >= prod.sales_percentage and prod.coupon_code == 1:
                if prod.coupon_code == 1 and 15 >= int(prod.sales_percentage) and i['loose_medicine'] != 1:
                    multiply_all = float(i.product_sale_price) * float(i.product_quantity)
                    multiply_mrp_all = float(i.product_mrp) * float(i.product_quantity)
                    total_mrp_all += multiply_all
                    total_mrp_show_all +=multiply_mrp_all
            cart = frappe.get_doc("Active Cart",doc.name)
            cart.delivery_charges = round(delivery_c)
            cart.total_mrp = round(total_mrp_show)
            cart.total_saving = round(tot_sav)
            # coupon = frappe.get_doc("Coupon Code",cart.applied_coupon_code)
            coupon_amt = _coupon_discount(coupon, total_mrp_show_all, total_mrp_all)
            _apply_coupon_pricing(cart, total_mrp_show, tot_sav, total_mrp_show_all - total_mrp_all, coupon_amt, delivery_c, coins_available, coupon.discount_of)
        cart = frappe.get_doc("Active Cart",cart.name)
        print(cart.delivery_charges)
@frappe.whitelist()
def refill_order_list(customer_id,start,page_length):
    order_list = frappe.get_all('Order',filters={'customer_id':customer_id,'order_type':"Refill Order"},fields={'name','workflow_state','customer_id','payment_mode','order_date','total_amount_payable'},start=start,page_length=page_length)
    return order_list

@frappe.whitelist()
def refill_order_details(customer_id,order_id):
    order = frappe.get_list('Order',filters={'name':order_id,'order_type':"Refill Order"},fields={"name","workflow_state","address","total_amount_payable","order_date",'payment_mode'})
    all_data = {}
    all_data['order'] = 0
    all_data['items'] = 0
    if len(order)!= 0:
        item = frappe.get_list('Order Item',filters={'parent':order[0]['name']},fields={"*"})
        all_data['order']= order
        all_data['items']= item
        return all_data
    else:
        return "No Data Found"

@frappe.whitelist()
def refill_order_post_api(enable,customer_id,patients_name,frequency,patients_relation,start_date,payment,address,items=[],prescription=[],prescription_note=""):
    new_doc = frappe.new_doc("Refill Schedule Order")
    new_doc.enable = enable
    new_doc.customer_id = customer_id
    new_doc.patients_name = patients_name
    new_doc.frequency = frequency
    new_doc.start_date = start_date
    new_doc.patients_relation = patients_relation
    new_doc.payment_mode = payment
    add = frappe.get_doc('Address',address)
    new_doc.address = add.name
    new_doc.address_line1 = add.address_title
    new_doc.flat_no = add.flat_number
    new_doc.lane_no = add.lane_number
    new_doc.city = add.city
    new_doc.pin_code = add.pincode
    new_doc.state = add.state

    if(prescription_note != ""):
        new_doc.prescription_note = prescription_note

    date_type=datetime.strptime(new_doc.start_date,'%Y-%m-%d')    
    if new_doc.frequency == "Weekly":
        first_order = (date_type + timedelta(days=7)) - timedelta(days=2)
        new_doc.first_refill_order_date = first_order
    elif new_doc.frequency == "Fortnight":
        first_order = (date_type + timedelta(days=14)) - timedelta(days=2)
        new_doc.first_refill_order_date = first_order
    elif new_doc.frequency =="Monthly":
        first_order = (date_type + timedelta(days=30)) - timedelta(days=2)
        new_doc.first_refill_order_date = first_order
    item = json.loads(items) 
    for k in item:
        new_child = frappe.new_doc("Active Cart Item")
        new_child.update({ "product_id" : k["product_id"],"product_quantity": k["product_quantity"]})
        new_doc.append("product_item",new_child)   

    prescri = json.loads(prescription)
    characters = string.ascii_letters
    random_name = ''.join(random.choice(characters) for i in range(8))
    name_png = random_name + str(".png")
    for i in prescri:   
        #degug point     
        url = "https://demo10.vcto.in/api/method/uploadfile"
        payload={'filedata':i['filedata'],
        'filename': name_png,
        'from_form': '"1"'}
        files=[

        ]
        headers = {
        'Authorization': 'Token b0dd2831e113694:51bc8cd141391e1',
        'Accept': 'application/json',
        'Cookie': 'full_name=Guest; sid=Guest; system_user=no; user_id=Guest; user_image=; full_name=Guest; sid=Guest; system_user=no; user_id=Guest; user_image=; full_name=Guest; sid=Guest; system_user=no; user_id=Guest; user_image='
        }

        response = requests.request("POST", url, headers=headers, data=payload, files=files)

        print(response.text)
        file_urll = json.loads(response.text)
        new_child = frappe.new_doc("Refill Order Child Table")
        new_child.update({"image":file_urll['message']['file_url']})
        new_doc.append("prescription",new_child)
    new_doc.insert()
    frappe.db.commit() 
    return "success" 

# def refill_amounts(doc,method):
#     refill = frappe.get_doc("Refill Schedule Order",doc.name)
#     ref_item = frappe.get_list('Active Cart Item',filters={'parent':doc.name},fields=["*"])
#     total_mrp = 0
#     sale_price = 0
#     amt_pay = float(doc.total_saving) + float(doc.total_mrp) + float(doc.total_gst_applied) +float(doc.delivery_charges)
#     for i in ref_item:
#         multiply = float(i.product_mrp) * float(i.product_quantity)
#         total_mrp += multiply
#         sale_price += float(i.product_sale_price)
#     if doc.total_mrp != total_mrp:
#         doc.total_mrp = total_mrp 
#         doc.save()
#     elif doc.total_saving != sale_price:
#         doc.total_saving =  sale_price
#         doc.save()
#     elif doc.total_amount_payable != amt_pay:
#         doc.total_amount_payable = amt_pay
#         doc.save()

def refill_amounts(doc,method):
    print("raaaaaaaaaaaaaa")
    # refill = frappe.get_doc("Refill Schedule Order",doc.name)
    ref_item = frappe.get_list('Active Cart Item',filters={'parent':doc.name},fields=["*"])
    total_mrp = 0
    sale_price = 0
    tot_saving = 0

    for i in ref_item:
        multiply = float(i.product_sale_price) * float(i.product_quantity)
        total_mrp += multiply
        saving = float(i.product_quantity) * float(i.saving_amount) 
        tot_saving += saving
        # sale_price += float(i.product_sale_price)
    if doc.total_mrp != round(total_mrp):
        doc.total_mrp = round(total_mrp)
        doc.save()
    elif doc.total_saving != tot_saving:
        doc.total_saving = round(tot_saving)
        doc.save()
    # elif doc.total_amount_payable != amt_pay:
    #     doc.total_amount_payable = amt_pay
    #     doc.save()
    if total_mrp == 0 :     
        doc.delivery_charges = 0    
    elif total_mrp < 199 :     
        doc.delivery_charges = 30
    # elif total_mrp < 499 :
    #     doc.delivery_charges = 30
    elif total_mrp > 199 :
        doc.delivery_charges = 0
    print(doc.delivery_charges)
    delivery = doc.delivery_charges
    amt_pay =  float(doc.total_mrp) + float(doc.total_gst_applied) +float(doc.delivery_charges)
    if doc.delivery_charges != round(delivery):
        doc.delivery_charges = round(delivery)
        doc.save()
    if doc.total_amount_payable != round(amt_pay):
        doc.total_amount_payable = round(amt_pay)
        doc.save()

@frappe.whitelist()
def cust_prescription_list(customer_id):
    """
    Get customer prescriptions list for "My Prescription" screen
    Shows ALL prescriptions with status and uploaded_by info
    
    API: POST /api/method/sindhiapp.api.cust_prescription_list
    Body: {"customer_id": "9876543210"} or {"customer_id": "CUST-00001"}
    """
    # Accept both mobile number and customer ID (CUST-xxx format)
    if customer_id and "CUST" not in str(customer_id).upper():
        # It's a mobile number, lookup customer ID
        customer_id = frappe.db.get_value("Customer", {"mobile_number": customer_id}, ['name'])
    # If it already contains "CUST", use as-is
    
    prescription_date = {}
    date_list = []
    image_list = []
    prescription = frappe.get_list("Upload Prescription",filters={"customer_id":customer_id},fields={"name","image","days","customer_id","prescription_details","docstatus","workflow_state","rejected_reason","owner"},order_by='creation desc')
    # Fetch order_id (added via raw SQL patch, not in DocType metadata)
    for p in prescription:
        p["order_id"] = frappe.db.sql(
            "SELECT `order_id` FROM `tabUpload Prescription` WHERE `name` = %s",
            p["name"], as_dict=False
        )
        p["order_id"] = p["order_id"][0][0] if p["order_id"] else None
    for i in prescription:
        date_list.append(i)
        pre_item = frappe.get_list("Upload Prescription Item",filters=[["parent","=",i.name],["idx","=",1]],fields={"creation"})
        if len(pre_item) != 0:
            for j in pre_item:
                i["date"] = j
        else:
            i["date"] = ""
        pris_img = frappe.get_list("Refill Order Child Table",filters=[["parent","=",i.name]],fields={"image"})
        if len(pris_img) != 0:
            i["image"] = pris_img
        else:
            i["image"] = ""
        
        # Determine who uploaded - "Uploaded by You" or "Uploaded by Pharmacy"
        # Administrator = Pharmacy, apiconnector@*/customer emails = Customer
        owner = i.get("owner", "")
        owner_lower = owner.lower().strip() if owner else ""
        
        if owner_lower == "administrator":
            i["uploaded_by"] = "Uploaded by Pharmacy"
        elif owner_lower and "admin" in owner_lower and "@" in owner_lower:
            i["uploaded_by"] = "Uploaded by Pharmacy"
        elif owner_lower and "pharmacy" in owner_lower:
            i["uploaded_by"] = "Uploaded by Pharmacy"
        elif owner_lower and "@" not in owner_lower:
            i["uploaded_by"] = "Uploaded by Pharmacy"
        else:
            i["uploaded_by"] = "Uploaded by You"
    return date_list

@frappe.whitelist()
def delete_cust_prescription_list(name):
    prescription = frappe.get_doc("Upload Prescription",name)
    prescription.image = ""
    prescription.save()
    return "Success"

# @frappe.whitelist()
# def refill_schedule_order_list(customer_id,start,page_length):
#     refill_order = []
#     data = frappe.get_list('Order',filters={'name':"Order1094"},fields={"name","order_date","workflow_state","total_amount_payable","refill_schedule"},start=start,page_length=page_length)
#     # if len(data)!=0:
#     for i in data:
#         ref_data = frappe.get_doc('Refill Schedule Order',i["refill_schedule"])
#         i['frequency'] = ref_data.frequency
#         refill_order.append(i)
#     return refill_order
#     # else:
#     #     return "NO Data"

@frappe.whitelist()
def refill_schedule_list(customer_id,start,page_length):
    order_list = frappe.get_all('Refill Schedule Order',filters={'customer_id':customer_id},fields={'name','workflow_state','customer_id','payment_mode','first_refill_order_date','enable','patients_name','frequency','start_date','patients_relation','total_amount_payable'},start=start,page_length=page_length)
    return order_list

@frappe.whitelist()
def refill_schedule_details(ref_order_id):
    order = frappe.get_list('Refill Schedule Order',filters={'name':ref_order_id},fields={'name','workflow_state','customer_id','payment_mode','first_refill_order_date','enable','patients_name','frequency','start_date','patients_relation','total_amount_payable','address','pin_code','flat_no','lane_no','city','state','country'})
    all_data = {}
    all_data['order'] = 0
    all_data['items'] = 0
    if len(order)!= 0:
        item = frappe.get_list('Active Cart Item',filters={'parent':order[0]['name']},fields={"*"})
        all_data['order']= order
        all_data['items']= item
        return all_data
    else:
        return "No Data Found"

@frappe.whitelist()
def check_user(customer_id=""):
    # order = frappe.get_list('Order',filters={'customer_id':customer_id},fields={'name','workflow_state','delivery_date','delivery_time'},order_by='creation desc')

    cust = frappe.get_list('Customer',filters={'mobile_number':customer_id},fields={'full_name'})
    if len(cust)!=0:
        # message = "Your Order will reach by Date "+ str(order[0].delivery_date) +", time slot ."+ str(order[0].delivery_time)
        return cust[0]['full_name'] 
        # order[0].name ,order[0].workflow_state , message
    else:
        return "Guest"

@frappe.whitelist()
def customer_last_order(customer_id=""):

    if("CUST" not in customer_id):
        print("customer_id",customer_id)
        customer_id = frappe.db.get_value("Customer",{"mobile_number":customer_id},['name'])
        print("new customer_id",customer_id)
    order = frappe.get_list('Order',filters=[['customer_id','=',customer_id],['workflow_state','not in',["Delivered","Cancelled","Return to Store","Awaiting New Order","Arrived at store"]]],fields={'name','workflow_state','delivery_date','delivery_time','payment_mode','creation'},order_by='creation desc')
    all_data = {}
    cust = frappe.get_list('Customer',filters={'name':customer_id},fields={'full_name'})
    if len(cust)!=0 and len(order)!=0:
        from datetime import datetime, timedelta
        CANCELLATION_WINDOW_HOURS = 24  # Hardcoded 24 hours limit

        _status_map = _build_customer_status_map()
        raw_state = order[0]['workflow_state']

        message = "Your order will reach by "+ frappe.utils.formatdate(order[0]['delivery_date'],"dd-MMM") +", between "+ str(order[0]['delivery_time'])
        all_data['cust_name']= cust[0]['full_name']
        all_data['order_id']= order[0]['name']
        all_data['order_status']= _status_map.get(raw_state, raw_state)
        all_data['message']= message
        # Express delivery orders cannot be cancelled
        is_urgent = order[0]['delivery_time'] == "30 Min Delivery"
        # Check if Razorpay order is older than 24 hours
        is_razorpay_expired = False
        if order[0]['payment_mode'] == "Razorpay" and order[0]['creation']:
            time_difference = datetime.now() - order[0]['creation']
            if time_difference > timedelta(hours=CANCELLATION_WINDOW_HOURS):
                is_razorpay_expired = True
        all_data['is_cancellable'] = 1 if (raw_state == "Order Placed" and not is_urgent and not is_razorpay_expired) else 0
        return all_data
    else:
        return "Guest"
    
@frappe.whitelist()
def call_customer(order_id="Order-13484"):
    import requests
    import json
    user = frappe.session.user

    mobile_for_user = frappe.get_all("User Phone Link",filters={"user":user},fields=["*"],order_by="creation desc")

    if(len(mobile_for_user) == 0):
        frappe.throw("No Mobile Linked for Logged in User")

    mobile_from = mobile_for_user[0]['phone_no']



    customer_mob_no = frappe.db.get_value("Order",order_id,"customer_mob_no")
    url = "https://obd-api.myoperator.co/obd-api-v1"
    import time

    uuid = str(int(time.time()))
    payload = json.dumps({
        "company_id": "6790b6b8cf639346",
        "secret_token": "c8c12aa39d2a2fd14d12167ef20aadd29084d661ba62ddcda32c68a6431fc064",
        "type": "1",
        "number": "+91" + customer_mob_no,
        "number_2": "+91" + mobile_from,
        "public_ivr_id": "67928d4e697dc735",
        "reference_id": order_id + uuid
    })
    headers = {
    'x-api-key': 'oomfKA3I2K6TCJYistHyb7sDf0l0F6c8AZro5DJh',
    'Content-Type': 'application/json'
    }

    response = requests.request("POST", url, headers=headers, data=payload)

    print(response.text)
    return response.text


@frappe.whitelist()
def call_customer_doubletick(customer="CUST-8-10-24-6830"):
    customer_id = customer
    import requests
    import json
    user = frappe.session.user

    mobile_for_user = frappe.get_all("User Phone Link",filters={"user":user},fields=["*"],order_by="creation desc")

    if(len(mobile_for_user) == 0):
        frappe.throw("No Mobile Linked for Logged in User")
    mobile_from = mobile_for_user[0]['phone_no']



    customer_mob_no = frappe.db.get_value("Customer",customer_id,"mobile_number")
    url = "https://obd-api.myoperator.co/obd-api-v1"
    import time

    uuid = str(int(time.time()))
    payload = json.dumps({
        "company_id": "6790b6b8cf639346",
        "secret_token": "c8c12aa39d2a2fd14d12167ef20aadd29084d661ba62ddcda32c68a6431fc064",
        "type": "1",
        "number": "+91" + customer_mob_no,
        "number_2": "+91" + mobile_from,
        "public_ivr_id": "67928d4e697dc735",
        "reference_id": customer_id + uuid
    })
    headers = {
    'x-api-key': 'oomfKA3I2K6TCJYistHyb7sDf0l0F6c8AZro5DJh',
    'Content-Type': 'application/json'
    }

    response = requests.request("POST", url, headers=headers, data=payload)

    print(response.text)
    return response.text

@frappe.whitelist()
def open_customer(customer="CUST-8-10-24-6830"):
    customer_id = customer
    active_cart = frappe.db.get_value("Active Cart",{"customer_id":customer_id})
    frappe.local.response["type"] = "redirect"
    frappe.local.response["location"] = "/app/active-cart/" + active_cart

def add_tags_on_customer(customer_number):
    import requests

    url = "https://public.doubletick.io/customer/assign-tags-custom-fields"
    customer_number_new = customer_number[2:]
    print(customer_number)
    customer_id = frappe.db.get_value("Customer",{"mobile_number":customer_number_new},['name'])
    print(customer_id)
    if not customer_id:
        return
    payload = {
        "phone": customer_number,
        "customFields": [
            {
                "name": "Open On Panel",
                "value": "https://demo10.vcto.in/api/method/sindhiapp.api.open_customer?customer="+customer_id
            },
            {
                "name": "Call Customer",
                "value": "https://demo10.vcto.in/api/method/sindhiapp.api.call_customer_doubletick?customer="+customer_id
            }
        ]
    }
    headers = {
        "accept": "application/json",
        "content-type": "application/json",
        "Authorization": "key_ydvf6IShIb"
    }

    response = requests.post(url, json=payload, headers=headers)

    print(response.text)




@frappe.whitelist(allow_guest=True)
def handle_whatsapp_webhook():
    print("Whatsapp Data")
    byte_data = frappe.request.data
    json_string = byte_data.decode('utf-8')

    # Parsing JSON
    data = json.loads(json_string)

    if(data["to"] == "919761122210"):
        from_customer = data["from"]
        add_tags_on_customer(from_customer)

    print("End Whatsapp Data")



# new logic

# @frappe.whitelist()
# def order_up_amounts(name):
#     print("calllllll ammmmouunttttt")
#     order = frappe.get_doc("Order",name)
#     if order.workflow_state == "Payment Pending" or order.workflow_state == "Order Placed" or order.modified_by == "akhilkhatri1306@gmail.com":
#         order_item = frappe.get_list('Order Item',filters={'parent':name},fields=["*"]) 
#         total_p = order.total_amount_payable
#         total_mrp = 0
#         total_mrp_show = 0
#         sale_price = 0
#         tot_sav = 0
#         delivery_c = 0
#         for i in order_item:
#             multiply = float(i.product_sale_price) * float(i.product_quantity)
#             multiply_mrp = float(i.product_mrp) * float(i.product_quantity)
#             total_mrp += multiply
#             total_mrp_show +=multiply_mrp
            
#             sale_price = float(i.product_mrp) - float(i.product_sale_price)
#             tot_sav += sale_price * float(i.product_quantity)

#         # if total_mrp == 0 :        
#         #     delivery_c = 0    
#         # elif total_mrp < 199 :        
#         #     delivery_c = 30
#         # # elif total_mrp < 499 :
#         # #     delivery_c = 30
#         # elif total_mrp > 199 :
        
#         def_add = frappe.get_list('Customer',filters={'name':order.customer_id},fields=["default_address"])
#         addres = frappe.get_list('Address',filters={'name':def_add[0].default_address},fields=["state","city","pincode"])
#         state = frappe.get_list('State',filters={'state_name':addres[0].state},fields=["delivery_charge"])
#         delivery_c = 0
#         # if addres[0].city == "Muzaffarnagar" or addres[0].pincode == 452101:
#         # if addres[0].pincode == 451002 or addres[0].pincode == 451001:
        
#         if addres[0].pincode == "251002" or addres[0].pincode == "251001":
#             if total_mrp == 0 :        
#                 delivery_c = 0    
#             elif total_mrp < 199 :        
#                 delivery_c = 30
#             elif total_mrp > 199 :
#                 delivery_c = 0
#         elif addres[0].pincode != "251002" and addres[0].pincode != "251001" and len(state) != 0 and state[0].delivery_charge != 0:
#             if total_mrp == 0 :        
#                 delivery_c = 0    
#             elif total_mrp < 1999 :        
#                 delivery_c = state[0].delivery_charge
#             elif total_mrp > 199 :
#                 delivery_c = 0
#         else:
#             if total_mrp == 0 :        
#                 delivery_c = 0    
#             elif total_mrp < 1999 :        
#                 delivery_c = 80
#             elif total_mrp > 1999 :
#                 delivery_c = 0

#         print("checkkkkk")
#         charge = 0
#         if order.delivery_time == "30 Min Delivery":
#             charge =  delivery_c + 30
#         else:
#             charge =  delivery_c
#         delivery_c = charge

#         # if doc.applied_coupon_code == None or doc.applied_coupon_code =="":
#         if order.applied_coupon_code == None or order.applied_coupon_code == "":
#             print("order iiiiffffff")
#             order.delivery_charges = delivery_c
#             to_amt_pay = round(total_mrp + delivery_c,2)
#             # order.total_amount_payable = to_amt_pay
#             order.total_saving = round(tot_sav,2)
#             order.discounted_amount = round(tot_sav,2)
#             order.total_mrp = round(total_mrp_show,2)
#             if order.total_amount_payable != round(to_amt_pay,2):
#                 order.total_amount_payable = round(to_amt_pay)
#                 # order.total_amount_payable = to_amt_pay
#                 print("saveeeeeee")
#                 order.save(ignore_permissions=True)
#         elif order.applied_coupon_code != None or order.applied_coupon_code != "":
#             total_mrp_it = 0
#             total_mrp_show_it = 0
#             sale_price_it = 0
#             tot_sav_it = 0
#             tot_sav_it_med = 0
#             total_mrp_it_med = 0
#             total_mrp_show_it_med = 0
#             for it in order_item:
#                 prod = frappe.get_doc('Product Master',it.product_id)
#                 # if prod.parent_category_name == "Medicine" and prod.todays_deals == 0 and prod.hot_selling == 0:
#                 # if prod.parent_category_name == "Medicine" and coupon.amount_or_percentage >= prod.sales_percentage and prod.coupon_code == 1:
#                 if prod.parent_category_name == "Medicine" and 15 >= prod.sales_percentage and prod.coupon_code == 1:
#                     multiply_it = float(it.product_sale_price) * float(it.product_quantity)
#                     multiply_mrp_it = float(it.product_mrp) * float(it.product_quantity)
#                     total_mrp_it_med += multiply_it
#                     total_mrp_show_it_med += multiply_mrp_it
                    
#                     sale_price_it_med = float(it.product_mrp) - float(it.product_sale_price)
#                     tot_sav_it_med += sale_price_it_med * float(it.product_quantity)
#                 else:
#                     multiply_it = float(it.product_sale_price) * float(it.product_quantity)
#                     multiply_mrp_it = float(it.product_mrp) * float(it.product_quantity)
#                     total_mrp_it += multiply_it
#                     total_mrp_show_it += multiply_mrp_it
                    
#                     sale_price_it = float(it.product_mrp) - float(it.product_sale_price)
#                     tot_sav_it += sale_price_it * float(it.product_quantity)
#             print("calllll elseeeeee")
#             cart = frappe.get_doc("Order",name)
#             cart.delivery_charges = round(delivery_c)
#             cart.total_mrp = round(total_mrp_show)
#             cart.total_saving = round(tot_sav)
#             coupon = frappe.get_doc("Coupon Code",cart.applied_coupon_code)
#             # if coupon.name == "APNE" or coupon.name == "PARIVAR":
#             if coupon.is_secret == 1:
#                 if coupon.offer_type == "Percentage":
#                     cart = frappe.get_doc("Order",name)
#                     cart.delivery_charges = round(delivery_c)
#                     cart.total_mrp = round(total_mrp_show)
#                     cart.total_saving = round(tot_sav)
#                     amt = total_mrp_show - tot_sav
#                     to_amt_pay = amt + delivery_c
#                     # percent = total_mrp_it_med * coupon.amount_or_percentage / 100
#                     # percent = 0
#                     # if coupon.discount_of == "SALES PRICE":
#                     #     percent = total_mrp_it_med * coupon.amount_or_percentage / 100
#                     # elif coupon.discount_of == "MRP PRICE":
#                     #     percent = total_mrp_show_it_med * coupon.amount_or_percentage / 100
#                     # total_a = to_amt_pay - percent
#                     # if cart.discounted_amount != round(tot_sav + percent) :
#                     #     cart.discounted_amount = round(tot_sav + percent)
#                     #     cart.total_amount_payable = round(total_a)
#                     #     cart.save()
#                     percent = 0
#                     if coupon.discount_of == "SALES PRICE":
#                         print(coupon.discount_of,"diiiiiiisssss111111111")
#                         print("saless priceee")
#                         amt = total_mrp_show - tot_sav
#                         to_amt_pay = amt + delivery_c
#                         percent = total_mrp_it_med * coupon.amount_or_percentage / 100
#                         total_a = to_amt_pay - percent
#                         if cart.discounted_amount != round(tot_sav + percent) :
#                             # cart.total_amount_payable != round(to_amt_pay) and
#                             cart.discounted_amount = round(tot_sav + percent)
#                             cart.total_amount_payable = round(total_a)
#                             cart.save()
                        
#                     elif coupon.discount_of == "MRP PRICE":
#                         print(coupon.discount_of,"diiiiiiisssss222222")
#                         print("mrp priceee")
#                         amt = total_mrp_show_it_med + total_mrp_it
#                         to_amt_pay = amt + delivery_c
#                         percent = total_mrp_show_it_med * coupon.amount_or_percentage / 100               
#                         total_a = to_amt_pay - percent 
#                         if cart.discounted_amount != round(percent + tot_sav_it) :
#                             # cart.total_amount_payable != round(to_amt_pay) and
#                             cart.discounted_amount = round(percent + tot_sav_it)
#                             cart.total_amount_payable = round(total_a)
#                             cart.save()

#             if coupon.coupon_applied_for == "Medicine":
#                 if coupon.offer_type == "Amount":
#                     cart.discounted_amount = coupon.amount_or_percentage
#                     amt = 0
#                     if coupon.discount_of == "MRP PRICE":
#                         amt = total_mrp_show_it_med - coupon.amount_or_percentage - tot_sav_it
#                     elif coupon.discount_of == "SALES PRICE":
#                         amt = total_mrp_it_med - coupon.amount_or_percentage - tot_sav_it
#                     to_amt_pay = amt + delivery_c
#                     if cart.total_amount_payable != round(to_amt_pay) :
#                         cart.total_amount_payable = round(to_amt_pay)
#                         cart.save()
#                 elif coupon.offer_type == "Percentage":
#                     cart = frappe.get_doc("Order",name)
#                     cart.delivery_charges = round(delivery_c)
#                     cart.total_mrp = round(total_mrp_show)
#                     cart.total_saving = round(tot_sav)
#                     percent = 0
#                     # if coupon.discount_of == "SALES PRICE":
#                     #     percent = total_mrp_it_med * coupon.amount_or_percentage / 100
#                     # elif coupon.discount_of == "MRP PRICE":
#                     #     percent = total_mrp_show_it_med * coupon.amount_or_percentage / 100
#                     tot_am = 0
#                     if coupon.discount_of == "MRP PRICE":
#                         percent = total_mrp_show_it_med * coupon.amount_or_percentage / 100
#                         tot_am = total_mrp_show_it_med + total_mrp_show_it
#                     elif coupon.discount_of == "SALES PRICE":
#                         percent = total_mrp_it_med * coupon.amount_or_percentage / 100
#                         tot_am = total_mrp_it_med + total_mrp_it
#                     dicc = percent + tot_sav_it
#                     cart.discounted_amount = round(dicc)
#                     amt = tot_am - percent - tot_sav_it
#                     to_amt_pay = amt + delivery_c
#                     if cart.total_amount_payable != round(to_amt_pay) :
#                         cart.total_amount_payable = round(to_amt_pay)
#                         cart.save()
#             elif coupon.coupon_applied_for == "All Products":
#                 multiply_all = 0
#                 multiply_mrp_all = 0
#                 total_mrp_all = 0
#                 total_mrp_show_all = 0
#                 for i in order_item:
#                     prod = frappe.get_doc('Product Master',it.product_id)
#                     # if coupon.amount_or_percentage >= prod.sales_percentage and prod.coupon_code == 1:
#                     if 15 >= prod.sales_percentage and prod.coupon_code == 1:
#                         multiply_all = float(i.product_sale_price) * float(i.product_quantity)
#                         multiply_mrp_all = float(i.product_mrp) * float(i.product_quantity)
#                         total_mrp_all += multiply_all
#                         total_mrp_show_all +=multiply_mrp_all
#                 if coupon.offer_type == "Amount":
#                     cart.discounted_amount = coupon.amount_or_percentage
#                     amt = 0
#                     if coupon.discount_of == "MRP PRICE":
#                         amt = total_mrp_show_all - coupon.amount_or_percentage - tot_sav_it
#                     elif coupon.discount_of == "SALES PRICE":
#                         amt = total_mrp_all - coupon.amount_or_percentage - tot_sav_it
#                     to_amt_pay = amt + delivery_c
#                     if cart.total_amount_payable != round(to_amt_pay) :
#                         cart.total_amount_payable = round(to_amt_pay)
#                         cart.save()
#                 elif coupon.offer_type == "Percentage":
#                     cart = frappe.get_doc("Order",name)
#                     cart.delivery_charges = round(delivery_c)
#                     cart.total_mrp = round(total_mrp_show)
#                     cart.total_saving = round(tot_sav)
#                     percent = 0
#                     if coupon.discount_of == "MRP PRICE":
#                         percent = total_mrp_show_all * coupon.amount_or_percentage / 100
#                     elif coupon.discount_of == "SALES PRICE":
#                         percent = total_mrp_all * coupon.amount_or_percentage / 100
#                     cart.discounted_amount = round(percent)
#                     amt = total_mrp_show - percent
#                     to_amt_pay = amt + delivery_c
#                     if cart.total_amount_payable != round(to_amt_pay) :
#                         cart.total_amount_payable = round(to_amt_pay)
#                         cart.save()
#         return "success"


@frappe.whitelist()
def order_up_amounts(name):
    print("calllllll ammmmouunttttt")
    order = frappe.get_doc("Order",name)
    if order.workflow_state == "Payment Pending" or order.workflow_state == "Order Placed" or order.modified_by == "akhilkhatri1306@gmail.com":
        order_item = frappe.get_list('Order Item',filters={'parent':name},fields=["*"]) 
        total_p = order.total_amount_payable
        total_mrp = 0
        total_mrp_show = 0
        sale_price = 0
        tot_sav = 0
        delivery_c = 0
        for i in order_item:
            multiply = float(i.product_sale_price) * float(i.product_quantity)
            multiply_mrp = float(i.product_mrp) * float(i.product_quantity)
            total_mrp += multiply
            total_mrp_show +=multiply_mrp
            
            sale_price = float(i.product_mrp) - float(i.product_sale_price)
            tot_sav += sale_price * float(i.product_quantity)

        # if total_mrp == 0 :        
        #     delivery_c = 0    
        # elif total_mrp < 199 :        
        #     delivery_c = 30
        # # elif total_mrp < 499 :
        # #     delivery_c = 30
        # elif total_mrp > 199 :
        
        def_add = frappe.get_list('Customer',filters={'name':order.customer_id},fields=["default_address"])
        addres = frappe.get_list('Address',filters={'name':def_add[0]['default_address']},fields=["state","city","pincode"])
        state = frappe.get_list('State',filters={'state_name':addres[0]['state']},fields=["delivery_charge"])
        delivery_c = 0
        # if addres[0].city == "Muzaffarnagar" or addres[0].pincode == 452101:
        # if addres[0].pincode == 451002 or addres[0].pincode == 451001:

        if addres[0]['pincode'] == "251002" or addres[0]['pincode'] == "251001" or addres[0]['pincode'] == "251003":
            if total_mrp == 0 :
                delivery_c = 0
            elif total_mrp < 199 :
                delivery_c = 30
            elif total_mrp > 199 :
                delivery_c = 0
        elif addres[0]['pincode'] != "251002" and addres[0]['pincode'] != "251001" and len(state) != 0 and addres[0]['pincode'] == "251003" and state[0]['delivery_charge'] != 0:
            if total_mrp == 0 :
                delivery_c = 0
            elif total_mrp < 1999 :
                delivery_c = state[0]['delivery_charge']
            elif total_mrp > 199 :
                delivery_c = 0
        else:
            if total_mrp == 0 :        
                delivery_c = 0    
            elif total_mrp < 1999 :        
                delivery_c = 80
            elif total_mrp > 1999 :
                delivery_c = 0

        print("checkkkkk")

        # if doc.applied_coupon_code == None or doc.applied_coupon_code =="":
        if order.applied_coupon_code == None or order.applied_coupon_code == "":
            print("order iiiiffffff")
            order.delivery_charges = delivery_c
            to_amt_pay = round(total_mrp + delivery_c,2)
            # order.total_amount_payable = to_amt_pay
            order.total_saving = round(tot_sav,2)
            order.discounted_amount = round(tot_sav,2)
            order.total_mrp = round(total_mrp_show,2)
            if order.total_amount_payable != round(to_amt_pay,2):
                order.total_amount_payable = round(to_amt_pay)
                # order.total_amount_payable = to_amt_pay
                print("saveeeeeee")
                order.save(ignore_permissions=True)
        elif order.applied_coupon_code != None or order.applied_coupon_code != "":
            total_mrp_it = 0
            total_mrp_show_it = 0
            sale_price_it = 0
            tot_sav_it = 0
            tot_sav_it_med = 0
            total_mrp_it_med = 0
            total_mrp_show_it_med = 0
            for it in order_item:
                prod = frappe.get_doc('Product Master',it.product_id)
                # if prod.parent_category_name == "Medicine" and prod.todays_deals == 0 and prod.hot_selling == 0:
                # if prod.parent_category_name == "Medicine" and coupon.amount_or_percentage >= prod.sales_percentage and prod.coupon_code == 1:
                if prod.parent_category_name == "Medicine" and 15 >= prod.sales_percentage and prod.coupon_code == 1 and it['loose_medicine'] != 1:
                    multiply_it = float(it.product_sale_price) * float(it.product_quantity)
                    multiply_mrp_it = float(it.product_mrp) * float(it.product_quantity)
                    total_mrp_it_med += multiply_it
                    total_mrp_show_it_med += multiply_mrp_it
                    
                    sale_price_it_med = float(it.product_mrp) - float(it.product_sale_price)
                    tot_sav_it_med += sale_price_it_med * float(it.product_quantity)
                else:
                    multiply_it = float(it.product_sale_price) * float(it.product_quantity)
                    multiply_mrp_it = float(it.product_mrp) * float(it.product_quantity)
                    total_mrp_it += multiply_it
                    total_mrp_show_it += multiply_mrp_it
                    
                    sale_price_it = float(it.product_mrp) - float(it.product_sale_price)
                    tot_sav_it += sale_price_it * float(it.product_quantity)
            print("calllll elseeeeee")
            cart = frappe.get_doc("Order",name)
            cart.delivery_charges = round(delivery_c)
            cart.total_mrp = round(total_mrp_show)
            cart.total_saving = round(tot_sav)
            coupon = frappe.get_doc("Coupon Code",cart.applied_coupon_code)
            # if coupon.name == "APNE" or coupon.name == "PARIVAR":
            if coupon.is_secret == 1:
                if coupon.offer_type == "Percentage":
                    cart = frappe.get_doc("Order",name)
                    cart.delivery_charges = round(delivery_c)
                    cart.total_mrp = round(total_mrp_show)
                    cart.total_saving = round(tot_sav)
                    amt = total_mrp_show - tot_sav
                    to_amt_pay = amt + delivery_c
                    # percent = total_mrp_it_med * coupon.amount_or_percentage / 100
                    # percent = 0
                    # if coupon.discount_of == "SALES PRICE":
                    #     percent = total_mrp_it_med * coupon.amount_or_percentage / 100
                    # elif coupon.discount_of == "MRP PRICE":
                    #     percent = total_mrp_show_it_med * coupon.amount_or_percentage / 100
                    # total_a = to_amt_pay - percent
                    # if cart.discounted_amount != round(tot_sav + percent) :
                    #     cart.discounted_amount = round(tot_sav + percent)
                    #     cart.total_amount_payable = round(total_a)
                    #     cart.save()
                    percent = 0
                    if coupon.discount_of == "SALES PRICE":
                        print(coupon.discount_of,"diiiiiiisssss111111111")
                        print("saless priceee")
                        amt = total_mrp_show - tot_sav
                        to_amt_pay = amt + delivery_c
                        percent = total_mrp_it_med * coupon.amount_or_percentage / 100
                        total_a = to_amt_pay - percent
                        if cart.discounted_amount != round(tot_sav + percent) :
                            # cart.total_amount_payable != round(to_amt_pay) and
                            cart.discounted_amount = round(tot_sav + percent)
                            cart.total_amount_payable = round(total_a)
                            cart.save()
                        
                    elif coupon.discount_of == "MRP PRICE":
                        print(coupon.discount_of,"diiiiiiisssss222222")
                        print("mrp priceee")
                        amt = total_mrp_show_it_med + total_mrp_it
                        to_amt_pay = amt + delivery_c
                        percent = total_mrp_show_it_med * coupon.amount_or_percentage / 100               
                        total_a = to_amt_pay - percent 
                        if cart.discounted_amount != round(percent + tot_sav_it) :
                            # cart.total_amount_payable != round(to_amt_pay) and
                            cart.discounted_amount = round(percent + tot_sav_it)
                            cart.total_amount_payable = round(total_a)
                            cart.save()

            if coupon.coupon_applied_for == "Medicine":
                if coupon.offer_type == "Amount":
                    cart.discounted_amount = coupon.amount_or_percentage
                    amt = 0
                    if coupon.discount_of == "MRP PRICE":
                        amt = total_mrp_show_it_med - coupon.amount_or_percentage + total_mrp_show_it
                    elif coupon.discount_of == "SALES PRICE":
                        amt = total_mrp_it_med - coupon.amount_or_percentage + tot_sav_it
                    to_amt_pay = amt + delivery_c 
                    if cart.total_amount_payable != round(to_amt_pay) :
                        cart.total_amount_payable = round(to_amt_pay)
                        cart.save()
                elif coupon.offer_type == "Percentage":
                    cart = frappe.get_doc("Order",name)
                    cart.delivery_charges = round(delivery_c)
                    cart.total_mrp = round(total_mrp_show)
                    cart.total_saving = round(tot_sav)
                    percent = 0
                    # if coupon.discount_of == "SALES PRICE":
                    #     percent = total_mrp_it_med * coupon.amount_or_percentage / 100
                    # elif coupon.discount_of == "MRP PRICE":
                    #     percent = total_mrp_show_it_med * coupon.amount_or_percentage / 100
                    tot_am = 0
                    if coupon.discount_of == "MRP PRICE":
                        percent = total_mrp_show_it_med * coupon.amount_or_percentage / 100
                        tot_am = total_mrp_show_it_med + total_mrp_show_it
                    elif coupon.discount_of == "SALES PRICE":
                        percent = total_mrp_it_med * coupon.amount_or_percentage / 100
                        tot_am = total_mrp_it_med + total_mrp_it
                    dicc = percent + tot_sav_it
                    cart.discounted_amount = round(dicc)
                    amt = tot_am - percent - tot_sav_it
                    to_amt_pay = amt + delivery_c
                    if cart.total_amount_payable != round(to_amt_pay) :
                        cart.total_amount_payable = round(to_amt_pay)
                        cart.save()
            elif coupon.coupon_applied_for == "All Products":
                multiply_all = 0
                multiply_mrp_all = 0
                total_mrp_all = 0
                total_mrp_show_all = 0
                for i in order_item:
                    prod = frappe.get_doc('Product Master',it.product_id)
                    # if coupon.amount_or_percentage >= prod.sales_percentage and prod.coupon_code == 1:
                    if 15 >= prod.sales_percentage and prod.coupon_code == 1 and i['loose_medicine'] != 1:
                        multiply_all = float(i.product_sale_price) * float(i.product_quantity)
                        multiply_mrp_all = float(i.product_mrp) * float(i.product_quantity)
                        total_mrp_all += multiply_all
                        total_mrp_show_all +=multiply_mrp_all
                if coupon.offer_type == "Amount":
                    cart.discounted_amount = coupon.amount_or_percentage
                    amt = 0
                    if coupon.discount_of == "MRP PRICE":
                        amt = total_mrp_show_all - coupon.amount_or_percentage + total_mrp_show_it
                    elif coupon.discount_of == "SALES PRICE":
                        amt = total_mrp_all - coupon.amount_or_percentage + tot_sav_it
                    to_amt_pay = amt + delivery_c
                    if cart.total_amount_payable != round(to_amt_pay) :
                        cart.total_amount_payable = round(to_amt_pay)
                        cart.save()
                elif coupon.offer_type == "Percentage":
                    cart = frappe.get_doc("Order",name)
                    cart.delivery_charges = round(delivery_c)
                    cart.total_mrp = round(total_mrp_show)
                    cart.total_saving = round(tot_sav)
                    percent = 0
                    if coupon.discount_of == "MRP PRICE":
                        percent = total_mrp_show_all * coupon.amount_or_percentage / 100
                    elif coupon.discount_of == "SALES PRICE":
                        percent = total_mrp_all * coupon.amount_or_percentage / 100
                    cart.discounted_amount = round(percent)
                    amt = total_mrp_show - percent
                    to_amt_pay = amt + delivery_c
                    if cart.total_amount_payable != round(to_amt_pay) :
                        cart.total_amount_payable = round(to_amt_pay)
                        cart.save()
        return "success"
    
@frappe.whitelist()   
def product_price_up(name,sales_price,p_mrp):
    pro_data = frappe.get_doc('Product Master',name)  
    tot_s = int(p_mrp) - int(sales_price)
    per = tot_s * 100/int(p_mrp)

    pro_data.total_saving = round(tot_s)
    pro_data.sales_percentage = round(per) 
    pro_data.mrp_price = p_mrp
    pro_data.sale_price = sales_price
    pro_data.save(ignore_permissions=True)

# @frappe.whitelist()
# def remove_coupon_code(cart_id):
#     cart = frappe.get_doc("Active Cart",cart_id)
#     if cart.applied_coupon_code != None:
#         cart.applied_coupon_code = ""
#         cart.discounted_amount = cart.total_saving
#         cart.save()
#         return "Success"
#     else:
#         return "No Coupon Code Applied"

def is_valid_url(url):
    """Check if the URL is valid using regex."""
    regex = re.compile(r"^(https?|ftp)://[^\s/$.?#].[^\s]*$")
    return bool(re.match(regex, url))

def saveImagesToLocal():
    frappe.enqueue('sindhiapp.api.enqueSaveImagesToLocal',timeout=30000)

def enqueSaveImagesToLocal():
    products = frappe.get_all("Product Master",filters=[
            ["image", "!=", ""],  # Ensure 'image' is not empty
            ["image", "is", "set"]  # Ensure 'image' field is set
        ],
        fields=["image", "name"]
    )

    # Filter products where 'image' has a valid URL
    items = [product for product in products if is_valid_url(product["image"])]
    for item in items:
        import requests
        import os

        url = item.image  # replace with your image URL
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/58.0.3029.110 Safari/537.36"
        }
        folder = frappe.get_site_path('public', 'files')  # Dynamic path for site files
        files = frappe.get_all("File",filters={"file_url":url},fields=["file_name","name"])        
        for file in files:
            file_name = file.name
            new_name = "maa-"+file_name+file.file_name
            try:
                response = requests.get(url,headers=headers, timeout=5)            
                frappe.logger().info(f"Response: {response}")
                if response.status_code == 200:
                    if not os.path.exists(folder):
                        os.makedirs(folder)
                    try :
                        with open(os.path.join(folder, new_name), "wb") as f:
                            f.write(response.content)
                            item = frappe.get_doc("Product Master",item.name)
                            item.image = "/files/" + new_name
                            item.image_s = "/files/" + new_name
                            item.save()
                            frappe.db.commit()
                    except Exception as e:
                        frappe.logger().info(f"DB Commit Error: {str(e)}")            
                else:
                    frappe.logger().info(f"Error: {response.json()}")
            except Exception as e:
                frappe.logger().info(f"Error: {str(e)}")

@frappe.whitelist()
def cart_delivery_charge(cart_id):
    print("fn cart delivery_charge",cart_id)
    if not cart_id:
        frappe.throw("cart_id is required and cannot be empty.")
    cart = frappe.get_doc('Active Cart',cart_id)
    if not cart:
        frappe.throw(f"cart not found {cart_id}")
    if cart.hidden_call == 0:
        cart.hidden_call = 1
        cart.save()
        frappe.db.commit()
    else:
        cart.hidden_call = 0
        cart.save()
        frappe.db.commit()
    return "Success"

@frappe.whitelist()
def cart_amount(cart_id):
    amount_d={}
    cart_data = frappe.get_list('Active Cart',filters={'name':cart_id},fields={'total_amount_payable'})
    amount_d['amount'] = cart_data[0].total_amount_payable
    return amount_d


def is_comma_separated(s):
    """Check if the input string is comma separated and return the list of values if it is."""
    if not isinstance(s, str):
        raise ValueError("Input must be a string")
    
    values = s.split(',')
    return values if len(values) > 1 else None

@frappe.whitelist()
def get_home_page(customer_id,start=0,page_length=4):
    if("CUST" not in customer_id):
        print("customer_id",customer_id)
        customer_id = frappe.db.get_value("Customer",{"mobile_number":customer_id},['name'])
        print("new customer_id",customer_id)
    data_to_send = []
    data_to_ittr = frappe.get_all("Home Page Child",start=start,page_length=page_length,fields=["*"],order_by="idx asc")
    for item in data_to_ittr:
        print(item)
        dict_data = {}
        dict_data["type"] = item.type
        dict_data["section_name"] = item.section_name
        dict_data["data"] = []
        dict_data["action"] = item.action
        if(item.type == "Banner"):
            banner_data = []
            for i in range(1,7):
                if(item["image_"+str(i)]):
                    banner_data.append(item["image_"+str(i)])
            dict_data["data"] = banner_data
        if(item.type == "Parent Featured Category (6 Blocks)"):
            items = is_comma_separated(item["parent_category_name"])
            data_arr = []
            if(items):
                i = 1
                for data in items:
                    dicts = {}
                    dicts["parent_category_name"] = data
                    dicts["parent_category_display_name"] = frappe.db.get_value("Product Category",data,"category_name")
                    dicts["image"] =  item["image_"+str(i)]
                    data_arr.append(dicts)
                    i = i + 1
            dict_data["data"] = data_arr
        if(item.type == "Previously Ordered Item"):
            orders = frappe.get_all("Order",filters={"customer_id":customer_id,"workflow_state":"Delivered"},page_length=15,order_by="modified desc")
            if(len(orders)):
                data = []
                for order in orders:
                    order = frappe.get_doc("Order",order.name)
                    for o_item in order.item:
                        item_master = frappe.get_doc("Product Master",o_item.product_id)
                        if(item_master.invisible==0 ):

                            item_dict = {}
                            item_dict["search_product_name"] = item_master.search_product_name
                            item_dict["name"] = item_master.name
                            item_dict["mrp_price"] = item_master.mrp_price
                            item_dict["sale_price"] = item_master.sale_price
                            item_dict["image"] = item_master.image
                            item_dict["sales_percentage"] = item_master.sales_percentage
                            item_dict["quantity"] = 0
                            item_dict["out_of_stock"] = 1 if item_master.out_of_stock else 0
                            data.append(item_dict)
                # in-stock products first (stable sort keeps the existing order within each group)
                data.sort(key=lambda d: d["out_of_stock"])
                dict_data["data"] = data
            else:
                dict_data["data"] = []
        if(item.type == "Recently Viewed"):
            rv = frappe.get_all("Recently Viewed",filters={"customer_id":customer_id},order_by="modified desc",page_length=15,fields=["*"])
            if(len(rv) > 0):
                data = []
                for item in rv:
                    item_master = frappe.get_doc("Product Master",item.product_id)
                    if(item_master.invisible==0 ):

                        item_dict = {}
                        item_dict["search_product_name"] = item_master.search_product_name
                        item_dict["name"] = item_master.name
                        item_dict["mrp_price"] = item_master.mrp_price
                        item_dict["sale_price"] = item_master.sale_price
                        item_dict["image"] = item_master.image
                        item_dict["sales_percentage"] = item_master.sales_percentage
                        item_dict["quantity"] = 0
                        item_dict["out_of_stock"] = 1 if item_master.out_of_stock else 0
                        data.append(item_dict)
                # in-stock products first (stable sort keeps the existing order within each group)
                data.sort(key=lambda d: d["out_of_stock"])
                dict_data["data"] = data
            else:
                dict_data["data"] == []
        if(item.type == "Featured Search Term (6 Blocks)"):
            items = is_comma_separated(item["search_term"])
            data_arr = []
            if(items):
                i = 1
                for data in items:
                    dicts = {}
                    dicts["search_term"] = data
                    dicts["image"] =  item["image_"+str(i)]
                    data_arr.append(dicts)
                    i = i + 1
            dict_data["data"] = data_arr
        if(item.type == "Child Featured Category (4 Blocks)"):
            items = is_comma_separated(item["child_category_name"])
            data_arr = []
            if(items):
                i = 1
                for data in items:
                    dicts = {}
                    dicts["child_category_name"] = data
                    dicts["child_category_display_name"] = frappe.db.get_value("Product Category",data,"category_name")
                    dicts["image"] =  item["image_"+str(i)]
                    data_arr.append(dicts)
                    i = i + 1
            dict_data["data"] = data_arr
        if(item.type == "Child Featured Category (6 Blocks)"):
            items = is_comma_separated(item["child_category_name"])
            data_arr = []
            if(items):
                i = 1
                for data in items:
                    dicts = {}
                    dicts["child_category_name"] = data
                    dicts["child_category_display_name"] = frappe.db.get_value("Product Category",data,"category_name")
                    dicts["image"] =  item["image_"+str(i)]
                    data_arr.append(dicts)
                    i = i + 1

            dict_data["data"] = data_arr
        data_to_send.append(dict_data)
        
    return data_to_send


@frappe.whitelist()
def go_to_notification_log():
    not_log = frappe.get_list('Notification Log', fields=['*'],order_by="creation desc",limit=1)
    if len(not_log)>0:
        print(not_log,"mmm")
        return not_log

def imageChangesQueue():
    products = frappe.get_all("Product Master",fields=["*"])
    j = 1
    for product in products:
        product_data = frappe.get_doc("Product Master",product.name)
        exists = False
        if(j%1000 == 0):
            print(j)
            frappe.db.commit()
        j = j + 1
        if product_data.image:
            if(len(product_data.multiple_images) > 0):
                for image in product_data.multiple_images:
                    if(image.product_image == product_data.image):
                        exists = True
            if(not exists):
                i = 1
                product_data.append('multiple_images',{
                    "idx":0,
                    "product_image":product_data.image
                })
                for image in product_data.multiple_images:
                    if(image.product_image == product_data.image):
                        image.idx = 0
                    else:
                        image.idx = i
                    i = i+1
                
                # product_data.modified = frappe.utils.nowdate()
                product_data.save()


def update_tagging():
    products = frappe.get_all("Product Master",fields=["*"])
    print(len(products))
    i = 0
    for item in products:
        if(i % 1000 == 0):
            print(i)
            # i = 0
            frappe.db.commit()
        
        try:
            tagging = item.search_product_name.replace(" ","")
            item = frappe.get_doc("Product Master",item.name)
            item.search_tagging = tagging
            item.save()
        except Exception as e:
            print(e)
        i = i + 1

@frappe.whitelist()
def get_grouped_transactions(customer_id,page=1, items_per_page=20):
    if("CUST" not in customer_id):
        print("customer_id",customer_id)
        customer_id = frappe.db.get_value("Customer",{"mobile_number":customer_id},['name'])
        print("new customer_id",customer_id)
    # Ensure the parameters are integers
    page = int(page)
    items_per_page = int(items_per_page)
    
    # Calculate the limit start value based on the page number and items per page
    limit_start = (page - 1) * items_per_page

    transactions = frappe.get_all(
        'MAA Coins Transaction',
        filters={"customer":customer_id},
        fields=["*"],
        limit_start=limit_start,
        limit_page_length=items_per_page
    )

    grouped_transactions = {}
    for transaction in transactions:
        date = transaction.get('transaction_date').strftime("%d-%m-%Y")
        time = transaction.get('creation').strftime("%H:%M:%S")
        del transaction["transaction_date"]
        del transaction["coins_expiration_date"]
        del transaction["creation"]
        del transaction["modified"]
        transaction["time"] = time
        if date not in grouped_transactions:
            grouped_transactions[date] = []

        grouped_transactions[date].append(transaction)

    print(grouped_transactions)
    return grouped_transactions


@frappe.whitelist()
def get_code_and_coins(customer):
	code = frappe.db.get_value("Customer", customer, "referral_code")
	return {
		"code": code,
		"coins": 0
	}

@frappe.whitelist()
def update_coin_in_cart(customer,use_maa_coins=""):
    print("inside functin update_coin_in_cart",customer,use_maa_coins)
    customer = frappe.db.get_value("Customer",{"mobile_number":customer},['name'])
    cart = frappe.get_list('Active Cart',filters={'customer_id':customer},fields={"*"})
    if len(cart) > 0:
        active_cart = frappe.get_doc('Active Cart', cart[0]['name'])
        active_cart.use_maa_coins=use_maa_coins
        active_cart.save()
        active_cart_amounts(active_cart,"update")
        return frappe.db.get_value("Active Cart",active_cart.name,["total_amount_payable","total_mrp","discounted__amount","delivery_charges"])
#    result = {
#        "total_amount_payable": 0,
#        "total_mrp": 0,
#        "discounted__amount": 0,
#        "delivery_charges": 0
#    }
#    return result

@frappe.whitelist()
def get_db_details(name="Order-7598"):
    order = frappe.get_doc("Order",name)
    if(order.workflow_state == "Delivered"):
        return {
            "status":"Delivered"
        }
    if(order):
        delivery_trip_child = frappe.get_all("Delivery Trip Child",filters={"order_id":name},fields=["*"])
        
        if(len(delivery_trip_child) > 0):
            delivery_trip = frappe.get_doc("Delivery Trip",delivery_trip_child[0]["parent"])
            if(delivery_trip.workflow_state == "Schedule"):
                delivery_tracker = frappe.get_all("Delivery Tracker",filters={"delivery_trip":delivery_trip_child[0]["parent"]},fields=["*"])
                if(len(delivery_tracker) > 0):
                    delivery_tracker = frappe.get_doc("Delivery Tracker",delivery_tracker[0]["name"])
                    last_data = delivery_tracker.locations[-1]


                    return [last_data.latitude,last_data.longitude]
                else:
                    return False
            else:
                return False
        else:
            return False
    else:
        return False

@frappe.whitelist()
def delivery_location(delivery_trip,latitude,longitude):
    dt = frappe.get_all("Delivery Tracker",filters={"delivery_trip":delivery_trip})
    # return dt
    if(len(dt) > 0):
        new_dt = frappe.get_doc("Delivery Tracker",dt[0]['name'])
        
        from datetime import datetime
        new_dt.append("locations",{
            "latitude":latitude,
            "longitude":longitude,
            "date_time":datetime.now()
        })
        new_dt.save(ignore_permissions=True)
        frappe.db.commit()
        return "success"
    else:
        new_dt = frappe.new_doc("Delivery Tracker")
        new_dt.delivery_trip = delivery_trip
        
        from datetime import datetime
        new_dt.append("locations",{
            "latitude":latitude,
            "longitude":longitude,
            "date_time":datetime.now()
        })
        
        new_dt.save(ignore_permissions=True)
        frappe.db.commit()
        return "success"

def order_permission(user):
    if "System Manager" in frappe.get_roles(user):
        return None
    if "test" in frappe.get_roles(user):
        return """(`tabOrder`.workflow_state in ("Order Placed","Payment Pending"))"""        
    if "Administrator" not in frappe.get_roles(user):
        return """(`tabOrder`.workflow_state not in ("Delivered","Cancelled"))"""
    

def rename_customer(old_name, new_name):
    try:
        # Rename the customer
        frappe.rename_doc("Customer", old_name, new_name, force=True)
        frappe.db.commit()  # Commit the changes to the database
        frappe.msgprint(f"Customer renamed from {old_name} to {new_name}")
    except Exception as e:
        frappe.log_error(f"Error renaming customer: {str(e)}", "Customer Rename Error")
        frappe.msgprint(f"Failed to rename customer: {str(e)}", indicator="red")

def test_rename_customer():
    customers = frappe.get_all("Customer",fields=["creation","name"],order_by="creation asc")
    i = 1
    for customer in customers:
        if "CUST" not in customer["name"]:
            new_customer = "CUST-" + str(customer["creation"].day) + "-" + str(customer["creation"].month) + "-" + str(customer["creation"].year)[-2:] + "-" + str(i)
            i = i + 1
            rename_customer(customer["name"],new_customer)
            print(new_customer)

@frappe.whitelist()
def save_order_feedback(order_id=None, customer_id=None, rating=None, review=None, is_reviewed=None):
	"""
	Save customer feedback for a delivered order.

	Args:
		order_id: Order document name
		customer_id: Customer ID
		rating: Star rating (1-5)
		review: Review/feedback text
		is_reviewed: Flag to mark if feedback is reviewed (1/0 or True/False)

	Returns:
		API response with status and feedback ID
	"""
	try:
		from sindhiapp.utils.validate_request import validate_request
		from sindhiapp.utils.api_response import api_response
		from datetime import datetime as dt

		# Validate request header (Authorization)
		check_header = validate_request()
		if check_header['status'] != True:
			return api_response(
				check_header['status'],
				check_header['message'],
				[],
				check_header["error_type"],
				status_code=check_header['status_code']
			)

		# Validate required fields
		if not order_id or not customer_id or not rating:
			return api_response(
				False,
				"Missing required fields: order_id, customer_id, rating",
				[],
				"VALIDATION_ERROR",
				status_code=400
			)
		
		# Validate rating range
		try:
			rating_val = int(rating)
			if rating_val < 1 or rating_val > 5:
				return api_response(
					False,
					"Rating must be between 1 and 5",
					[],
					"VALIDATION_ERROR",
					status_code=400
				)
		except (ValueError, TypeError):
			return api_response(
				False,
				"Rating must be a valid number between 1 and 5",
				[],
				"VALIDATION_ERROR",
				status_code=400
			)
		
		# Verify order exists
		try:
			order = frappe.get_doc("Order", order_id)
		except frappe.DoesNotExistError:
			return api_response(
				False,
				f"Order {order_id} not found",
				[],
				"NOT_FOUND",
				status_code=404
			)
		except Exception as e:
			frappe.logger().error(f"Error fetching order {order_id}: {str(e)}")
			return api_response(
				False,
				"Error fetching order details",
				[],
				"DB_ERROR",
				status_code=500
			)
		
		# Verify order belongs to customer
		if order.customer_id != customer_id:
			return api_response(
				False,
				"Order does not belong to this customer",
				[],
				"PERMISSION_ERROR",
				status_code=403
			)
		
		# Verify order is delivered
		if order.workflow_state != "Delivered":
			return api_response(
				False,
				f"Can only save feedback for delivered orders. Current status: {order.workflow_state}",
				[],
				"INVALID_STATE",
				status_code=400
			)
		
		# Check if feedback already exists for this order
		existing_feedback = frappe.get_list(
			"Order Feedback",
			filters={"order_id": order_id, "customer_id": customer_id},
			fields=["name"]
		)
		
		if existing_feedback:
			# Update existing feedback
			feedback_doc = frappe.get_doc("Order Feedback", existing_feedback[0]['name'])
			feedback_doc.rating = rating_val
			feedback_doc.review = review or ""
			feedback_doc.feedback_date = dt.today().date()
			if is_reviewed is not None:
				feedback_doc.is_reviewed = 1 if is_reviewed in [1, '1', True, 'true', 'True'] else 0
			feedback_doc.save(ignore_permissions=True)
			frappe.db.commit()

			return api_response(
				True,
				"Feedback updated successfully",
				{"feedback_id": feedback_doc.name},
				"",
				status_code=200
			)
		else:
			# Create new feedback
			feedback_doc = frappe.new_doc("Order Feedback")
			feedback_doc.order_id = order_id
			feedback_doc.customer_id = customer_id
			feedback_doc.rating = rating_val
			feedback_doc.review = review or ""
			feedback_doc.feedback_date = dt.today().date()
			if is_reviewed is not None:
				feedback_doc.is_reviewed = 1 if is_reviewed in [1, '1', True, 'true', 'True'] else 0
			else:
				feedback_doc.is_reviewed = 0
			feedback_doc.insert(ignore_permissions=True)
			frappe.db.commit()

			return api_response(
				True,
				"Feedback saved successfully",
				{"feedback_id": feedback_doc.name},
				"",
				status_code=200
			)
	
	except Exception as e:
		frappe.logger().error(f"Error saving order feedback: {str(e)}")
		frappe.logger().error(f"Traceback: {traceback.format_exc()}")
		return api_response(
			False,
			f"Error saving feedback: {str(e)}",
			[],
			"SERVER_ERROR",
			status_code=500
		)


@frappe.whitelist()
def get_order_feedback(order_id=None, customer_id=None):
	"""
	Get feedback for an order (if it exists).

	Args:
		order_id: Order document name
		customer_id: Customer ID

	Returns:
		API response with feedback details or empty if no feedback
	"""
	try:
		from sindhiapp.utils.validate_request import validate_request
		from sindhiapp.utils.api_response import api_response

		# Validate request header (Authorization)
		check_header = validate_request()
		if check_header['status'] != True:
			return api_response(
				check_header['status'],
				check_header['message'],
				[],
				check_header["error_type"],
				status_code=check_header['status_code']
			)

		# Validate required fields
		if not order_id or not customer_id:
			return api_response(
				False,
				"Missing required fields: order_id, customer_id",
				[],
				"VALIDATION_ERROR",
				status_code=400
			)

		# Verify order exists and belongs to customer
		try:
			order = frappe.get_doc("Order", order_id)
			if order.customer_id != customer_id:
				return api_response(
					False,
					"Order does not belong to this customer",
					[],
					"PERMISSION_ERROR",
					status_code=403
				)
		except frappe.DoesNotExistError:
			return api_response(
				False,
				f"Order {order_id} not found",
				[],
				"NOT_FOUND",
				status_code=404
			)

		# Get feedback if exists
		feedback = frappe.get_list(
			"Order Feedback",
			filters={"order_id": order_id, "customer_id": customer_id},
			fields=["name", "rating", "review", "feedback_date"]
		)

		if feedback:
			feedback_data = feedback[0]
			return api_response(
				True,
				"Feedback retrieved successfully",
				{
					"feedback_id": feedback_data['name'],
					"rating": feedback_data['rating'],
					"review": feedback_data['review'],
					"feedback_date": str(feedback_data['feedback_date'])
				},
				"",
				status_code=200
			)
		else:
			return api_response(
				True,
				"No feedback found for this order",
				{"feedback_id": None},
				"",
				status_code=200
			)

	except Exception as e:
		frappe.logger().error(f"Error retrieving order feedback: {str(e)}")
		return api_response(
			False,
			f"Error retrieving feedback: {str(e)}",
			[],
			"SERVER_ERROR",
			status_code=500
		)

@frappe.whitelist()
def customer_logout(mobile_number="", customer_id=""):
	"""
	Clear FCM token for customer on logout.
	When user logs out, clear their FCM token so new FCM token can be saved on next login.

	Args:
		mobile_number: Customer mobile number (alternative way to identify)
		customer_id: Customer ID (primary way to identify)

	Returns:
		JSON response with logout status
	"""
	try:
		# Get customer by customer_id or mobile_number
		if customer_id:
			customer_doc = frappe.get_doc("Customer", customer_id)
		elif mobile_number:
			cust = frappe.get_list('Customer', filters={'mobile_number': mobile_number}, fields={"name"})
			if not cust:
				return json.dumps({"status": "error", "message": "Customer not found"})
			customer_doc = frappe.get_doc("Customer", cust[0]['name'])
		else:
			return json.dumps({"status": "error", "message": "Either customer_id or mobile_number is required"})

		# Clear FCM token
		customer_doc.fcm_token = ""
		customer_doc.save(ignore_permissions=True)
		frappe.db.commit()

		return json.dumps({
			"status": "success",
			"message": "Logged out successfully, FCM token cleared",
			"customer_id": customer_doc.name
		})

	except frappe.DoesNotExistError:
		return json.dumps({"status": "error", "message": "Customer not found"})
	except Exception as e:
		frappe.logger().error(f"Error during logout: {str(e)}")
		return json.dumps({
			"status": "error",
			"message": f"Error during logout: {str(e)}"
		})
