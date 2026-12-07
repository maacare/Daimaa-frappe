"""
Rider Onboarding - SCREEN 4: Bank Details (FINAL SUBMISSION)
API Endpoint: POST /api/rider/screen-4/bank-details

This API saves bank details in Step 4 of the onboarding process.
This is the FINAL step - once submitted, is_submitted flag is set.
"""

import frappe
import json
from datetime import date


def validate_ifsc_code(ifsc_code):
    """
    Validate IFSC code format
    Requirements: Exactly 11 characters (Indian format: AAAA0000AAA)
    """
    ifsc_clean = str(ifsc_code).replace(" ", "").upper()
    if len(ifsc_clean) != 11:
        return False, "Invalid IFSC code format (must be exactly 11 characters)"
    return True, ""


def validate_account_number(account_number):
    """
    Validate account number format
    Requirements: 9-18 digits
    """
    account_clean = str(account_number).replace(" ", "")
    if not (9 <= len(account_clean) <= 18):
        return False, "Account number must be 9-18 characters"
    return True, ""


def validate_file_upload(file_url, field_name="Document"):
    """
    Validate file upload
    Requirements: PNG / JPG / JPEG only
    """
    if not file_url:
        return False, f"{field_name} file is required"

    file_ext = file_url.split('.')[-1].lower()
    if file_ext not in ['png', 'jpg', 'jpeg']:
        return False, f"{field_name}: Only PNG/JPG files allowed (uploaded: .{file_ext})"

    return True, ""


@frappe.whitelist()
def save_bank_details(rider_id, account_holder_name, bank_name, account_number,
                     ifsc_code, cancelled_cheque):
    """
    SCREEN 4: Save Bank Details (FINAL SUBMISSION)

    API Path: POST /api/rider/screen-4/bank-details

    Parameters (JSON body):
    {
        "rider_id": "RIDER-26-04-08-0001",
        "account_holder_name": "John Doe",
        "bank_name": "HDFC Bank",
        "account_number": "123456789012345",
        "ifsc_code": "HDFC0001234",
        "cancelled_cheque": "/files/cheque.jpg"
    }

    Response (Success - FINAL SUBMISSION):
    {
        "type": "success",
        "message": "Onboarding submitted successfully for verification",
        "rider_id": "RIDER-26-04-08-0001",
        "step": 4,
        "is_submitted": 1,
        "status": "pending_verification",
        "joining_date": "2026-04-08"
    }

    Response (Error):
    {
        "type": "error",
        "message": "Error message here"
    }
    """
    try:
        # Step 1: Validate rider exists
        if not frappe.db.exists("Rider", rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })

        # Step 2: Get rider document and validate all previous steps are completed
        rider_doc = frappe.get_doc("Rider", rider_id)

        missing_steps = []
        if not rider_doc.is_personal_completed:
            missing_steps.append("Step 1 - Personal Details")
        if not rider_doc.is_identity_completed:
            missing_steps.append("Step 2 - Identity Verification")
        if not rider_doc.is_vehicle_completed:
            missing_steps.append("Step 3 - Vehicle Information")

        if missing_steps:
            return json.dumps({
                "type": "error",
                "message": f"Please complete the following steps before submitting: {', '.join(missing_steps)}"
            })

        # Step 3: Check if already submitted (prevent re-submission)
        # if rider_doc.is_submitted:
        #     return json.dumps({
        #         "type": "error",
        #         "message": "Onboarding already submitted. You cannot resubmit."
        #     })

        # Step 4: Validate account number
        is_valid, error_msg = validate_account_number(account_number)
        if not is_valid:
            return json.dumps({
                "type": "error",
                "message": f"Invalid account number: {error_msg}"
            })

        # Step 5: Validate IFSC code
        is_valid, error_msg = validate_ifsc_code(ifsc_code)
        if not is_valid:
            return json.dumps({
                "type": "error",
                "message": error_msg
            })

        # Step 6: Validate cancelled cheque file
        is_valid, error_msg = validate_file_upload(cancelled_cheque, "Cancelled Cheque")
        if not is_valid:
            return json.dumps({
                "type": "error",
                "message": error_msg
            })

        # Step 7: Delete existing bank records to prevent duplicates
        frappe.db.delete("Rider Bank Details", {"rider_id": rider_id})

        # Step 8: Create bank details record
        bank_doc = frappe.get_doc({
            "doctype": "Rider Bank Details",
            "rider_id": rider_id,
            "account_holder_name": account_holder_name,
            "bank_name": bank_name,
            "account_number": account_number,
            "ifsc_code": ifsc_code.upper(),
            "cancelled_cheque": cancelled_cheque
        }).insert(ignore_permissions=True)

        # Step 9: Create bank document record in Rider Documents
        frappe.db.delete("Rider Documents", {
            "rider_id": rider_id,
            "document_type": "Bank Cancelled Cheque"
        })

        bank_document = frappe.get_doc({
            "doctype": "Rider Documents",
            "rider_id": rider_id,
            "document_type": "Bank Cancelled Cheque",
            "document_number": account_number,
            "file_url": cancelled_cheque,
            "file_url_secondary": "",
            "status": "Pending"
        }).insert(ignore_permissions=True)

        # Step 10: Mark bank as completed
        rider_doc.is_bank_completed = 1
        rider_doc.save(ignore_permissions=True)
        frappe.db.commit()

        # Step 11: Return success response with submission confirmation
        return json.dumps({
            "type": "success",
            "message": "Onboarding submitted successfully for verification",
            "rider_id": rider_id,
            "step": 4,
            "is_submitted": 1,
            "status": "pending_verification",
            "joining_date": str(date.today()),
            "account_number": account_number
        })

    except Exception as e:
        frappe.log_error(
            title="Rider Onboarding - Screen 4 Failed",
            message=f"Error saving bank details for rider {rider_id}: {str(e)}"
        )
        return json.dumps({
            "type": "error",
            "message": "Failed to submit onboarding",
            "error_details": str(e) if frappe.conf.developer_mode else "Contact support"
        })


