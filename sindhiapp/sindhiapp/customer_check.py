import frappe
from sindhiapp.stock_utils import drop_invisible_items

@frappe.whitelist()
def get_customer_data(mobile_number=None, email=None):
    """
    Check if customer exists and has profile.
    Supports both mobile number and email (for Gmail/social auth).

    Args:
        mobile_number: Customer mobile number
        email: Customer email (used for social auth login)

    Returns:
        {"mobile": "True/False", "Profile": "True/False"}
    """
    cust_data = []

    # Check by email if provided and contains '@' (social auth pattern)
    if email and '@' in email:
        cust_data = frappe.get_list('Customer', fields={'*'}, filters=[['email','=',email]])
    # Check by mobile number if provided
    elif mobile_number:
        cust_data = frappe.get_list('Customer', fields={'*'}, filters=[['mobile_number','=',mobile_number]])

    print(cust_data)

    if len(cust_data) > 0:
        customer_email = cust_data[0].get('email')
        print(customer_email)

        if customer_email is None:
            cust_full_data = {"mobile": "True", "Profile": "False"}
        else:
            cust_full_data = {"mobile": "True", "Profile": "True"}
    else:
        cust_full_data = {"mobile": "False", "Profile": "False"}

    return cust_full_data

# @frappe.whitelist()
# def get_customer_profile(mobile_number):
#     cust_data = frappe.get_list('Customer',fields={'*'},filters=[['mobile_number','=',mobile_number]])    
#     if(len(cust_data)>0):
#         cust_full_data=cust_data
#     else:
#         cust_full_data= "False"
#     return cust_full_data

@frappe.whitelist()
def get_parent_cat(dashboard,start,page_length):
    if dashboard == 1:
        all_list=frappe.get_all('Product Category',filters={'parent_category_id':['is','not set'],'dashboard':1},fields={'category_name','name','cat_image','is_group'},start=start,page_length=page_length,order_by='creation desc')
        return all_list
    if dashboard == 0:
        all_list=frappe.get_all('Product Category',filters={'parent_category_id':['is','not set']},fields={'category_name','name','cat_image','is_group'},start=start,page_length=page_length,order_by='creation desc')
        return all_list    

@frappe.whitelist()
def get_sub_cat(parent):
    all_list=frappe.get_all('Product Category',filters={'parent_category_id':parent},fields={'category_name','name','cat_image'})
    return all_list

@frappe.whitelist()
def get_child_cat(parent, customer_id=""):
    if parent == "Diabetic Drinks_Suppliments-S-CAT95":
        all_list = frappe.get_all('Product Category', filters={'parent_category_id': "parent"}, fields={'category_name', 'name'})
    elif parent == "Chawanprash  Honey-S-CAT98":
        all_list = frappe.get_all('Product Category', filters={'parent_category_id': "parent"}, fields={'category_name', 'name'})
    else:
        all_list = frappe.get_all('Product Category', filters={'parent_category_id': parent}, fields={'category_name', 'name'})

    for cat in all_list:
        result = frappe.db.sql("""
            SELECT COUNT(*) AS cnt FROM `tabProduct Master`
            WHERE (child_category = %s OR sub_category = %s OR parent_category = %s)
            AND is_subscription = 1 AND is_deleted = 0
        """, (cat['name'], cat['name'], cat['name']), as_dict=True)
        cat['has_subscription_products'] = 1 if (result and result[0].cnt > 0) else 0
        cat['is_subscription_applied'] = 0
        if customer_id:
            sub_result = frappe.db.sql("""
                SELECT COUNT(*) AS cnt FROM `tabSubscription Order` so
                INNER JOIN `tabProduct Master` pm ON pm.name = so.product_id
                WHERE so.customer_id = %s AND so.status IN ('active', 'paused')
                AND (pm.child_category = %s OR pm.sub_category = %s OR pm.parent_category = %s)
                AND pm.is_deleted = 0
            """, (customer_id, cat['name'], cat['name'], cat['name']), as_dict=True)
            cat['is_subscription_applied'] = 1 if (sub_result and sub_result[0].cnt > 0) else 0

    return all_list
        


@frappe.whitelist()
def get_product_by_cat(parent="",sub="",child=""):
    all_list=frappe.get_all('Product Master',order_by='out_of_stock asc, modified desc',filters={'parent_category':parent,'sub_category':sub,'child_category':child,'invisible':0,'is_deleted':0},fields={'*'})
    return all_list

def update_recently_viewed(customer_id,product_id):
    rv = frappe.get_all("Recently Viewed",filters={"customer_id":customer_id,"product_id":product_id})
    if(len(rv) > 0):
        rv = frappe.get_doc("Recently Viewed",rv[0]['name'])
        rv.count = rv.count+1
        rv.save(ignore_permissions=1)
    else:
        rv = frappe.new_doc("Recently Viewed")
        rv.product_id = product_id
        rv.customer_id = customer_id
        rv.count = 1
        rv.insert(ignore_permissions=1)
    frappe.db.commit()

