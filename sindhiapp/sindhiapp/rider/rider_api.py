"""
Rider Authentication APIs - OTP-based phone number login
Provides send_otp and verify_otp functionality for rider mobile app
"""

import frappe
import json
import http.client
import random
from datetime import date
from sindhiapp.utils.common_util import validate_mobile_no
from frappe.model.naming import make_autoname
from datetime import date as _date


# Default App Hash for SMS Retriever API (Android auto-fetch OTP)
DEFAULT_APP_HASH = "FA+9qCX9VSu"


def autoname_rider(self, method):
    """Generate rider ID in format: {FirstName}-RDR-YYMMDD-####"""
    first_name = (self.first_name or "RIDER").strip().split()[0]
    today = _date.today().strftime("%y%m%d")
    prefix = f"{first_name}-RDR-{today}-"
    self.name = make_autoname(prefix + ".####")


def get_rider_onboarding_data(rider_id):
    """
    Helper function to fetch complete onboarding data (Screens 1-4) for a rider

    Returns:
        Dictionary with all 4 screens data organized by section
    """
    try:
        rider_doc = frappe.get_doc("Rider", rider_id)

        # SCREEN 1: Personal Details
        screen_1_data = {
            "is_completed": rider_doc.is_personal_completed or 0,
            "first_name": rider_doc.first_name or "",
            "last_name": rider_doc.last_name or "",
            "email": rider_doc.email or "",
            "phone": rider_doc.mobile_number or "",  # Fetch from mobile_number column
            "profile_photo": rider_doc.profile_photo or "",
            "building_flat_no": rider_doc.building_flat_no or "",
            "landmark": rider_doc.landmark or "",
            "address": rider_doc.address or "",
            "city": rider_doc.city or "",
            "state": rider_doc.state or "",
            "pincode": rider_doc.pincode or ""
        }

        # SCREEN 2: Identity Verification
        identity_docs = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id, "document_type": ["in", ["Aadhaar", "Driving License"]]},
            fields=["document_type", "document_number", "file_url", "file_url_secondary", "status", "rejection_reason"]
        )

        screen_2_data = {
            "is_completed": rider_doc.is_identity_completed or 0,
            "aadhaar_number": "",
            "aadhaar_front": "",
            "aadhaar_back": "",
            "aadhaar_status": "Not Uploaded",
            "aadhaar_rejection_reason": "",
            "driving_license_number": "",
            "driving_license_photo": "",
            "driving_license_status": "Not Uploaded",
            "driving_license_rejection_reason": ""
        }

        for doc in identity_docs:
            if doc['document_type'] == "Aadhaar":
                screen_2_data["aadhaar_number"] = doc['document_number'] or ""
                screen_2_data["aadhaar_front"] = doc['file_url'] or ""
                screen_2_data["aadhaar_back"] = doc['file_url_secondary'] or ""
                screen_2_data["aadhaar_status"] = doc['status'] or "Pending"
                screen_2_data["aadhaar_rejection_reason"] = doc['rejection_reason'] or ""
            elif doc['document_type'] == "Driving License":
                screen_2_data["driving_license_number"] = doc['document_number'] or ""
                screen_2_data["driving_license_photo"] = doc['file_url'] or ""
                screen_2_data["driving_license_status"] = doc['status'] or "Pending"
                screen_2_data["driving_license_rejection_reason"] = doc['rejection_reason'] or ""

        # SCREEN 3: Vehicle Information
        vehicle_docs = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id, "document_type": "Vehicle RC"},
            fields=["document_number", "file_url", "file_url_secondary", "status", "rejection_reason"]
        )

        screen_3_data = {
            "is_completed": rider_doc.is_vehicle_completed or 0,
            "vehicle_registration_number": "",
            "rc_front": "",
            "rc_back": "",
            "rc_status": "Not Uploaded",
            "rc_rejection_reason": ""
        }

        if vehicle_docs:
            doc = vehicle_docs[0]
            screen_3_data["vehicle_registration_number"] = doc['document_number'] or ""
            screen_3_data["rc_front"] = doc['file_url'] or ""
            screen_3_data["rc_back"] = doc['file_url_secondary'] or ""
            screen_3_data["rc_status"] = doc['status'] or "Pending"
            screen_3_data["rc_rejection_reason"] = doc['rejection_reason'] or ""

        # SCREEN 4: Bank Details
        bank_details = frappe.get_list("Rider Bank Details",
            filters={"rider_id": rider_id},
            fields=["account_holder_name", "bank_name", "account_number", "ifsc_code", "cancelled_cheque"]
        )

        bank_docs = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id, "document_type": "Bank Cancelled Cheque"},
            fields=["status", "rejection_reason"]
        )

        screen_4_data = {
            "is_completed": rider_doc.is_bank_completed or 0,
            "is_submitted": rider_doc.is_submitted or 0,
            "account_holder_name": "",
            "bank_name": "",
            "account_number": "",
            "ifsc_code": "",
            "cancelled_cheque": "",
            "cheque_status": "Not Uploaded",
            "cheque_rejection_reason": ""
        }

        if bank_details:
            detail = bank_details[0]
            screen_4_data["account_holder_name"] = detail['account_holder_name'] or ""
            screen_4_data["bank_name"] = detail['bank_name'] or ""
            screen_4_data["account_number"] = detail['account_number'] or ""
            screen_4_data["ifsc_code"] = detail['ifsc_code'] or ""
            screen_4_data["cancelled_cheque"] = detail['cancelled_cheque'] or ""

        if bank_docs:
            doc = bank_docs[0]
            screen_4_data["cheque_status"] = doc['status'] or "Pending"
            screen_4_data["cheque_rejection_reason"] = doc['rejection_reason'] or ""

        return {
            "personal_details": screen_1_data,
            "identity_details": screen_2_data,
            "vehicle_details": screen_3_data,
            "bank_details": screen_4_data
        }

    except Exception as e:
        frappe.log_error(
            message=f"Error fetching onboarding data for rider {rider_id}: {str(e)}",
            title="Get Rider Onboarding Data Failed"
        )
        return {}


