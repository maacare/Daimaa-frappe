import frappe, json ,datetime ,requests
import http.client
import random
from datetime import date
from datetime import datetime
from dateutil.tz import gettz
import pytz 
from datetime import datetime, timedelta
@frappe.whitelist()
def shop_by_category(customer_id,parent_cat_id="",sub_cat_id="",child_cat_id=""):
    cart = frappe.get_all("Active Cart",filters={"customer_id":customer_id},fields={"*"})
    for k in cart:
        if customer_id == k['customer_id']:
            products = frappe.get_all("Product Master",order_by='out_of_stock asc, modified desc',filters={'invisible':0},fields={"*"})
            for i in products:
                if len(cart)!= 0:
                    cart_item_list = []
                    cart_item = frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"product_id","product_quantity"})
                    for j in cart_item:
                        cart_item_list.append(j['product_id'])
                        if i["name"] in cart_item_list:
                            if i['name'] == j['product_id']:
                                i["product_quantity"] = j["product_quantity"]
                        elif i["name"] not in cart_item_list:
                            i["product_quantity"] = 0
        return products
    if sub_cat_id == "CAT130":
        product = {}
        product["products"] = []
        products = frappe.get_all("Product Master",order_by='out_of_stock asc, modified desc',filters={"sub_category":sub_cat_id,'invisible':0},fields={"*"})
        for i in products:
            if len(cart)!= 0:
                cart_item_list = []
                cart_item = frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"product_id","product_quantity"})
                for j in cart_item:
                    cart_item_list.append(j['product_id'])
                if i["name"] in cart_item_list:
                    if i['name'] == j['product_id']:
                        i["product_quantity"] = j["product_quantity"]
                elif i["name"] not in cart_item_list:
                    i["product_quantity"] = 0
        return i
    elif sub_cat_id == "CAT04":
        products = frappe.get_all("Product Master",order_by='out_of_stock asc, modified desc',filters={"sub_category":sub_cat_id,'invisible':0},fields={"*"})
        for i in products:
            if len(cart)!= 0:
                cart_item_list = []
                cart_item = frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"product_id","product_quantity"})
                for j in cart_item:
                    cart_item_list.append(j['product_id'])
                if i["name"] in cart_item_list:
                    i["product_quantity"] = j["product_quantity"]
                elif i["name"] not in cart_item_list:
                    i["product_quantity"] = 0
        return products
    elif sub_cat_id == "CAT10":
        products = frappe.get_all("Product Master",order_by='out_of_stock asc, modified desc',filters={"sub_category":sub_cat_id,'invisible':0},fields={"*"})
        for i in products:
            if len(cart)!= 0:
                cart_item_list = []
                cart_item = frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"product_id","product_quantity"})
                for j in cart_item:
                    cart_item_list.append(j['product_id'])
                if i["name"] in cart_item_list:
                    i["product_quantity"] = j["product_quantity"]
                elif i["name"] not in cart_item_list:
                    i["product_quantity"] = 0
        return products
    elif sub_cat_id == "CAT11":
        products = frappe.get_all("Product Master",order_by='out_of_stock asc, modified desc',filters={"sub_category":sub_cat_id,'invisible':0},fields={"*"})
        for i in products:
            if len(cart)!= 0:
                cart_item_list = []
                cart_item = frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"product_id","product_quantity"})
                for j in cart_item:
                    cart_item_list.append(j['product_id'])
                if i["name"] in cart_item_list:
                    i["product_quantity"] = j["product_quantity"]
                elif i["name"] not in cart_item_list:
                    i["product_quantity"] = 0
        return products
    elif child_cat_id == "CAT05":
        products = frappe.get_all("Product Master",order_by='out_of_stock asc, modified desc',filters={"child_category":child_cat_id,'invisible':0},fields={"*"})
        for i in products:
            if len(cart)!= 0:
                cart_item_list = []
                cart_item = frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"product_id","product_quantity"})
                for j in cart_item:
                    cart_item_list.append(j['product_id'])
                if i["name"] in cart_item_list:
                    i["product_quantity"] = j["product_quantity"]
                elif i["name"] not in cart_item_list:
                    i["product_quantity"] = 0
        return products
    elif child_cat_id == "CAT06":
        products = frappe.get_all("Product Master",order_by='out_of_stock asc, modified desc',filters={"child_category":child_cat_id,'invisible':0},fields={"*"})
        for i in products:
            if len(cart)!= 0:
                cart_item_list = []
                cart_item = frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"product_id","product_quantity"})
                for j in cart_item:
                    cart_item_list.append(j['product_id'])
                if i["name"] in cart_item_list:
                    i["product_quantity"] = j["product_quantity"]
                elif i["name"] not in cart_item_list:
                    i["product_quantity"] = 0
        return products

