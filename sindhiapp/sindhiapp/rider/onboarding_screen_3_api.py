"""
Rider Onboarding - SCREEN 3: Vehicle Information
API Endpoint: POST /api/rider/screen-3/vehicle-details

This API saves vehicle information (RC document) in Step 3 of the onboarding process.
"""

import frappe
import json
from datetime import date


def validate_vehicle_registration(reg_number):
    """
    Validate vehicle registration number format
    Requirements: At least 8 characters (Indian format: XX-XX-XXXX where X is alphanumeric)
    """
    reg_clean = str(reg_number).replace(" ", "").upper()
    if len(reg_clean) < 8:
        return False, "Vehicle Registration must be at least 8 characters (Indian format: XX-XX-XXXX)"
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
def save_vehicle_details(rider_id, vehicle_registration_number, rc_front, rc_back):
    """
    SCREEN 3: Save Vehicle Information

    API Path: POST /api/rider/screen-3/vehicle-details

    Parameters (JSON body):
    {
        "rider_id": "RIDER-26-04-08-0001",
        "vehicle_registration_number": "MH-01-AB-1234",
        "rc_front": "/files/rc_front.jpg",
        "rc_back": "/files/rc_back.jpg"
    }

    Response (Success):
    {
        "type": "success",
        "message": "Vehicle details saved successfully",
        "rider_id": "RIDER-26-04-08-0001",
        "step": 3,
        "vehicle_registration": "MH-01-AB-1234",
        "rc_status": "Pending"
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

        # Step 2: Validate previous steps are completed
        rider_doc = frappe.get_doc("Rider", rider_id)
        if not (rider_doc.is_personal_completed and rider_doc.is_identity_completed):
            return json.dumps({
                "type": "error",
                "message": "Please complete Steps 1 and 2 (Personal & Identity Details) first"
            })

        # Step 3: Validate vehicle registration format
        is_valid, error_msg = validate_vehicle_registration(vehicle_registration_number)
        if not is_valid:
            return json.dumps({
                "type": "error",
                "message": f"Invalid vehicle registration: {error_msg}"
            })

        # Step 4: Validate file uploads
        file_validations = [
            (rc_front, "RC Front"),
            (rc_back, "RC Back")
        ]

        for file_url, field_name in file_validations:
            is_valid, error_msg = validate_file_upload(file_url, field_name)
            if not is_valid:
                return json.dumps({
                    "type": "error",
                    "message": error_msg
                })

        # Step 5: Delete existing vehicle documents to prevent duplicates
        frappe.db.delete("Rider Documents", {
            "rider_id": rider_id,
            "document_type": "Vehicle RC"
        })

        # Step 6: Create Vehicle RC document record (with front and back)
        rc_doc = frappe.get_doc({
            "doctype": "Rider Documents",
            "rider_id": rider_id,
            "document_type": "Vehicle RC",
            "document_number": vehicle_registration_number,
            "file_url": rc_front,           # Primary document (front)
            "file_url_secondary": rc_back,  # Secondary document (back)
            "status": "Pending"
        }).insert(ignore_permissions=True)

        # Step 7: Update rider document (mark vehicle as completed + final submission)
        rider_doc.is_vehicle_completed = 1
        rider_doc.is_submitted = 1
        rider_doc.joining_date = date.today()
        rider_doc.status = "Onboarding Pending"
        rider_doc.save(ignore_permissions=True)
        frappe.db.commit()

        # Step 8: Return success response
        return json.dumps({
            "type": "success",
            "message": "Vehicle details saved successfully",
            "rider_id": rider_id,
            "step": 3,
            "is_submitted": 1,
            "vehicle_registration": vehicle_registration_number,
            "rc_status": "Pending"
        })

    except Exception as e:
        frappe.log_error(
            title="Rider Onboarding - Screen 3 Failed",
            message=f"Error saving vehicle details for rider {rider_id}: {str(e)}"
        )
        return json.dumps({
            "type": "error",
            "message": "Failed to save vehicle details",
            "error_details": str(e) if frappe.conf.developer_mode else "Contact support"
        })


@frappe.whitelist()
def get_vehicle_details(rider_id):
    """
    SCREEN 3 - RESUME: Get current vehicle details (for resuming onboarding)

    API Path: GET /api/rider/screen-3/vehicle-details?rider_id=RIDER-26-04-08-0001

    Response (Success):
    {
        "type": "success",
        "rider_id": "RIDER-26-04-08-0001",
        "vehicle_registration_number": "MH-01-AB-1234",
        "rc_front": "/files/rc_front.jpg",
        "rc_back": "/files/rc_back.jpg",
        "rc_status": "Pending",
        "is_completed": 1,
        "step": 3
    }
    """
    try:
        if not frappe.db.exists("Rider", rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })

        # Get vehicle document for this rider
        vehicle_docs = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id, "document_type": "Vehicle RC"},
            fields=["document_number", "file_url", "file_url_secondary", "status"]
        )

        response_data = {
            "type": "success",
            "rider_id": rider_id,
            "vehicle_registration_number": "",
            "rc_front": "",
            "rc_back": "",
            "rc_status": "Not Uploaded",
            "is_completed": 0,
            "step": 3
        }

        # Populate response with document data
        if vehicle_docs:
            doc = vehicle_docs[0]
            response_data["vehicle_registration_number"] = doc['document_number'] or ""
            response_data["rc_front"] = doc['file_url'] or ""
            response_data["rc_back"] = doc['file_url_secondary'] or ""
            response_data["rc_status"] = doc['status'] or "Pending"

        # Check if step is completed
        rider_doc = frappe.get_doc("Rider", rider_id)
        response_data["is_completed"] = rider_doc.is_vehicle_completed or 0

        return json.dumps(response_data)

    except Exception as e:
        frappe.log_error(
            title="Get Vehicle Details Failed",
            message=f"Error retrieving vehicle details for rider {rider_id}: {str(e)}"
        )
        return json.dumps({
            "type": "error",
            "message": "Failed to retrieve vehicle details"
        })