@frappe.whitelist()
def get_todays_deal(customer_id,start,page_length):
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
    if not customer_id : 
        
        return 0
    if len(customer_id)!= 0:
        cart = frappe.get_list("Active Cart",filters={'customer_id':customer_id},fields={"name","total_mrp"})
        if len(cart)!=0:
            product["total_mrp"] = cart[0]['total_mrp']
            all_list = frappe.get_all('Product Master',filters={'todays_deals':1,'invisible':0},fields={"*"},start=start,page_length=page_length,order_by='out_of_stock asc, sales_percentage desc')
            for i in all_list:
                if len(cart)!= 0:
                    cart_item = drop_invisible_items(frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"*"}))
                    product["cart_items"] = len(cart_item)
                    for j in cart_item:                    
                        if i["name"] not in cart_item: 
                            to_update_list.append(j["product_id"]) 
                    for ad in cart_item:        
                        if i["name"] == ad["product_id"]:
                            i["product_quantity"] = ad["product_quantity"]
                else:
                    i["product_quantity"] = 0
                for up in to_update_list:
                    if(i["name"] not in to_update_list):
                        i["product_quantity"] = 0  
                product["products"].append(i)    
            return product
        else:
            product["total_mrp"] = 0.00
            product["cart_items"] = 0
            all_list = frappe.get_all('Product Master',filters={'todays_deals':1,'invisible':0},fields={"*"},start=start,page_length=page_length,order_by='out_of_stock asc, sales_percentage desc')
            for i in all_list:
                i["product_quantity"] = 0
                product["products"].append(i)    
            return product

    else:
        all_list = frappe.get_all('Product Master',filters={'todays_deals':1,'invisible':0},fields={"*"},start=start,page_length=page_length,order_by='out_of_stock asc, creation desc')
        for i in all_list:
            i["product_quantity"] = 0
            product["products"].append(i)
        return product

@frappe.whitelist()
def get_sexual_wellness_deal(customer_id,start,page_length):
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
            all_list = frappe.get_all('Product Master',filters={'parent_category':"MEN's-Health-Care-P-CAT00001",'invisible':0},fields={"*"},start=start,page_length=page_length,order_by='out_of_stock asc, creation desc')
            for i in all_list:
                if len(cart)!= 0:
                    cart_item = drop_invisible_items(frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"*"}))
                    product["cart_items"] = len(cart_item)
                    for j in cart_item:                    
                        if i["name"] not in cart_item: 
                            to_update_list.append(j["product_id"]) 
                    for ad in cart_item:        
                        if i["name"] == ad["product_id"]:
                            i["product_quantity"] = ad["product_quantity"]
                else:
                    i["product_quantity"] = 0
                for up in to_update_list:
                    if(i["name"] not in to_update_list):
                        i["product_quantity"] = 0  
                product["products"].append(i)    
            return product
        else:
            product["total_mrp"] = 0.00
            product["cart_items"] = 0
            all_list = frappe.get_all('Product Master',filters={'parent_category':"MEN's-Health-Care-P-CAT00001",'invisible':0},fields={"*"},start=start,page_length=page_length,order_by='out_of_stock asc, sales_percentage desc')
            for i in all_list:
                i["product_quantity"] = 0
                product["products"].append(i)    
            return product

    else:
        all_list = frappe.get_all('Product Master',filters={'parent_category':"MEN's-Health-Care-P-CAT00001",'invisible':0},fields={"*"},start=start,page_length=page_length,order_by='out_of_stock asc, creation desc')
        for i in all_list:
            i["product_quantity"] = 0
            product["products"].append(i)
        return product

@frappe.whitelist()
def get_product_by_id(customer_id,product_id):
    if("CUST" not in customer_id):
        print("customer_id",customer_id)
        customer_id = frappe.db.get_value("Customer",{"mobile_number":customer_id},['name'])
        print("new customer_id",customer_id)
    print(customer_id,product_id)
    product = {}
    product["products"] = []
    cart = frappe.get_all("Active Cart",filters={"customer_id":customer_id},fields={"*"})
    print(cart)
    frappe.enqueue('sindhiapp.customer_check.update_recently_viewed',customer_id=customer_id,product_id=product_id)
    if len(cart)!=0:
        for k in cart:
            if customer_id == k['customer_id']:
                print("1")
                data = []
                products = frappe.get_all("Product Master",order_by='out_of_stock asc, modified desc',filters={'name':product_id,'invisible':0},fields={"*"})
                print(products)
                for i in products:

                    i = frappe.get_doc("Product Master",i['name']).as_dict()
                    if not i.get("multiple_images"):
                        if i.get("image"):
                            i["multiple_images"] = [{"product_image": i["image"]}]
                    if len(cart)!= 0:
                        cart_item_list = []
                        cart_item = frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name'],'product_id':product_id},fields={"product_id","product_quantity"})
                        for j in cart_item:
                            cart_item_list.append(j['product_id'])
                        print(cart_item)
                        if i['name'] in cart_item_list:
                            i["product_quantity"] = j["product_quantity"]
                        elif i['name'] not in cart_item_list:
                            i["product_quantity"] = 0
                        print(i)
                        product["products"].append(i)
                        data.append(i)
            return data
    else:
        products = frappe.get_all("Product Master",order_by='out_of_stock asc, modified desc',filters={'name':product_id,'invisible':0},fields={"*"})
        data = []
        for i in products:
            i = frappe.get_doc("Product Master",i.name)
            i.quantity = 0
            if not i.get("multiple_images"):
                if i.get("image"):
                    i.append("multiple_images", {"product_image": i.image})
            data.append(i)
        product["products"] = data
        return data