def total_trip_amount(doc,method):
    trip = frappe.get_doc("Delivery Trip",doc.name)
    trip_table = frappe.get_list("Delivery Trip Child",filters={"parent":doc.name},fields={"*"})
    amt = 0
    for i in trip_table:
        order = frappe.get_doc("Order",i['order_id']) 
        amt  += order.total_amount_payable
    if trip.total_amount_payable != amt :
        doc.total_amount_payable = amt
        doc.save()

@frappe.whitelist()
def order_pending_or_complete_api(status,delivery_boy):
    delivery_trip = frappe.get_all("Delivery Trip",filters={"delivery_boy":delivery_boy},fields={"*"})
    trip={}
    completed = []
    triip_date = []
    if status == "Completed":
        for i in delivery_trip:
            date = i.trip_date
            triip_date.append(date)
            trip_table = frappe.get_list("Delivery Trip Child",filters={"parent":i.name},fields={"order_id","payment_mode","total_amount_payable","status"})            
            for j in trip_table:
                completed.append(j)
    elif status == "Cancelled":
        for i in delivery_trip:
            date = i.trip_date
            triip_date.append(date)
            trip_table = frappe.get_list("Delivery Trip Child",filters={"parent":i.name},fields={"order_id","payment_mode","total_amount_payable","status"})            
            for j in trip_table:
                completed.append(j) 
    trip["Trip Details"] = triip_date
    trip["Order List"] = completed 
    return trip

@frappe.whitelist()
def contact_us_api(customer_name,contact_number,email_id,whatsapp,complaint):
    contact_new_doc = frappe.new_doc("Contact Us")
    contact_new_doc.customer_name = customer_name
    contact_new_doc.contact_number = contact_number
    contact_new_doc.email_id = email_id
    contact_new_doc.whatsapp = whatsapp
    contact_new_doc.complaint = complaint
    contact_new_doc.insert()
    frappe.db.commit()
    return "Success"

@frappe.whitelist()
def update_profile_api(full_name, email, date_of_birth, gender, marital_status, customer_id, phone_number="", promo_code_entered="", is_exist=""):
	"""
	Update customer profile and optionally apply promo code.

	Args:
		full_name: Customer's full name
		email: Customer's email address
		date_of_birth: Date of birth (YYYY-MM-DD)
		gender: Male, Female, Other
		marital_status: Marital status
		customer_id: Customer ID or mobile number
		phone_number: (Optional) Contact/Phone number
		promo_code_entered: (Optional) Promo code to apply
		is_exist: (Optional) "0" or "1" - whether customer already has profile (0=new, 1=existing)

	Returns:
		JSON response with status
	"""
	if "CUST" not in customer_id:
		print("customer_id", customer_id)
		customer_id = frappe.db.get_value("Customer", {"mobile_number": customer_id}, "name")
		print("new customer_id", customer_id)

	cust_list = frappe.get_list("Customer", fields={"*"})
	custt_list = []
	for i in cust_list:
		custt_list.append(i.name)

	if customer_id in custt_list:
		new_doc = frappe.get_doc("Customer", customer_id)
		new_doc.full_name = full_name
		new_doc.email = email
		new_doc.date_of_birth = date_of_birth
		new_doc.gender = gender
		new_doc.marital_status = marital_status
		if phone_number:
			new_doc.contact_number = phone_number
			# Social sign-in (Google/Facebook/Apple) leaves mobile_number blank.
			# Backfill it here so Order/cart syncing (which reads mobile_number,
			# not contact_number) works for these customers too.
			if not new_doc.mobile_number:
				dupe = frappe.db.get_value(
					"Customer",
					{"mobile_number": phone_number, "name": ["!=", customer_id]},
					"name"
				)
				if not dupe:
					new_doc.mobile_number = phone_number

		# Apply promo code if provided
		result = {}
		referrer = None
		if promo_code_entered and promo_code_entered.strip():
			# Find referrer by promo_code field
			referrer = frappe.db.get_value("Customer", {"promo_code": promo_code_entered})
			if not referrer:
				return json.dumps({
					"status": "error",
					"message": "Invalid Promo Code"
				})

			# Update customer with referral details
			new_doc.enter_referred_code = promo_code_entered
			new_doc.referred_by = referrer

		new_doc.save()

		# Update is_existing column using direct SQL (not a DocField, so Frappe won't save it via ORM)
		if is_exist:
			frappe.db.sql(
				"UPDATE `tabCustomer` SET `is_existing` = %s WHERE `name` = %s",
				(int(is_exist), customer_id)
			)
			frappe.db.commit()

		# Create Referral record if promo code applied
		if referrer and promo_code_entered:
			try:
				from sindhiapp.services.referral_service import create_referral
				referral = create_referral(
					referrer_customer_id=referrer,
					referee_customer_id=customer_id
				)
				if referral:
					result = {
						"status": "success",
						"message": f"Promo code applied! You will earn ₹{referral.referee_reward_amount} when you place your first delivered order",
						"referral_id": referral.name,
						"referee_reward_amount": referral.referee_reward_amount
					}

					# Send notification to referrer
					frappe.enqueue(
						method="sindhiapp.custom_api.send_pharma_notification",
						queue="default",
						timeout=300,
						customer=customer_id,
						referred_code=promo_code_entered
					)
			except Exception as e:
				frappe.log_error(f"Referral creation error: {str(e)}")
				result = {"status": "error", "message": f"Referral error: {str(e)}"}

		# Create wallet if not exists
		try:
			from sindhiapp.services.wallet_service import get_or_create_wallet
			get_or_create_wallet(customer_id)
		except Exception as e:
			frappe.log_error(f"Wallet creation error: {str(e)}")

		return json.dumps({
			"status": "success",
			"message": "Profile updated successfully",
			"profile_data": {
				"customer_id": customer_id,
				"full_name": full_name,
				"email": email,
				"phone_number": phone_number,
				"date_of_birth": date_of_birth,
				"gender": gender,
				"marital_status": marital_status,
				"promo_code_entered": promo_code_entered,
				"is_exist": is_exist
			},
			"referral": result if result else None
		})

	elif customer_id not in custt_list:
		return "No Data Found"

