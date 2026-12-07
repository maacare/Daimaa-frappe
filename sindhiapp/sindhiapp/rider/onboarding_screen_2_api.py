"""
Rider Onboarding - SCREEN 2: Identity Verification
API Endpoint: POST /api/rider/screen-2/identity-details

This API saves identity verification documents (Aadhaar & Driving License) in Step 2 of the onboarding process.
"""

import frappe
import json


def validate_aadhaar_number(aadhaar):
    """
    Validate Aadhaar format
    Requirements: Exactly 12 digits
    """
    aadhaar_clean = str(aadhaar).replace(" ", "").replace("-", "")
    if len(aadhaar_clean) != 12:
        return False, "Aadhaar must be exactly 12 digits"
    if not aadhaar_clean.isdigit():
        return False, "Aadhaar must contain only numbers"
    return True, ""


def validate_driving_license(dl_number):
    """
    Validate Driving License format
    Requirements: At least 10 characters
    """
    dl_clean = str(dl_number).replace(" ", "").upper()
    if len(dl_clean) < 10:
        return False, "Driving License must be at least 10 characters"
    return True, ""


def validate_file_upload(file_url, field_name="Document"):
    """
    Validate file upload
    Requirements: PNG / JPG / JPEG only, Max size: 5MB
    """
    if not file_url:
        return False, f"{field_name} file is required"

    file_ext = file_url.split('.')[-1].lower()
    if file_ext not in ['png', 'jpg', 'jpeg']:
        return False, f"{field_name}: Only PNG/JPG files allowed (uploaded: .{file_ext})"

    return True, ""


