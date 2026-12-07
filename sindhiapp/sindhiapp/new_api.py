import frappe, json ,datetime ,requests
# from datetime import date, timedelta, datetime
import http.client
import random


# def upload_prescription(doc,method):
#     print("doc")
#     customer = frappe.get_list("Upload Prescription",filters={'name':doc.name},fields={'customer_id','item'})
#     print(customer)
#     for j in customer:
#         up_customer = j.customer_id
#         upload_item = frappe.get_list("Upload Prescription Item",filters={"parent":j.name},fields={'*'})
#        # print(upload_item)

    # active = frappe.get_list("Active Cart",fields={'*'})
    # for i in active:
    #     active_cust = i.customer_id
    #     active_item = frappe.get_list("Active Cart Item",filters={"parent":i.name},fields={'*'}) 

# def update_carts(doc,method):
#     get_doc = frappe.get_doc('Active Cart',filters={'customer_id':customer_id},fields={"*"})
#     print("iffff")
#     if (len(get_doc)== 0):
#         doc = frappe.new_doc("Active Cart")
#         doc.customer_id = customer_id
#         print("ddddoooooccccc"doc)
#         doc.insert() 
#         frappe.db.commit()   
#             # item = frappe.get_doc('Active Cart',filters={'parent':name},fields={"*"})
#             #     print(item)
#             # item.product_id = product_id
#             # item.product_quantity = product_quantity          
#     else:
#         print("else")
#     #     get_docc = frappe.get_doc('Active Cart',filters={'customer_id':customer_id},fields={item})
#     #         new_childd = frappe.new_doc("item")
#     #         new_childd = frappe.new

#     #      print(get_docc)




# def update_carts(doc,method):
#     getting_doc = frappe.get_list('Active Cart',filters={'customer_id':doc.customer_id},fields={"*"})
#     itemm = frappe.get_list('Upload Prescription Item',filters={'parent':doc.name},fields={"*"})

#     if(len(getting_doc)== 0):
#         new_document = frappe.new_doc("Active Cart")
#         new_document.customer_id = doc.customer_id
#         # itemm = frappe.get_list('Upload Prescription Item',filters={'parent':doc.name},fields={"*"})
#         for i in itemm:
#             product = i["product_id"]
#             quantity = i["product_quantity"]
#             child = frappe.new_doc("Active Cart Item")
#             child.update({"product_id" : product ,"product_quantity": quantity })
#             new_document.append("item",child)
#         new_document.insert()
#         frappe.db.commit() 
#     else:
#         print("else1")
#         ac_list = []
#         # acd_list = [0]
#         active_item = frappe.get_list('Active Cart Item',filters={'parent':getting_doc[0].name},fields={"*"})
#         for itemsss in active_item:
#             print(itemsss.product_id) 
#             acproduct = itemsss.product_id
#             ac_list.append(acproduct)
#             acd_list = ac_list
#         if (acproduct == 0):
#             print("justk")
#             for i in itemm:
#                 product = i["product_id"]
#                 quantity = i["product_quantity"]
#                 child = frappe.new_doc("Active Cart Item")
#                 child.update({"product_id" : product ,"product_quantity": quantity })
#                 new_document.append("item",child)
#             new_document.insert()
#             frappe.db.commit()
#         upload_item = frappe.get_list('Upload Prescription Item',filters={'parent':doc.name},fields={"*"})
#         uplist = []
#         for itemss in upload_item:
#             uproduct = itemss.product_id
#             uplist.append(uproduct)
#             upd_list = uplist
#             for j in upload_item:
#                 print("j")
#                 for k in active_item:
#                     print("k")
#                     child = frappe.get_doc("Active Cart Item",k.name)
#                     product = child.product_id
#                     if(j["product_id"] == k["product_id"]):
#                         print("if")
#                         child.product_quantity =int(k["product_quantity"])+int(j["product_quantity"])
#                         child.save()
#                     if(j["product_id"] not in acd_list):                
#                         parent = frappe.get_doc('Active Cart',getting_doc[0].name )
#                         parent.append("item", {
#                         'product_id': j["product_id"],
#                         'product_quantity':j["product_quantity"],
#                         })
#                         parent.save()
#                         frappe.db.commit()
#                     j["product_id"].append(acd_list)
#                     print("done")



# @frappe.whitelist()
# def get_todays_deal(customer_id):
#     items_detail = {}
#     all_list = frappe.get_all('Product Master',filters={'todays_deals':1},fields={'*'})
#     active_ca = frappe.get_all('Active Cart',filters={'customer_id':customer_id},fields={'name'})
#     active_item = frappe.get_all('Active Cart Item',filters={'parent':active_ca[0].name},fields={'product_id','product_quantity'})
#     for i in all_list:
#         for j in active_item:
#             if j["product_id"] == i["name"]:
#                 items_detail['product'] = j["product_id"]
#                 items_detail['quantity'] = j["product_quantity"]
#     return items_detail

# from datetime import date
# from datetime import datetime ,timedelta
# from dateutil.tz import gettz
# import pytz 
# @frappe.whitelist()
# def deliveery_slot_api():
#     del_slots = {}   
#     tz_NY = pytz.timezone('Asia/Kolkata')   
#     datetime_NY = datetime.now(tz_NY)  
#     time_data = datetime_NY.strftime("%H:%M:%S")
#     slots = frappe.get_list('Delivery Slots',fields={"tittle"},order_by='end_time')
#     del_slot = frappe.get_list('Delivery Slots',filters={'end_time':[">=",time_data]},fields={"tittle"},order_by='end_time')
#     data_sl = del_slot[2:]
#     del_slots['today'] = data_sl
#     del_slots['tomm_next'] = slots    
#     return del_slots

# @frappe.whitelist()
# def call_rename():
#     frappe.enqueue('sindhiapp.new_api.bulk_rename')


# def bulk_rename():
# 	print("0")
# 	doc_name = frappe.get_all("Product Category",filters={"name":"C-CAT119"},fields=["name","category_name"])
# 	# for i in doc_name:
# 	for i, ss in enumerate(doc_name):
# 		print("1",i,ss)
# 		b = ss.category_name + "-" + ss.name
# 		frappe.rename_doc("Product Category", ss.name, b, ignore_permissions=True)
# 		print("2")
# 	return "success"