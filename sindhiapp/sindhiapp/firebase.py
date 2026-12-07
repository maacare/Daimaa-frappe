import frappe
import requests
import json
import os
from datetime import date
import firebase_admin
from firebase_admin import credentials, messaging
from frappe.utils import now_datetime, getdate
from datetime import date, datetime, timedelta, time
import pytz

# Get service.json path dynamically
def get_service_json_path():
    return os.path.join(frappe.get_app_path('sindhiapp'), 'service.json')

@frappe.whitelist()
def send_notifications(doc,method):
    # import firebase_admin
    # from firebase_admin import credentials, messaging
    messages = []
    if doc.doctype_name == "Schedule Appointment":
        data = frappe.get_all('Schedule Appointment',filters={'name':doc.appontment_id},fields={'customer_id','name','full_name','doctor_name'})
        cust = frappe.get_list('Customer',filters={'name':data[0]['customer_id']},fields={'fcm_token'})
        url = "https://fcm.googleapis.com/fcm/send"

        data55 = {"appointment_id":data[0]['name'] ,"doctor_name":data[0]['full_name'] , "doctor_phone_number":data[0]['doctor_name'],"screen":"appointment prescription"}
        payload = json.dumps({
        "to": cust[0]['fcm_token'],
        "notification": {
            "body": data55,
            "title":"Your Priscription Is Ready Please Check."
            }
        })
        headers = {
        'Content-Type': 'application/json',
        'Authorization': 'key=AAAAqq9aE3o:APA91bHCDG9Lx80nSP1eN6v_IJHMxPQxwrcDafm-FSDXqkVHsqXHLT7StxEs1WJnXeR3BIUvt7iRbM8OtrZFgSzdH4rp3s1G2K2t_2saPxo8A2UE8JpE_I3l-n67lqWlopasOmOR4mp8'
        }

        response = requests.request("POST", url, headers=headers, data=payload)

        print(response.text)
    elif doc.doctype_name == "Upload Prescription":
        # data = frappe.get_all('Upload Prescription',filters={'name':doc.appontment_id},fields={'customer_id','customer_name','name'})
        cust = frappe.get_list('Customer',filters={'name':doc.customer_id},fields={'fcm_token'})
        message = messaging.Message(
                notification=messaging.Notification(
                title="Prescription Approved",
                body="Please check your cart and Place Order",
                ),
                data={
                     "doctype" : "ActiveCart",
                     "doc_name" : ""
                     },
                token=cust[0]['fcm_token']
                )
        print("here we are calling ")
        #test4
        sendsingle_noti(message)

    else:
        if doc.customer_id != None and doc.customer_id != "":
            cust = frappe.get_list('Customer',filters={'name':doc.customer_id},fields={'fcm_token'})
            url = "https://fcm.googleapis.com/fcm/send"

            # data55 = {"messsage":doc.message}
            payload = json.dumps({
            "to": cust[0]['fcm_token'],
            "notification": {
                "body": doc.message,
                "title": doc.title
                },
            "data" : {
                "doctype" : doc.doctype_name,
                "doc_name" : doc.appontment_id,
                "order_id" : doc.appontment_id,
                "customer_id" : doc.customer_id
                }
            })
            headers = {
            'Content-Type': 'application/json',
            'Authorization': 'key=AAAAqq9aE3o:APA91bHCDG9Lx80nSP1eN6v_IJHMxPQxwrcDafm-FSDXqkVHsqXHLT7StxEs1WJnXeR3BIUvt7iRbM8OtrZFgSzdH4rp3s1G2K2t_2saPxo8A2UE8JpE_I3l-n67lqWlopasOmOR4mp8'
            }
            message = messaging.Message(
                notification=messaging.Notification(
                title=doc.title,
                body=doc.message,
                ),
                data={
                    "doctype": doc.doctype_name,
                    "doc_name": doc.appontment_id,
                    "order_id": doc.appontment_id,
                    "customer_id": doc.customer_id
                },
                token=cust[0]['fcm_token']
                )
            messages.append(message)
            print("here we are calling ")
            sendsingle_noti(message)

            # response = requests.request("POST", url, headers=headers, data=payload)

            # print(response.text)
        elif doc.delivery_boy != None and doc.delivery_boy != "":
            print("delivery boyyyyy")
            cust = frappe.get_list('Delivery Boys',filters={'name':doc.delivery_boy},fields={'fcm_token'})
            url = "https://fcm.googleapis.com/fcm/send"

            # data55 = {"messsage":doc.message}
            payload = json.dumps({
            "to": cust[0]['fcm_token'],
            "notification": {
                "body": doc.message,
                "title": doc.title
                },
            "data" : {
                "doctype" : doc.doctype_name,
                "doc_name" : doc.appontment_id,
                "order_id" : doc.appontment_id,
                "customer_id" : doc.customer_id,
                "delivery_boy": doc.delivery_boy
                }
            })
            headers = {
            'Content-Type': 'application/json',
            'Authorization': 'key=AAAAU6Mp8_o:APA91bEUumOVagZNbbRHKzzqBDgzLNOAw0SKzIfcxY2_kra7he6zX12glheoXnzELJ4mS32lC3Q945lOVqwn27ruc8dDfx1Jey8U8HWki_PfuSDznCfyTjHGzMB6AFoDPfmSE2SsZfNA'
            }

            response = requests.request("POST", url, headers=headers, data=payload)

            print(response.text)

    # if doc.workflow_state == "Completed":
    #     data = frappe.get_all('Schedule Appointment',filters={'name':doc.name},fields={'customer_id','name','full_name','doctor_name'})
    #     cust = frappe.get_list('Customer',filters={'name':data[0].customer_id},fields={'fcm_token'})
    #     url = "https://fcm.googleapis.com/fcm/send"

    #     data55 = {"appointment_id":data[0].name ,"doctor_name":data[0].full_name , "doctor_phone_number":data[0].doctor_name,"screen":"appointment prescription"}
    #     payload = json.dumps({
    #     "to": cust[0].fcm_token,
    #     "notification": {
    #         "body": data55,
    #         "title":"Your Priscription Is Ready Please Check."
    #         }
    #     })
    #     headers = {
    #     'Content-Type': 'application/json',
    #     'Authorization': 'key=AAAAqq9aE3o:APA91bHCDG9Lx80nSP1eN6v_IJHMxPQxwrcDafm-FSDXqkVHsqXHLT7StxEs1WJnXeR3BIUvt7iRbM8OtrZFgSzdH4rp3s1G2K2t_2saPxo8A2UE8JpE_I3l-n67lqWlopasOmOR4mp8'
    #     }

    #     response = requests.request("POST", url, headers=headers, data=payload)

    #     print(response.text)

        # notifi = frappe.new_doc('Pharma Notification')
        # notifi.customer_id = data[0].customer_id
        # notifi.appontment_id = data[0].name
        # notifi.date = date.today()
        # notifi.title = "Your Priscription Is Ready Please Check."
        # notifi.save(ignore_permissions=True)
        # frappe.db.commit()

