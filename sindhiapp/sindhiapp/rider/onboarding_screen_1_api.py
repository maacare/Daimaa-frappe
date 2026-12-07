"""
Rider Onboarding - SCREEN 1: Personal Details
API Endpoint: POST /api/rider/screen-1/personal-details

This API saves the personal details of a rider in Step 1 of the onboarding process.
It returns is_existing flag to indicate if this is a new or existing rider.
"""

import frappe
import json
import re
from datetime import date
from frappe.model.naming import make_autoname


def validate_email_format(email):
    """Validate email format"""
    if email and "@" not in email:
        return False, "Invalid email format"
    return True, ""


def validate_profile_photo(profile_photo):
    """
    Validate profile photo upload
    Requirements: PNG / JPG only, Max size: 5MB
    """
    if not profile_photo:
        return True, ""  # Optional field

    # Get file extension
    file_ext = profile_photo.split('.')[-1].lower()
    if file_ext not in ['png', 'jpg', 'jpeg']:
        return False, f"Only PNG/JPG files allowed (uploaded: .{file_ext})"

    return True, ""


@frappe.whitelist()
def save_personal_details(rider_id, first_name, last_name, email, phone, full_name, building_flat_no,
                          landmark, city, state, pincode, profile_photo="", existing=0):
    """
    SCREEN 1: Save Personal Details

    API Path: POST /api/rider/screen-1/personal-details

    Parameters (JSON body):
    {
        "rider_id": "RIDER-26-04-08-0001",
        "first_name": "John",
        "last_name": "Doe",
        "email": "john@example.com",
        "phone": "9876543210",
        "full_name": "John Doe",
        "building_flat_no": "101A",
        "landmark": "Near Central Park",
        "city": "New York",
        "state": "NY",
        "pincode": "10001",
        "profile_photo": "/path/to/profile.jpg",
        "existing": 0
    }

    Response (Success):
    {
        "type": "success",
        "message": "Personal details saved successfully",
        "rider_id": "RIDER-26-04-08-0001",
        "is_existing": 0,
        "step": 1,
        "first_name": "John",
        "last_name": "Doe",
        "full_name": "John Doe",
        "email": "john@example.com",
        "phone": "9876543210"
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
                "message": "Rider not found. Please ensure rider is created via login API first."
            })

        # Step 2: Validate email format (if provided)
        if email:
            is_valid, error_msg = validate_email_format(email)
            if not is_valid:
                return json.dumps({
                    "type": "error",
                    "message": error_msg
                })

        # Step 3: Validate profile photo (if provided)
        if profile_photo:
            is_valid, error_msg = validate_profile_photo(profile_photo)
            if not is_valid:
                return json.dumps({
                    "type": "error",
                    "message": f"Profile photo validation failed: {error_msg}"
                })

        # Step 4: Prepare data for update
        update_data = {
            "first_name": first_name or "",
            "last_name": last_name or "",
            "email": email or "",  # SAVE TO EMAIL COLUMN directly
            "mobile_number": phone or "",  # Save phone to mobile_number column
            "full_name": full_name or "",
            "building_flat_no": building_flat_no or "",
            "landmark": landmark or "",
            "city": city or "",
            "state": state or "",
            "pincode": pincode or "",
            "existing": int(existing) if existing else 0,
            "is_personal_completed": 1
        }

        # Step 5: Add profile_photo if provided
        if profile_photo:
            update_data["profile_photo"] = profile_photo

        # Step 6: Use direct database update (more reliable than get_doc.save)
        for field_name, field_value in update_data.items():
            frappe.db.set_value("Rider", rider_id, field_name, field_value, update_modified=False)

        # Commit all changes
        frappe.db.commit()

        # Step 7: Rename rider document to {FirstName}-RDR-YYMMDD-#### if not already renamed
        first_name_clean = re.sub(r'[^A-Za-z0-9]', '', (first_name or "").strip().split()[0]) if first_name else ""
        if first_name_clean and not rider_id.startswith(first_name_clean + "-RDR-"):
            try:
                creation_dt = frappe.db.get_value("Rider", rider_id, "creation")
                if hasattr(creation_dt, 'strftime'):
                    date_str = creation_dt.strftime("%y%m%d")
                else:
                    date_str = str(creation_dt)[2:10].replace("-", "")
                prefix = f"{first_name_clean}-RDR-{date_str}-"
                new_rider_id = make_autoname(prefix + ".####")
                frappe.rename_doc("Rider", rider_id, new_rider_id, force=True)
                rider_id = new_rider_id
            except Exception as rename_err:
                frappe.log_error(
                    title="Rider ID Rename Failed",
                    message=f"Could not rename rider {rider_id}: {str(rename_err)}"
                )

        # Step 8: Get the saved existing flag for response
        existing_flag = frappe.db.get_value("Rider", rider_id, "existing")

        # Step 9: Return success response
        return json.dumps({
            "type": "success",
            "message": "Personal details saved successfully",
            "rider_id": rider_id,
            "is_existing": existing_flag,
            "step": 1,
            "first_name": first_name,
            "last_name": last_name,
            "full_name": full_name,
            "email": email,
            "phone": phone
        })

    except Exception as e:
        frappe.log_error(
            title="Rider Onboarding - Screen 1 Failed",
            message=f"Error saving personal details for rider {rider_id}: {str(e)}\nData: first_name={first_name}, last_name={last_name}, email={email}, phone={phone}, full_name={full_name}"
        )
        return json.dumps({
            "type": "error",
            "message": "Failed to save personal details",
            "error_details": str(e) if frappe.conf.developer_mode else "Contact support"
        })


@frappe.whitelist()
def get_personal_details(rider_id):
    """
    SCREEN 1 - RESUME: Get current personal details (for resuming onboarding)

    API Path: GET /api/rider/screen-1/personal-details?rider_id=RIDER-26-04-08-0001

    Response (Success):
    {
        "type": "success",
        "rider_id": "RIDER-26-04-08-0001",
        "first_name": "John",
        "last_name": "Doe",
        "email": "john@example.com",
        "phone": "9876543210",
        "full_name": "John Doe",
        "building_flat_no": "101A",
        "landmark": "Near Central Park",
        "city": "New York",
        "state": "NY",
        "pincode": "10001",
        "profile_photo": "/path/to/profile.jpg",
        "is_completed": 1,
        "step": 1
    }
    """
    try:
        if not frappe.db.exists("Rider", rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })

        rider_doc = frappe.get_doc("Rider", rider_id)

        return json.dumps({
            "type": "success",
            "rider_id": rider_id,
            "first_name": rider_doc.first_name or "",
            "last_name": rider_doc.last_name or "",
            "email": rider_doc.email or "",
            "phone": rider_doc.mobile_number or "",  # Fetch from mobile_number column
            "full_name": rider_doc.full_name or "",
            "building_flat_no": rider_doc.building_flat_no or "",
            "landmark": rider_doc.landmark or "",
            "city": rider_doc.city or "",
            "state": rider_doc.state or "",
            "pincode": rider_doc.pincode or "",
            "profile_photo": rider_doc.profile_photo or "",
            "is_completed": rider_doc.is_personal_completed or 0,
            "step": 1
        })

    except Exception as e:
        frappe.log_error(
            title="Get Personal Details Failed",
            message=f"Error retrieving personal details for rider {rider_id}: {str(e)}"
        )
        return json.dumps({
            "type": "error",
            "message": "Failed to retrieve personal details"
        })