@frappe.whitelist()
def get_brand(start,page_length):
    all_list=frappe.get_all('Brand Master',filters={'dashboard':1},fields={'brand_name','image'},order_by='creation desc')
    # ,start=start,page_length=page_length
    return all_list

@frappe.whitelist()
def get_customer_profile(name):
    print("Get Customer Profile",name)
    name = frappe.db.get_value("Customer",{"mobile_number":name},['name'])
    cust_data = frappe.get_list('Customer',fields={'*'},filters=[['name','=',name]])
    #fix by Manish
    if not cust_data:
        return {"error": "Customer not found"}  # Return a meaningful response instead of an empty list
    cust_data[0]["name"] = cust_data[0]["mobile_number"]
    return cust_data 

@frappe.whitelist()
def coupon_list_api():
    all_list = frappe.get_all('Coupon Code',fields={"code_name","offer_type","amount_or_percentage","end_date","description"},filters={'enable':1,'is_secret':['!=',1]})
    return all_list

@frappe.whitelist()
def coupon_list_api_new(customer_id):
    from datetime import date
    today = date.today()
    coupon_list = []
    all_list = frappe.get_all('Coupon Code',fields={"name","code_name","offer_type","amount_or_percentage","end_date","description","per_user_limit"},filters=[['enable','=',1],['is_secret','!=',1],['end_date','>=',today]])
    # customer_coup = frappe.get_all('Customer Coupon Details',filters={'parent':customer_id},fields={'coupon_code'})
    customer = frappe.get_list("Customer",fields={"*"},filters={"mobile_number":customer_id})
    customer_id = customer[0]["name"] if customer else None        
    frappe.logger().info(f"===Couponse API==={all_list}")     
    
    for i in all_list:
        customer_coup = frappe.get_all('Customer Coupon Details',filters=[['parent','=',customer_id],['coupon_code','=',i['name']]],fields={'coupon_code'})
        frappe.logger().info(f"===Couponse API==={customer_coup}")     
        if len(customer_coup)!= 0:
            if i['per_user_limit'] > len(customer_coup):
                coupon_list.append(i)
        else:
            coupon_list.append(i)
    return coupon_list


@frappe.whitelist()
def get_hot_deal(customer_id,start,page_length):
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
            all_list = frappe.get_all('Product Master',filters={'hot_selling':1,'invisible':0},fields={"name","product_name","image","mrp_price","sale_price","sales_percentage","search_product_name","packing_unit_master","unit_master","out_of_stock"},start=start,page_length=page_length,order_by='out_of_stock asc, sales_percentage desc')
            for i in all_list:
                if len(cart)!= 0:
                    cart_item = drop_invisible_items(frappe.get_list("Active Cart Item",filters={'parent':cart[0]['name']},fields={"*"}))
                    product["cart_items"] = len(cart_item)
                    for j in cart_item:                    
                        if i["name"] not in cart_item: 
                            to_update_list.append(j["product_id"]) 
                    for ad in cart_item:        
                        if i["name"] == ad["product_id"]:
                            i["product_quantity"] = ad["product_quantity"]
                else:
                    i["product_quantity"] = 0
                for up in to_update_list:
                    if(i["name"] not in to_update_list):
                        i["product_quantity"] = 0  
                product["products"].append(i)    
            return product
        else:
            product["total_mrp"] = 0.00
            product["cart_items"] = 0
            all_list = frappe.get_all('Product Master',filters={'hot_selling':1,'invisible':0},fields={"name","product_name","image","mrp_price","sale_price","sales_percentage","search_product_name","packing_unit_master","unit_master","out_of_stock"},start=start,page_length=page_length,order_by='out_of_stock asc, sales_percentage desc')
            for i in all_list:
                    i["product_quantity"] = 0                
                    product["products"].append(i)    
            return product
    else:
        all_list = frappe.get_all('Product Master',filters={'hot_selling':1,'invisible':0},fields={"name","product_name","image","mrp_price","sale_price","sales_percentage","search_product_name","packing_unit_master","unit_master","out_of_stock"},start=start,page_length=page_length,order_by='out_of_stock asc, sales_percentage desc')
        for i in all_list:
            i["product_quantity"] = 0
            product["products"].append(i)
        return product