def p_app_ready_not(doc,method):
    notifi = frappe.new_doc('Pharma Notification')
    notifi.customer_id = doc.customer_id
    notifi.appontment_id = doc.name
    notifi.doctype_name = doc.doctype
    notifi.date = date.today()
    notifi.title = "Your Priscription Is Ready Please Check."
    notifi.save(ignore_permissions=True)
    frappe.db.commit()


def reject_upload_pres(doc,method):
    data = frappe.get_doc('Upload Prescription',doc.name)
    if data.workflow_state == "Rejected" and data.rejected_reason != None:
        notifi = frappe.new_doc('Pharma Notification')
        notifi.customer_id = data.customer_id
        notifi.appontment_id = data.name
        notifi.doctype_name = data.doctype
        notifi.date = date.today()
        notifi.title = "Your Priscription Is Rjected. "+data.rejected_reason
        notifi.save(ignore_permissions=True)
        frappe.db.commit()

@frappe.whitelist()
def delivery_fcm_token(delivery_boy_id,fcm_token):
    data = frappe.get_doc('Delivery Boys',delivery_boy_id)
    data.fcm_token = fcm_token
    data.save()
    return "Success"



def bulk_notification(messages):
    
    # if not firebase_admin._apps:
    cred = credentials.Certificate(get_service_json_path())
    try:
        firebase_admin.initialize_app(cred)
    except Exception as e:
        print(e)
    
    print(firebase_admin.__version__)
   

    try:
        response = messaging.send_each(messages=messages,dry_run=False)
        print(response.success_count)
        for responses in response.responses:
            print(responses.success)
    except Exception as e:
        print("There is some error")
        print(e)

def sendsingle_noti(message):
    if not firebase_admin._apps:
        cred = credentials.Certificate(get_service_json_path())
        firebase_admin.initialize_app(cred)
    try:
        response = messaging.send(message)
        print('Successfully sent message:', response)
    except Exception as e:
        print("There is some error")
        print(e)
    

def chunk_list(data, chunk_size):
    """Break a list into smaller lists of size chunk_size."""
    return [data[i:i + chunk_size] for i in range(0, len(data), chunk_size)]


def remove_duplicates(tokens):
    unique_tokens = list(set(tokens))
    return unique_tokens

def test_send_notification_on_submit():
    doc = frappe.get_doc("Customer Notification","f0bbc175dd")
    send_notification_on_submit(doc,"submit")