@frappe.whitelist()
def get_bank_details(rider_id):
    """
    SCREEN 4 - RESUME: Get current bank details (for resuming onboarding)

    API Path: GET /api/rider/screen-4/bank-details?rider_id=RIDER-26-04-08-0001

    Response (Success):
    {
        "type": "success",
        "rider_id": "RIDER-26-04-08-0001",
        "account_holder_name": "John Doe",
        "bank_name": "HDFC Bank",
        "account_number": "123456789012345",
        "ifsc_code": "HDFC0001234",
        "cancelled_cheque": "/files/cheque.jpg",
        "cheque_status": "Pending",
        "is_submitted": 0,
        "is_completed": 0,
        "step": 4
    }
    """
    try:
        if not frappe.db.exists("Rider", rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })

        # Get bank details for this rider
        bank_details = frappe.get_list("Rider Bank Details",
            filters={"rider_id": rider_id},
            fields=["account_holder_name", "bank_name", "account_number", "ifsc_code", "cancelled_cheque"]
        )

        # Get bank document status
        bank_documents = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id, "document_type": "Bank Cancelled Cheque"},
            fields=["file_url", "status"]
        )

        response_data = {
            "type": "success",
            "rider_id": rider_id,
            "account_holder_name": "",
            "bank_name": "",
            "account_number": "",
            "ifsc_code": "",
            "cancelled_cheque": "",
            "cheque_status": "Not Uploaded",
            "is_submitted": 0,
            "is_completed": 0,
            "step": 4
        }

        # Populate response with bank details
        if bank_details:
            detail = bank_details[0]
            response_data["account_holder_name"] = detail['account_holder_name'] or ""
            response_data["bank_name"] = detail['bank_name'] or ""
            response_data["account_number"] = detail['account_number'] or ""
            response_data["ifsc_code"] = detail['ifsc_code'] or ""
            response_data["cancelled_cheque"] = detail['cancelled_cheque'] or ""

        # Populate document status
        if bank_documents:
            doc = bank_documents[0]
            response_data["cheque_status"] = doc['status'] or "Pending"

        # Check if step is completed and submitted
        rider_doc = frappe.get_doc("Rider", rider_id)
        response_data["is_completed"] = rider_doc.is_bank_completed or 0
        response_data["is_submitted"] = rider_doc.is_submitted or 0

        return json.dumps(response_data)

    except Exception as e:
        frappe.log_error(
            title="Get Bank Details Failed",
            message=f"Error retrieving bank details for rider {rider_id}: {str(e)}"
        )
        return json.dumps({
            "type": "error",
            "message": "Failed to retrieve bank details"
        })