@frappe.whitelist()
def delivery_boy_update(first_name,last_name,mobile_no,email_id,permanentlocal_address,photo_of_delivery_boy,aadhar_card,delivery_boy_id):
    new_doc = frappe.get_doc("Delivery Boys",delivery_boy_id)
    new_doc.first_name = first_name
    new_doc.last_name = last_name
    new_doc.mobile_no = mobile_no
    new_doc.email_id = email_id
    new_doc.permanentlocal_address = permanentlocal_address
    new_doc.photo_of_delivery_boy = photo_of_delivery_boy
    new_doc.aadhar_card = aadhar_card
    new_doc.save()
    return "Success"

@frappe.whitelist()
def delivery_trip_status_update(trip_id="TRIP-61998",status="Deliverd",order_id="Order-12259",child_id="Tripchild3285",remarks=""):
    trip = frappe.get_doc("Delivery Trip",trip_id)
    if status == "Deliverd":
        trip_table= frappe.get_doc("Delivery Trip Child",child_id)
        if trip_table.order_id == order_id:
            trip_table.status = status
            trip_table.remark = remarks
            order = frappe.get_doc("Order",order_id)
            order.workflow_state = "Delivered"
            order.save(ignore_permissions=True)
            trip_table.save()
            return "Success"
    elif status == "Not Deliverd":
        trip_table = frappe.get_doc("Delivery Trip Child",child_id)
        if trip_table.order_id == order_id:
            trip_table.status = status
            trip_table.remark = remarks

            
            trip_table.save()
            return "Success"

def workflow_state_change(doc,method):
    trip = frappe.get_doc("Delivery Trip",doc.name)
    trip_table = frappe.get_all("Delivery Trip Child",filters={"parent":doc.name},fields={"*"})
    for i in trip_table:
        trip_table_doc = frappe.get_doc("Delivery Trip Child",i.name)       
        order = frappe.get_doc("Order",trip_table_doc.order_id)
        print("ccccccccccchhhhhhhhhhhhkkkkkkkkkkkkkkk")
        if order.workflow_state == "Order In Process" and doc.workflow_state == "Schedule":
            print("deeeeeeeeeelllllllll")
            order.workflow_state = "Out For Delivery"
            # order.save(ignore_permissions = True)
        # if order.workflow_state == "Order Placed" or order.workflow_state == "Order Accepted":
        #     order.workflow_state = "Order In Process"
        order.save(ignore_permissions = True)

        if trip_table_doc.status == "Deliverd":
            order = frappe.get_doc("Order",trip_table_doc.order_id)
            if order.workflow_state == "Out For Delivery":
                order.workflow_state = "Delivered"
                order.save(ignore_permissions = True)
    
    if trip.workflow_state == "Schedule" and trip.end == 1:
        trip.workflow_state = "Completed"
        trip.save(ignore_permissions = True)