def send_notification_on_submit(doc,method):
    from firebase_admin import credentials, messaging
    customer = frappe.get_all("Customer",filters=[["fcm_token","is","set"]],fields=["mobile_number","name","full_name","fcm_token"])
    fcm_tokens = []
    messages = []
    
    for data in customer:
        if(data.fcm_token not in fcm_tokens):
            fcm_tokens.append(data.fcm_token)
            text_key = extract_keys(doc.description)
            if(len(text_key) > 0):
                if(data[text_key[0]] == ""):
                    mts = replace_keys(doc.description,{text_key[0]:""})
                else:
                    mts = replace_keys(doc.description,{text_key[0]:data[text_key[0]]})
                message = messaging.Message(
                    notification=messaging.Notification(
                        title=doc.title,
                        body=mts,
                    ),
                    token=data.fcm_token
                )
                messages.append(message)
            else:
                message = messaging.Message(
                    notification=messaging.Notification(
                        title=doc.title,
                        body=doc.description,
                    ),
                    token=data.fcm_token
                )
                messages.append(message)
    chunks = chunk_list(messages,500)
    for chunk in chunks:
        print(chunk)
        # bulk_notification(chunk)
        frappe.enqueue("sindhiapp.firebase.bulk_notification",messages=chunk)

def replace_keys(text, replacements):
    import re
    def replace(match):
        key = match.group(1)
        return replacements.get(key, match.group(0))
    
    pattern = r'\{([^}]+)\}'
    replaced_text = re.sub(pattern, replace, text)
    return replaced_text
def extract_keys(text):
    import re
    pattern = r'\{([^}]+)\}'
    keys = re.findall(pattern, text)
    return keys


def process_recurring_notifications():
    ist = pytz.timezone('Asia/Kolkata')
    now = datetime.now(ist)

    current_day = now.strftime('%A')  # e.g., 'Tuesday'
    current_time = now.time().replace(second=0, microsecond=0)
    current_hour = now.hour
    notifications = frappe.get_all("Common Push Notification Scheduler", filters={
        "is_active": 1
    }, fields=["name", "title", "message", "time_to_send", "expiry_date", "days", "last_sent"])
    for notif in notifications:
        print(f"Checking Notification: {notif.name}")

        # Check if today is in the scheduled days
        if notif.days != current_day:
            print(f"Notification: {notif.name} will send on coming {notif.days}")
            continue
        
         # Check expiry (skip if expired)
        expiry_datetime = datetime.combine(notif.expiry_date, time(23, 59, 59))
        if datetime.now() > expiry_datetime:
            print(f"Notification: {notif.name} is Expired {notif.expiry_date}")
            continue
        
        # Get send time from the notification
        send_time = notif.time_to_send
        send_hour = send_time.seconds // 3600  # Get the hour        
        # Send if send_time falls within this hour
        print(f"Notification: {notif.name} send time is {send_hour} and current hour is {current_hour}")
        if send_hour == current_hour:
            notif_doc = frappe.get_doc("Common Push Notification Scheduler", notif["name"])

            # Fetch users with fcm_token set (you can modify this filter as needed)
            users = frappe.get_all("Customer", filters=[
                ["fcm_token", "is", "set"]
                # ["mobile_number", "in", ['9953215584',"9643010878","9997111168","9643845584"]]  # example filter, adjust as needed 
            ], fields=["name", "fcm_token", "full_name"])
            for user in users:
                name = user.get("full_name") or ""
                create_notification(user, "Hi " + name, notif)

            # Update the last_sent time for the notification
            notif_doc.reload()
            notif_doc.last_sent = now.replace(tzinfo=None)
            notif_doc.save()
        else:
            # If no send time is set, skip the notification
            continue

def create_notification(user, title, notif):
    messages = []
    notification_message = notif.message

    # Construct the message for Firebase push
    message = messaging.Message(
        notification=messaging.Notification(
            title=title,
            body=notif.message,
        ),
        token=user.fcm_token
    )
    messages.append(message)

    # Chunk the messages for batch sending (useful for many recipients)
    chunks = chunk_list(messages, 500)
    for chunk in chunks:
        frappe.enqueue("sindhiapp.firebase.bulk_notification", messages=chunk)

    try:
        # Log the success of the notification
        log_doc = frappe.get_doc({
            "scheduler": notif.name,
            "doctype": "Common Push Notification Logs",
            "status": 'Success',
            "executed_on": frappe.utils.now_datetime(),
            "message": notification_message,
            "title": title,
            "user_id": user.name,
            "response": 'Success'
        })
        log_doc.insert(ignore_permissions=True)
        frappe.db.commit()

    except Exception as e:
        # Log any failure to send the notification
        error_log_doc = frappe.get_doc({
            "scheduler": notif.name,
            "doctype": "Common Push Notification Logs",
            "status": 'Failed',
            "message": notification_message,
            "executed_on": frappe.utils.now_datetime(),
            "title": title,
            "user_id": user.name,
            "response": str(e)
        })
        error_log_doc.insert(ignore_permissions=True)
        frappe.db.commit()