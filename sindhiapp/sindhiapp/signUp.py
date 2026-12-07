# Refactored: pharma_customer_registration_post + referral notification logic

import frappe
from frappe import _
from frappe.utils import now_datetime

@frappe.whitelist()
def pharma_customer_registration_post(
    customer_id, mobile_number, full_name, flat_number, city, pincode, lane_number,
    state, types, address_title, is_default, city_id, email="", date_of_birth="",
    gender="", marital_status="", area_master="", area="", promo_code_entered=""
):

    customer = frappe.get_value("Customer", {"name": customer_id}, ["name"])
    if not customer:
        return {"status": "error", "message": _("Customer Not Found")}

    referrer = None
    if promo_code_entered:
        referrer = frappe.db.get_value("Customer", {"promo_code": promo_code_entered})
        if not referrer:
            return {"status": "error", "message": _("Invalid Promo Code")}

    customer_doc = frappe.get_doc("Customer", customer)
    customer_doc.update({
        "mobile_number": mobile_number,
        "full_name": full_name,
        "email": email,
        "date_of_birth": date_of_birth,
        "gender": gender,
        "marital_status": marital_status,
    })
    if referrer:
        customer_doc.update({
            "enter_referred_code": promo_code_entered,
            "referred_by": referrer
        })
    customer_doc.save()

    address = frappe.new_doc("Address")
    address.update({
        "address_type": types,
        "address_title": customer_id,
        "address_line1": customer_id,
        "address_line2": address_title,
        "flat_number": flat_number,
        "lane_number": lane_number,
        "city": city,
        "pincode": pincode,
        "state": state,
        "country": "India",
        "area_master": area_master,
        "city_id": city_id,
    })
    address.insert()

    frappe.get_doc({
        "doctype": "Dynamic Link",
        "link_doctype": "Customer",
        "link_name": customer_id,
        "parent": address.name,
        "parenttype": "Address",
        "parentfield": "links",
        "link_title": customer_id
    }).insert()

    # Set default address
    customer_doc.default_address = address.name
    customer_doc.save()

    if referrer:
        frappe.enqueue(
            method="sindhiapp.custom_api.send_pharma_notification",
            queue="default",
            timeout=300,
            customer=customer_id,
            referred_code=promo_code_entered
        )

        # Create Referral record for wallet reward tracking
        try:
            from sindhiapp.services.referral_service import create_referral
            create_referral(
                referrer_customer_id=referrer,
                referee_customer_id=customer_id
            )
        except Exception as e:
            frappe.log_error(
                f"Referral record creation failed for {customer_id}: {str(e)}",
                "Referral Creation Error"
            )

    # Create wallet for new customer
    try:
        from sindhiapp.services.wallet_service import get_or_create_wallet
        get_or_create_wallet(customer_id)
    except Exception as e:
        frappe.log_error(
            f"Wallet creation failed for {customer_id}: {str(e)}",
            "Wallet Creation Error"
        )

    return {
        "status": "200",
        "message": "Registration completed",
        "customer_id": customer_doc.name,
        "referral": {
            "code_entered": promo_code_entered,
            "applied": bool(referrer),
            "referred_by": referrer if referrer else None
        },
        "default_address": address.name
    }


def send_pharma_notification(customer, referred_code):
    try:
        if not referred_code:
            return

        referrer_id = frappe.db.get_value("Customer", {"referral_code": referred_code})
        if not referrer_id:
            frappe.log_error("Invalid referral code during notification: {0}".format(referred_code))
            return

        frappe.get_doc({
            "doctype": "Pharma Notification",
            "customer_id": referrer_id,
            "appointment_id": customer,
            "doctype_name": "Customer",
            "title": "Thanks for the referral, New User signed up",
            "message": "Your referral code was used by a new user."
        }).insert(ignore_permissions=True)

    except Exception as e:
        frappe.log_error(f"Referral Notification Error: {str(e)}")