@frappe.whitelist()
def company_api():
    companyy = frappe.get_list("Company",fields={"*"})
    company_child_list = []
    for i in companyy:
        company_child = frappe.get_list("Contact Details",filters={"parent":i.name},fields={"*"})
        company_child_list.append(company_child)
    return companyy, company_child_list

@frappe.whitelist()
def privacy_policy_api():
    policy = frappe.get_all("Privacy Policy",fields={"*"})
    return policy

@frappe.whitelist()
def terms_and_condition_api():
    terms = frappe.get_all("Terms And Conditions",fields={"*"})
    return terms

@frappe.whitelist( allow_guest=True )
def login(usr, pwd):
    try:
        login_manager = frappe.auth.LoginManager()
        login_manager.authenticate(user=usr, pwd=pwd)
        login_manager.post_login()
    except frappe.exceptions.AuthenticationError:
        frappe.clear_messages()
        frappe.local.response["message"] = {
            "success_key":0,
            "message":"Authentication Error!"
        }
        return 

    api_generate = generate_keys(frappe.session.user)
    user = frappe.get_doc('User', frappe.session.user)
    user_name = frappe.get_list("Delivery Boys",filters={"email_id":user.name},fields={"name"})
    frappe.response["message"] = {
        "success_key":1,
        "message":"Authentication success",
        "sid":frappe.session.sid,
        "api_key":user.api_key,
        "api_secret":api_generate,
        "username":user.username,
        "email":user.email,
        "name":user_name[0]['name']
    }

def generate_keys(user):
    user_details = frappe.get_doc('User', user)
    api_secret = frappe.generate_hash(length=15)
    if not user_details.api_key:
        api_key = frappe.generate_hash(length=15)
        user_details.api_key = api_key
    user_details.api_secret = api_secret
    user_details.save()

    return api_secret

def delivery_trip_amounts(doc,method):
    del_trip_child = frappe.get_all("Delivery Trip Child",filters={'parent':doc.name},fields={"*"})
    total_amt = 0
    for i in del_trip_child:
        trip_child_doc = frappe.get_doc("Delivery Trip Child",i.name)
        total_amt += trip_child_doc.total_amount_payable
    if doc.total_amount_payable != total_amt:
        doc.total_amount_payable = total_amt
        doc.save()
        
    trip = frappe.get_doc("Delivery Trip",doc.name)
    trip_table = frappe.get_all("Delivery Trip Child",filters={"parent":doc.name},fields={"*"})
    for i in trip_table:
        trip_table_doc = frappe.get_doc("Delivery Trip Child",i.name)       
        order = frappe.get_doc("Order",trip_table_doc.order_id)
        print("ccccccccccchhhhhhhhhhhhkkkkkkkkkkkkkkk")
        if order.workflow_state == "Order In Process" and doc.workflow_state == "Schedule":
            print("deeeeeeeeeelllllllll")
            order.workflow_state = "Out For Delivery"
            # order.save(ignore_permissions = True)
        if order.workflow_state == "Order Placed" or order.workflow_state == "Order Accepted":
            order.workflow_state = "Order In Process"
        order.save(ignore_permissions = True)

        if trip_table_doc.status == "Deliverd":
            order = frappe.get_doc("Order",trip_table_doc.order_id)
            if order.workflow_state == "Out For Delivery":
                order.workflow_state = "Delivered"
                order.save(ignore_permissions = True)
            
    if trip.workflow_state == "Schedule" and trip.end == 0:
        notifi = frappe.new_doc('Pharma Notification')
        notifi.delivery_boy = trip.delivery_boy
        notifi.doctype_name = trip.doctype
        notifi.date = date.today()
        notifi.title = "Delivery Trip Scheduled"
        notifi.message = "Hello" + trip.delivery_boy + "Your Delivery Trip Are Schedule Please Check Application And Deliverd Care Fully. "
        notifi.save(ignore_permissions=True)
        frappe.db.commit()
    
    if trip.workflow_state == "Schedule" and trip.end == 1:
        trip.workflow_state = "Completed"
        trip.save(ignore_permissions = True)

    