def check_all_documents_approved(rider_id):
    """
    Helper function to check if all rider documents are approved

    Returns:
        1 if all documents (Aadhaar, DL, RC, Bank Cheque) are Approved
        0 otherwise (Pending, Rejected, or Not Uploaded)
    """
    try:
        # Get all documents for this rider
        documents = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id},
            fields=["document_type", "status"]
        )

        if not documents:
            return 0  # No documents uploaded yet

        # Required document types (must all be Approved)
        required_types = ["Aadhaar", "Driving License", "Vehicle RC"]

        # Build status map
        doc_status_map = {doc['document_type']: doc['status'] for doc in documents}

        # Check if all required documents exist and are Approved
        for doc_type in required_types:
            if doc_type not in doc_status_map or doc_status_map[doc_type] != "Approved":
                return 0  # Any required document not Approved

        # All required documents are Approved ✅ (Bank Cancelled Cheque is optional)
        return 1

    except Exception as e:
        frappe.log_error(
            message=f"Error checking document verification for rider {rider_id}: {str(e)}",
            title="Check Documents Approved Failed"
        )
        return 0


def send_otp_v2_rider(mobile, fcm_token="", app_hash=""):
    """
    Send OTP to rider's mobile number via MSG91 with optional app_hash for Android SMS auto-fetch.

    Args:
        mobile: Mobile number to send OTP
        fcm_token: Firebase Cloud Messaging token (optional)
        app_hash: Android app hash for SMS Retriever API auto-fetch (optional)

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
            frappe.log_error(message="Invalid mobile number.", title="Invalid Mobile - Rider")
            return json.dumps({"message": "Invalid mobile number.", "type": "error"})

        # Check if OTP was already sent in last 1 minute and not used
        last_otp = frappe.db.get_value(
            "Rider OTP Logs",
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
        conn = http.client.HTTPSConnection("control.msg91.com")
        payload = json.dumps({
            "widgetId": "3569726d4b52323538353236"
        })
        headers = {"Content-Type": "application/json"}

        try:
            # Send OTP request to API
            conn.request(
                "POST",
                f"/api/v5/otp?mobile=91{mobile}&authkey=469709AJknqWnY5C6568cc0d1cP1"
                f"&otp={otp}&otp_expiry=1&template_id=68cd752f78637e213e48bbc2&realTimeResponse=1",
                payload,
                headers,
            )
            res = conn.getresponse()
            data = res.read().decode("utf-8")
            data_dict = json.loads(data)

            # Save OTP log to DB - do this in a separate try-catch to not fail the entire flow
            try:
                otp_log = frappe.new_doc("Rider OTP Logs")
                otp_log.mobile = mobile
                otp_log.otp = str(otp)
                otp_log.verified = 0
                otp_log.insert(ignore_permissions=True)
                frappe.db.commit()
            except Exception as log_error:
                frappe.log_error(
                    message=f"Failed to save OTP log: {str(log_error)}",
                    title="Rider OTP Log Save Failed"
                )
                # Don't fail the API response - OTP was sent successfully
                # Just log the error for debugging

            return data_dict
        except Exception as api_error:
            # Catch API-specific errors
            frappe.log_error(message=str(api_error), title="Rider OTP API Request Failed")
            return json.dumps({"message": "Failed to send OTP", "type": "error", "error": str(api_error)})

    except Exception as e:
        # Catch any errors in the outer try-except block
        frappe.log_error(message=str(e), title="Rider Send OTP Failed")
        return json.dumps({"message": "Something went wrong", "type": "error", "error": str(e)})


@frappe.whitelist()
def send_otp_rider(mobile, fcm_token=""):
    """
    Send OTP to rider for login.
    Creates rider record if doesn't exist.

    Args:
        mobile: Rider's mobile number
        fcm_token: Firebase Cloud Messaging token (optional)

    Returns:
        JSON response with OTP send status
    """
    try:
        otp = str(random.randint(1000, 9999))
        mob = str(mobile)
        mobile = mob.replace(" ", "")

        # Validate mobile number
        is_valid_mobile = validate_mobile_no(mobile)
        if not is_valid_mobile:
            return json.dumps({"message": "Invalid mobile number.", "type": "error"})

        today = date.today()

        # Check if rider exists
        rider = frappe.get_list('Rider', filters={'mobile_number': mobile}, fields={"*"})
        frappe.logger().info(f"Login Rider: {rider}")

        if len(rider) == 0:
            # New rider - send OTP only (rider will be created after OTP verification)
            res = send_otp_v2_rider(mobile, fcm_token)
            if isinstance(res, str):
                res = json.loads(res)

            if isinstance(res, dict):
                return json.dumps(res)
            return res
        else:
            # Existing rider - handle OTP limit
            # Bypass OTP limit for test number
            if mobile == "9870567441":
                return json.dumps({"type": "success", "message": "OTP sent successfully"})

            otp_count = rider[0].get('otp_count') or 0
            otp_date = rider[0].get('otp_date')

            # Initialize OTP count if empty
            if not otp_count:
                rider_doc = frappe.get_doc('Rider', rider[0]['name'])
                rider_doc.otp_count = 1
                rider_doc.otp_date = today
                if fcm_token:
                    rider_doc.fcm_token = fcm_token
                response = send_otp_v2_rider(mobile, fcm_token)
                rider_doc.save(ignore_permissions=True)
                if isinstance(response, str):
                    return response
                return json.dumps(response)

            # Check if OTP date is different (new day)
            elif otp_date != today:
                rider_doc = frappe.get_doc('Rider', rider[0]['name'])
                rider_doc.otp_count = 1
                rider_doc.otp_date = today
                if fcm_token:
                    rider_doc.fcm_token = fcm_token
                response = send_otp_v2_rider(mobile, fcm_token)
                rider_doc.save(ignore_permissions=True)
                if isinstance(response, str):
                    return response
                return json.dumps(response)

            # Check if OTP count is less than limit (7) on same day
            elif int(otp_count) < 7 and otp_date == today:
                rider_doc = frappe.get_doc('Rider', rider[0]['name'])
                rider_doc.otp_count = int(otp_count) + 1
                rider_doc.otp_date = today
                if fcm_token:
                    rider_doc.fcm_token = fcm_token
                response = send_otp_v2_rider(mobile, fcm_token)
                frappe.logger().info(f"Test OTP for rider login: {response}")
                rider_doc.save(ignore_permissions=True)
                if isinstance(response, str):
                    return response
                return json.dumps(response)

            # OTP limit exceeded
            elif int(otp_count) >= 7 and otp_date == today:
                return json.dumps({"message": "OTP request limit exceeded. Please contact the admi for assistance.", "type": "error"})

    except Exception as e:
        frappe.log_error(message=str(e), title="Rider Send OTP Failed")
        return json.dumps({"message": "Error sending OTP", "type": "error", "error": str(e)})


@frappe.whitelist()
def verify_otp_rider(otp, mobile, fcm_token=""):
    """
    Verify OTP entered by rider.

    Args:
        otp: Plain OTP entered by rider (auto-fetched or manual)
        mobile: Rider's mobile number
        fcm_token: Firebase Cloud Messaging token for push notifications

    Returns:
        JSON response with verification status and rider data
    """
    try:
        # Check if rider exists and read the 'existing' field from database
        rider = frappe.get_list('Rider', filters={'mobile_number': mobile}, fields=["name", "existing"])
        rider_exists = True if len(rider) > 0 else False

        # Get the existing flag from DB (0 or 1)
        is_existing_flag = 0
        if rider_exists and len(rider) > 0:
            is_existing_flag = rider[0].get('existing') or 0

        otps = str(otp)
        mob = str(mobile)

        # Handle test number with static OTP
        if mob == "9870567441" and otps == "8989":
            if rider_exists and len(rider) > 0:
                rider_id = rider[0]['name']
                rider_doc = frappe.get_doc("Rider", rider_id)

                # Update FCM token if provided
                if fcm_token:
                    rider_doc.fcm_token = fcm_token
                    rider_doc.save(ignore_permissions=True)
                    frappe.db.commit()

                response = {
                    "type": "success",
                    "message": "OTP verified successfully",
                    "rider_id": rider_id,
                    "existing": bool(is_existing_flag),
                    "is_verified": check_all_documents_approved(rider_id),  # Check if all docs approved
                    "overall_rating": float(rider_doc.get("overall_rating") or 0),
                    "member_since": rider_doc.creation.strftime("%B %Y") if rider_doc.creation else ""
                }

                # If existing rider, include onboarding data for auto-fill
                if is_existing_flag:
                    onboarding_data = get_rider_onboarding_data(rider_id)
                    response["onboarding_data"] = onboarding_data

                return json.dumps(response)
            else:
                # New rider - create rider document after OTP verification
                new_doc = frappe.new_doc("Rider")
                new_doc.mobile_number = mob
                if fcm_token:
                    new_doc.fcm_token = fcm_token
                new_doc.insert(ignore_permissions=True)
                frappe.db.commit()
                response = {
                    "type": "success",
                    "message": "OTP verified successfully",
                    "rider_id": new_doc.name,
                    "existing": False
                }
                return json.dumps(response)

        # Verify via MSG91 API
        import requests
        url = f"https://control.msg91.com/api/verifyRequestOTP.php?authkey=469709AJknqWnY5C6568cc0d1cP1&mobile=91{mob}&otp={otps}"

        try:
            response = requests.get(url)
            resp_text = response.text
            frappe.logger().info(f"Rider OTP Verify Response for {mobile}: {resp_text}")

            try:
                resp_json = response.json()
            except Exception:
                # Fallback if not valid JSON
                resp_json = {}

            # If MSG91 response shows success, update local log
            if resp_json.get("type") == "success":
                log = frappe.get_all(
                    "Rider OTP Logs",
                    filters={"mobile": mob, "otp": otps, "verified": 0},
                    fields=["name"],
                    order_by="creation desc",
                    limit=1
                )
                if log:
                    frappe.db.set_value("Rider OTP Logs", log[0]['name'], "verified", 1)
                    frappe.db.commit()

                # Update FCM token and set is_existing flag if needed
                if rider_exists and len(rider) > 0:
                    rider_id = rider[0]['name']
                    rider_doc = frappe.get_doc("Rider", rider_id)

                    # Update FCM token if provided
                    if fcm_token:
                        rider_doc.fcm_token = fcm_token
                        rider_doc.save(ignore_permissions=True)
                        frappe.db.commit()

                    # Add rider data to response
                    resp_json["rider_id"] = rider_id
                    resp_json["existing"] = bool(is_existing_flag)
                    resp_json["is_verified"] = check_all_documents_approved(rider_id)  # Check if all docs approved
                    resp_json["overall_rating"] = float(rider_doc.get("overall_rating") or 0)
                    resp_json["member_since"] = rider_doc.creation.strftime("%B %Y") if rider_doc.creation else ""
                    resp_json["rider_data"] = {
                        "rider_id": rider_id,
                        "full_name": rider_doc.get("full_name") or "",
                        "email": rider_doc.get("email") or ""
                    }

                    # If existing rider, include onboarding data for auto-fill
                    if is_existing_flag:
                        onboarding_data = get_rider_onboarding_data(rider_id)
                        resp_json["onboarding_data"] = onboarding_data
                else:
                    # New rider - create rider document after OTP verification
                    new_doc = frappe.new_doc("Rider")
                    new_doc.mobile_number = mob
                    if fcm_token:
                        new_doc.fcm_token = fcm_token
                    new_doc.insert(ignore_permissions=True)
                    frappe.db.commit()
                    resp_json["rider_id"] = new_doc.name
                    resp_json["existing"] = False

                return json.dumps(resp_json)

        except Exception as e:
            frappe.log_error(message=str(e), title="Rider Verify OTP Failed")
            return json.dumps({
                "message": "Error verifying OTP",
                "type": "error",
                "error": str(e),
                "existing": rider_exists
            })

        return resp_text

    except Exception as e:
        frappe.log_error(message=str(e), title="Rider OTP Verification Failed")
        return json.dumps({
            "message": "Error verifying OTP",
            "type": "error",
            "error": str(e)
        })


@frappe.whitelist(allow_guest=False)
def get_rider_documents(rider_id):
    """
    Returns all uploaded documents for a particular rider from Rider Documents table.

    Args:
        rider_id: Rider document name (e.g. RIDER-2025-00001)

    Returns:
        {
            "status": true,
            "data": [
                {
                    "document_type": "Aadhaar",
                    "document_number": "955999228982",
                    "file_url": "/files/aadhaar_front.jpg",
                    "file_url_secondary": "/files/aadhaar_back.jpg",
                    "status": "Approved",
                    "rejection_reason": ""
                },
                ...
            ]
        }
    """
    try:
        if not rider_id:
            return {"status": False, "message": "rider_id is required"}

        if not frappe.db.exists("Rider", rider_id):
            return {"status": False, "message": "Rider not found"}

        documents = frappe.get_all(
            "Rider Documents",
            filters={"rider_id": rider_id},
            fields=["document_type", "document_number", "file_url", "file_url_secondary", "status", "rejection_reason"],
            order_by="creation asc"
        )

        return {
            "status": True,
            "rider_id": rider_id,
            "total": len(documents),
            "data": documents
        }

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Documents Error")
        return {"status": False, "message": str(e)}


@frappe.whitelist(allow_guest=False)
def get_rider_profile(rider_id):
    """
    Returns rider profile summary for the rider app.

    Args:
        rider_id: Rider document name (e.g. RIDER-2025-00001)

    Returns:
        {
            "status": true,
            "data": {
                "full_name": "John Doe",
                "rating": 4.5,
                "joining_date": "April 2026",
                "email": "john@example.com",
                "phone": "9876543210",
                "vehicle": "MH12AB1234",
                "documents": [...]
            }
        }
    """
    try:
        if not rider_id:
            return {"status": False, "message": "rider_id is required"}

        if not frappe.db.exists("Rider", rider_id):
            return {"status": False, "message": "Rider not found"}

        rider_doc = frappe.get_doc("Rider", rider_id)

        # Build full name from first + last
        first = rider_doc.first_name or ""
        last = rider_doc.last_name or ""
        full_name = (first + " " + last).strip() or rider_doc.full_name or ""

        # joining_date formatted as "April 2026"
        joining_date = rider_doc.creation.strftime("%B %Y") if rider_doc.creation else ""

        # Vehicle registration number from Rider Documents (Vehicle RC)
        vehicle_docs = frappe.get_all(
            "Rider Documents",
            filters={"rider_id": rider_id, "document_type": "Vehicle RC"},
            fields=["document_number"],
            limit=1
        )
        vehicle = vehicle_docs[0]["document_number"] if vehicle_docs else ""

        # All documents for this rider
        documents = frappe.get_all(
            "Rider Documents",
            filters={"rider_id": rider_id},
            fields=["document_type", "document_number", "file_url", "file_url_secondary", "status", "rejection_reason"],
            order_by="creation asc"
        )

        return {
            "status": True,
            "data": {
                "full_name": full_name,
                "rating": float(rider_doc.get("overall_rating") or 0),
                "joining_date": joining_date,
                "email": rider_doc.email or "",
                "phone": rider_doc.mobile_number or "",
                "vehicle": vehicle,
                "documents": documents
            }
        }

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Rider Profile Error")
        return {"status": False, "message": str(e)}


@frappe.whitelist(allow_guest=False)
def save_rider_bank_details(rider_id, account_holder_name, bank_name, account_number, ifsc_code, cancelled_cheque):
    """
    Save bank details for a rider. Upserts Rider Bank Details and Rider Documents
    (Bank Cancelled Cheque) records. No flags or completion checks.

    Args:
        rider_id             (str): Rider document name
        account_holder_name  (str): Account holder full name
        bank_name            (str): Bank name
        account_number       (str): Bank account number
        ifsc_code            (str): IFSC code
        cancelled_cheque     (str): File URL of cancelled cheque image

    Returns:
        {"status": true, "message": "Bank details saved successfully", "data": {...}}
    """
    try:
        if not all([rider_id, account_holder_name, bank_name, account_number, ifsc_code, cancelled_cheque]):
            return {"status": False, "message": "All fields are required"}

        if not frappe.db.exists("Rider", rider_id):
            return {"status": False, "message": "Rider not found"}

        # Upsert Rider Bank Details — delete existing then insert fresh
        frappe.db.delete("Rider Bank Details", {"rider_id": rider_id})
        frappe.get_doc({
            "doctype": "Rider Bank Details",
            "rider_id": rider_id,
            "account_holder_name": account_holder_name,
            "bank_name": bank_name,
            "account_number": account_number,
            "ifsc_code": ifsc_code.upper(),
            "cancelled_cheque": cancelled_cheque
        }).insert(ignore_permissions=True)

        # Upsert Rider Documents for Bank Cancelled Cheque
        frappe.db.delete("Rider Documents", {
            "rider_id": rider_id,
            "document_type": "Bank Cancelled Cheque"
        })
        frappe.get_doc({
            "doctype": "Rider Documents",
            "rider_id": rider_id,
            "document_type": "Bank Cancelled Cheque",
            "document_number": account_number,
            "file_url": cancelled_cheque,
            "file_url_secondary": "",
            "status": "Pending"
        }).insert(ignore_permissions=True)

        frappe.db.commit()

        return {
            "status": True,
            "message": "Bank details saved successfully",
            "data": {
                "rider_id": rider_id,
                "account_holder_name": account_holder_name,
                "bank_name": bank_name,
                "account_number": account_number,
                "ifsc_code": ifsc_code.upper(),
                "cancelled_cheque": cancelled_cheque
            }
        }

    except Exception as e:
        frappe.log_error(message=str(e), title="Save Rider Bank Details Error")
        return {"status": False, "message": str(e)}


@frappe.whitelist(allow_guest=True)
def save_rider_contact_us(full_name, phone, email="", message=""):
    """
    Save a rider 'Get in Touch' form submission to tabRider Contact Us.
    allow_guest=True — called via GET from the public web page (no CSRF).

    Parameters (query-string):
        full_name  – rider's name (required)
        phone      – 10-digit mobile number (required)
        email      – email address (optional)
        message    – concern / message text (required)
    """
    try:
        full_name = str(full_name).strip()
        phone     = str(phone).strip()
        email     = str(email).strip()
        message   = str(message).strip()

        # Validate
        if not full_name:
            return {"status": False, "message": "Name is required."}
        if not phone or not phone.isdigit() or len(phone) != 10:
            return {"status": False, "message": "Please enter a valid 10-digit phone number."}
        if not message:
            return {"status": False, "message": "Message / concern is required."}

        # Truncate message to prevent abuse (max 1000 chars)
        message = message[:1000]

        doc_name = frappe.generate_hash(length=12)
        now      = frappe.utils.now()

        frappe.db.sql("""
            INSERT INTO `tabRider Contact Us`
                (name, creation, modified, modified_by, owner, docstatus,
                 full_name, phone, email, message)
            VALUES
                (%(name)s, %(now)s, %(now)s, 'Guest', 'Guest', 0,
                 %(full_name)s, %(phone)s, %(email)s, %(message)s)
        """, {
            "name":      doc_name,
            "now":       now,
            "full_name": full_name,
            "phone":     phone,
            "email":     email,
            "message":   message
        })
        frappe.db.commit()

        frappe.logger().info(f"Rider contact form saved: {doc_name} ({phone})")
        return {"status": True, "message": "Thank you! We'll get back to you within 48 hours."}

    except Exception as e:
        frappe.log_error(message=str(e), title="save_rider_contact_us Error")
        return {"status": False, "message": "Something went wrong. Please try again."}


@frappe.whitelist(allow_guest=True)
def send_deletion_otp(mobile):
    """
    Send OTP to rider mobile for the account deletion web page.
    allow_guest=True — no auth or CSRF token required from caller.

    Progressive cooldown (per mobile, rolling 30-min window):
      1st OTP sent  → wait 60 s before 2nd
      2nd OTP sent  → wait 120 s before 3rd
      3rd OTP sent  → wait 300 s before 4th
      4+ OTPs sent  → locked until oldest entry leaves 30-min window

    Returns cooldown_seconds > 0 when caller must still wait.
    """
    # ── Cooldown config ───────────────────────────────────────────────────────
    _COOLDOWNS   = [60, 120, 300]   # seconds to wait after 1st / 2nd / 3rd OTP
    _MAX_OTPS    = 4                 # lock completely after this many in window
    _WINDOW_MINS = 30                # rolling window size in minutes
    # ──────────────────────────────────────────────────────────────────────────

    try:
        mobile = str(mobile).strip()
        if not mobile:
            return {"status": False, "message": "Mobile number is required."}

        rider = frappe.db.get_value("Rider", {"mobile_number": mobile}, ["name", "is_deleted"], as_dict=True)
        if not rider:
            return {"status": False, "message": "No rider account found with this mobile number."}
        if rider.get("is_deleted"):
            return {"status": False, "message": "This account has already been deactivated."}

        # ── Progressive rate-limit check ──────────────────────────────────────
        now        = frappe.utils.now_datetime()
        window_ago = frappe.utils.add_to_date(now, minutes=-_WINDOW_MINS)

        sent_rows = frappe.db.sql("""
            SELECT creation FROM `tabRider OTP Logs`
            WHERE mobile  = %(mobile)s
              AND creation >= %(window_ago)s
            ORDER BY creation DESC
        """, {"mobile": mobile, "window_ago": window_ago}, as_dict=True)

        otp_count = len(sent_rows)

        if otp_count >= _MAX_OTPS:
            # Locked: wait until oldest row exits the window
            oldest       = sent_rows[-1]["creation"]
            lock_expires = frappe.utils.add_to_date(oldest, minutes=_WINDOW_MINS)
            remaining    = int((lock_expires - now).total_seconds()) + 1
            if remaining > 0:
                mins = remaining // 60
                secs = remaining % 60
                time_str = f"{mins}m {secs}s" if mins else f"{secs}s"
                return {
                    "status": False,
                    "message": f"Too many OTP attempts. Please try again after {time_str}.",
                    "cooldown_seconds": remaining
                }

        elif otp_count > 0:
            # Progressive cooldown: use tier for current count (0-indexed)
            tier_index    = min(otp_count - 1, len(_COOLDOWNS) - 1)
            required_wait = _COOLDOWNS[tier_index]
            last_sent     = sent_rows[0]["creation"]
            elapsed       = (now - last_sent).total_seconds()
            remaining     = int(required_wait - elapsed) + 1

            if remaining > 0:
                mins = remaining // 60
                secs = remaining % 60
                time_str = f"{mins}m {secs}s" if mins else f"{secs}s"
                return {
                    "status": False,
                    "message": f"Please wait {time_str} before requesting another OTP.",
                    "cooldown_seconds": remaining
                }
        # ──────────────────────────────────────────────────────────────────────

        result = send_otp_v2_rider(mobile)

        # Normalise result to dict
        if isinstance(result, str):
            if "already sent" in result.lower():
                return {"status": False, "message": result, "cooldown_seconds": 60}
            try:
                result = json.loads(result)
            except Exception:
                pass

        if isinstance(result, dict) and result.get("type") == "error":
            return {"status": False, "message": result.get("message", "Failed to send OTP. Please try again.")}

        return {"status": True, "message": "OTP sent successfully."}

    except Exception as e:
        frappe.log_error(message=str(e), title="send_deletion_otp Error")
        return {"status": False, "message": "Something went wrong. Please try again."}


@frappe.whitelist(allow_guest=True)
def rider_self_delete_with_otp(mobile, otp, reason=""):
    """
    Verify OTP and soft-delete a rider account in a single server-side call.
    Designed for the public Rider Data Deletion web page.
    allow_guest=True — no auth or CSRF token required from caller.
    OTP is verified server-side before any deletion occurs.
    """
    try:
        mobile = str(mobile).strip()
        otp    = str(otp).strip()

        if not mobile or not otp:
            return {"status": False, "message": "Mobile number and OTP are required."}

        # Validate rider
        rider = frappe.db.get_value(
            "Rider",
            {"mobile_number": mobile},
            ["name", "status", "is_deleted"],
            as_dict=True
        )
        if not rider:
            return {"status": False, "message": "No rider account found with this mobile number."}
        if rider.get("is_deleted"):
            return {"status": False, "message": "This account has already been deactivated."}
        if rider.get("status") == "Suspended":
            return {"status": False, "message": "Your account is suspended. Please contact admin."}

        # Verify OTP — find the most recent unverified matching log
        otp_log = frappe.db.get_value(
            "Rider OTP Logs",
            {"mobile": mobile, "otp": otp, "verified": 0},
            "name",
            order_by="creation desc"
        )
        if not otp_log:
            return {"status": False, "message": "Invalid or expired OTP. Please try again."}

        # Mark OTP as used so it cannot be replayed
        frappe.db.set_value("Rider OTP Logs", otp_log, "verified", 1)
        frappe.db.commit()

        # Soft-delete
        deletion_reason  = reason.strip() if reason else "Self-deletion via web page"
        rider_doc        = frappe.get_doc("Rider", rider["name"])
        rider_doc.status         = "Inactive"
        rider_doc.is_online      = 0
        rider_doc.is_active      = 0
        rider_doc.fcm_token      = ""
        rider_doc.is_deleted     = 1
        rider_doc.deleted_at     = frappe.utils.now()
        rider_doc.deleted_reason = deletion_reason
        rider_doc.save(ignore_permissions=True)

        # Audit trail visible on Frappe desk timeline
        frappe.get_doc({
            "doctype": "Comment",
            "comment_type": "Comment",
            "reference_doctype": "Rider",
            "reference_name": rider["name"],
            "content": (
                f"<b>Account Self-Deletion Request (Web Page)</b><br>"
                f"Rider requested account deletion on {frappe.utils.now()}.<br>"
                f"Reason: {frappe.utils.escape_html(deletion_reason)}<br>"
                f"Status changed to: Inactive (soft delete)"
            )
        }).insert(ignore_permissions=True)

        frappe.db.commit()

        return {"status": True, "message": "Account deactivated successfully. Contact admin to restore access."}

    except Exception as e:
        frappe.log_error(message=str(e), title="rider_self_delete_with_otp Error")
        return {"status": False, "message": "Something went wrong. Please try again."}


@frappe.whitelist(allow_guest=True)
def check_rider_by_mobile(mobile):
    """
    Check if an active Rider exists with the given mobile number.
    Used by the Rider Data Deletion public web page — no authentication required.

    Returns:
        {"exists": True,  "rider_id": "RIDER-..."}
        {"exists": False, "message": "..."}
    """
    try:
        mobile = str(mobile).strip()
        if not mobile:
            return {"exists": False, "message": "Mobile number is required."}

        rider = frappe.db.get_value(
            "Rider",
            {"mobile_number": mobile},
            ["name", "status", "is_deleted"],
            as_dict=True
        )

        if not rider:
            return {"exists": False, "message": "No rider account found with this mobile number."}

        if rider.get("is_deleted"):
            return {"exists": False, "message": "This account has already been deactivated."}

        return {"exists": True, "rider_id": rider["name"]}

    except Exception as e:
        frappe.log_error(message=str(e), title="check_rider_by_mobile Error")
        return {"exists": False, "message": "Something went wrong. Please try again."}


@frappe.whitelist(allow_guest=False)
def delete_rider_account(rider_id, reason=""):
    """
    Soft-delete a rider's own account.

    What this does:
      - Sets rider status to "Inactive"  (blocks QR scan, home screen, all features)
      - Takes the rider offline          (is_online = 0, is_active = 0)
      - Clears FCM token                 (stops push notifications immediately)
      - Logs a Comment on the Rider doc  (visible to admin in Frappe desk timeline)

    The record is NOT removed from the database. Admin can reactivate by
    setting status back to "Active" from the Frappe desk.

    API Path: POST /api/method/sindhiapp.rider.rider_api.delete_rider_account

    Parameters (JSON body):
    {
        "rider_id": "RIDER-260407-0001",
        "reason":   "No longer working as a rider"   (optional)
    }

    Response (Success):
    {
        "status": true,
        "message": "Account deactivated successfully. Contact admin to restore access."
    }

    Response (Error):
    {
        "status": false,
        "message": "..."
    }
    """
    try:
        if not rider_id:
            return {"status": False, "message": "rider_id is required"}

        if not frappe.db.exists("Rider", rider_id):
            return {"status": False, "message": "Rider not found"}

        rider_doc = frappe.get_doc("Rider", rider_id)

        # Suspended riders must contact admin — cannot self-delete
        if rider_doc.status == "Suspended":
            return {
                "status": False,
                "message": "Your account is suspended. Please contact admin."
            }

        # Already deleted (Inactive by self-request) — idempotent response
        if rider_doc.status == "Inactive":
            return {
                "status": False,
                "message": "Your account is already deactivated. Contact admin to restore access."
            }

        deletion_reason = reason.strip() if reason else "No reason provided"

        # ── Soft-delete actions ──────────────────────────────────────────────
        rider_doc.status          = "Inactive"
        rider_doc.is_online       = 0
        rider_doc.is_active       = 0                      # clear attendance active flag
        rider_doc.fcm_token       = ""                     # stop push notifications
        rider_doc.is_deleted      = 1
        rider_doc.deleted_at      = frappe.utils.now()
        rider_doc.deleted_reason  = deletion_reason
        rider_doc.save(ignore_permissions=True)

        # ── Audit trail: Comment visible in Frappe desk timeline ─────────────
        frappe.get_doc({
            "doctype": "Comment",
            "comment_type": "Comment",
            "reference_doctype": "Rider",
            "reference_name": rider_id,
            "content": (
                f"<b>Account Self-Deletion Request</b><br>"
                f"Rider requested account deletion on {frappe.utils.now()}.<br>"
                f"Reason: {frappe.utils.escape_html(deletion_reason)}<br>"
                f"Status changed to: Inactive (soft delete)"
            )
        }).insert(ignore_permissions=True)

        frappe.db.commit()

        frappe.logger().info(
            f"Rider {rider_id} self-deleted account. Reason: {deletion_reason}"
        )

        return {
            "status": True,
            "message": "Account deactivated successfully. Contact admin to restore access."
        }

    except Exception as e:
        frappe.log_error(message=str(e), title="Delete Rider Account Error")
        return {"status": False, "message": "Failed to deactivate account. Please try again."}