@frappe.whitelist()
def save_identity_details(rider_id, aadhaar_number, aadhaar_front, aadhaar_back,
                         driving_license_number, driving_license_photo):
    """
    SCREEN 2: Save Identity Verification Documents

    API Path: POST /api/rider/screen-2/identity-details

    Parameters (JSON body):
    {
        "rider_id": "RIDER-26-04-08-0001",
        "aadhaar_number": "123456789012",
        "aadhaar_front": "/files/aadhaar_front.jpg",
        "aadhaar_back": "/files/aadhaar_back.jpg",
        "driving_license_number": "DL1234567890",
        "driving_license_photo": "/files/dl_photo.jpg"
    }

    Response (Success):
    {
        "type": "success",
        "message": "Identity documents saved successfully",
        "rider_id": "RIDER-26-04-08-0001",
        "step": 2,
        "documents_saved": ["Aadhaar", "Driving License"],
        "aadhaar_status": "Pending",
        "dl_status": "Pending"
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

        # Step 2: Validate Step 1 is completed
        rider_doc = frappe.get_doc("Rider", rider_id)
        if not rider_doc.is_personal_completed:
            return json.dumps({
                "type": "error",
                "message": "Please complete Step 1 (Personal Details) first"
            })

        # Step 3: Validate Aadhaar number format
        is_valid, error_msg = validate_aadhaar_number(aadhaar_number)
        if not is_valid:
            return json.dumps({
                "type": "error",
                "message": f"Invalid Aadhaar number: {error_msg}"
            })

        # Step 4: Validate Driving License format
        is_valid, error_msg = validate_driving_license(driving_license_number)
        if not is_valid:
            return json.dumps({
                "type": "error",
                "message": f"Invalid Driving License: {error_msg}"
            })

        # Step 5: Validate file uploads
        file_validations = [
            (aadhaar_front, "Aadhaar Front"),
            (aadhaar_back, "Aadhaar Back"),
            (driving_license_photo, "Driving License Photo")
        ]

        for file_url, field_name in file_validations:
            is_valid, error_msg = validate_file_upload(file_url, field_name)
            if not is_valid:
                return json.dumps({
                    "type": "error",
                    "message": error_msg
                })

        # Step 6: Delete existing documents to prevent duplicates
        frappe.db.delete("Rider Documents", {
            "rider_id": rider_id,
            "document_type": ["in", ["Aadhaar", "Driving License"]]
        })

        # Step 7: Create Aadhaar document record (with front and back)
        aadhaar_doc = frappe.get_doc({
            "doctype": "Rider Documents",
            "rider_id": rider_id,
            "document_type": "Aadhaar",
            "document_number": aadhaar_number,
            "file_url": aadhaar_front,           # Primary document (front)
            "file_url_secondary": aadhaar_back,  # Secondary document (back)
            "status": "Pending"
        }).insert(ignore_permissions=True)

        # Step 8: Create Driving License document record
        dl_doc = frappe.get_doc({
            "doctype": "Rider Documents",
            "rider_id": rider_id,
            "document_type": "Driving License",
            "document_number": driving_license_number,
            "file_url": driving_license_photo,   # Primary document
            "file_url_secondary": "",            # Not applicable for DL
            "status": "Pending"
        }).insert(ignore_permissions=True)

        # Step 9: Update rider document (mark identity as completed)
        rider_doc.is_identity_completed = 1
        rider_doc.save(ignore_permissions=True)
        frappe.db.commit()

        # Step 10: Return success response
        return json.dumps({
            "type": "success",
            "message": "Identity documents saved successfully",
            "rider_id": rider_id,
            "step": 2,
            "documents_saved": ["Aadhaar", "Driving License"],
            "aadhaar_number": aadhaar_number,
            "aadhaar_status": "Pending",
            "dl_number": driving_license_number,
            "dl_status": "Pending"
        })

    except Exception as e:
        frappe.log_error(
            title="Rider Onboarding - Screen 2 Failed",
            message=f"Error saving identity details for rider {rider_id}: {str(e)}"
        )
        return json.dumps({
            "type": "error",
            "message": "Failed to save identity documents",
            "error_details": str(e) if frappe.conf.developer_mode else "Contact support"
        })


@frappe.whitelist()
def get_identity_details(rider_id):
    """
    SCREEN 2 - RESUME: Get current identity details (for resuming onboarding)

    API Path: GET /api/rider/screen-2/identity-details?rider_id=RIDER-26-04-08-0001

    Response (Success):
    {
        "type": "success",
        "rider_id": "RIDER-26-04-08-0001",
        "aadhaar_number": "123456789012",
        "aadhaar_front": "/files/aadhaar_front.jpg",
        "aadhaar_back": "/files/aadhaar_back.jpg",
        "aadhaar_status": "Pending",
        "driving_license_number": "DL1234567890",
        "driving_license_photo": "/files/dl_photo.jpg",
        "dl_status": "Pending",
        "is_completed": 1,
        "step": 2
    }
    """
    try:
        if not frappe.db.exists("Rider", rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })

        # Get all identity documents for this rider
        documents = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id, "document_type": ["in", ["Aadhaar", "Driving License"]]},
            fields=["document_type", "document_number", "file_url", "file_url_secondary", "status"]
        )

        response_data = {
            "type": "success",
            "rider_id": rider_id,
            "aadhaar_number": "",
            "aadhaar_front": "",
            "aadhaar_back": "",
            "aadhaar_status": "Not Uploaded",
            "driving_license_number": "",
            "driving_license_photo": "",
            "dl_status": "Not Uploaded",
            "is_completed": 0,
            "step": 2
        }

        # Populate response with document data
        for doc in documents:
            if doc['document_type'] == 'Aadhaar':
                response_data["aadhaar_number"] = doc['document_number'] or ""
                response_data["aadhaar_front"] = doc['file_url'] or ""
                response_data["aadhaar_back"] = doc['file_url_secondary'] or ""
                response_data["aadhaar_status"] = doc['status'] or "Pending"
            elif doc['document_type'] == 'Driving License':
                response_data["driving_license_number"] = doc['document_number'] or ""
                response_data["driving_license_photo"] = doc['file_url'] or ""
                response_data["dl_status"] = doc['status'] or "Pending"

        # Check if step is completed
        rider_doc = frappe.get_doc("Rider", rider_id)
        response_data["is_completed"] = rider_doc.is_identity_completed or 0

        return json.dumps(response_data)

    except Exception as e:
        frappe.log_error(
            title="Get Identity Details Failed",
            message=f"Error retrieving identity details for rider {rider_id}: {str(e)}"
        )
        return json.dumps({
            "type": "error",
            "message": "Failed to retrieve identity details"
        })
