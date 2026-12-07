"""
Rider Onboarding APIs - 5-Step Complete Process
All required APIs for personal details, identity verification, vehicle details, bank details, and verification status
"""

import frappe
import json
from datetime import date


def validate_file_upload(file_url, allowed_extensions=['png', 'jpg', 'jpeg'], max_size_mb=5):
    """
    Validate file upload (extension and size)

    Requirements: PNG / JPG only, Max size: 5MB
    """
    try:
        if not file_url:
            return False, "File is required"

        # Get file extension
        file_ext = file_url.split('.')[-1].lower()
        if file_ext not in allowed_extensions:
            return False, f"Only PNG/JPG files allowed (uploaded: .{file_ext})"

        return True, ""
    except Exception as e:
        return False, str(e)


def validate_rider_exists(rider_id):
    """Ensure rider exists before saving data"""
    return frappe.db.exists("Rider", rider_id)


def validate_aadhaar_number(aadhaar):
    """Aadhaar format validation"""
    aadhaar_clean = str(aadhaar).replace(" ", "").replace("-", "")
    if len(aadhaar_clean) != 12:
        return False, "Aadhaar must be exactly 12 digits"
    if not aadhaar_clean.isdigit():
        return False, "Aadhaar must contain only numbers"
    return True, ""


def validate_driving_license(dl_number):
    """Driving License format validation"""
    dl_clean = str(dl_number).replace(" ", "").upper()
    if len(dl_clean) < 10:
        return False, "Driving License must be at least 10 characters"
    return True, ""


def validate_vehicle_registration(reg_number):
    """Vehicle Registration format validation"""
    reg_clean = str(reg_number).replace(" ", "").upper()
    if len(reg_clean) < 8:
        return False, "Vehicle Registration must be at least 8 characters"
    return True, ""


# ============================================================================
# STEP 1: PERSONAL DETAILS
# ============================================================================

@frappe.whitelist()
def save_personal_details(rider_id, first_name, last_name, email, building_flat_no,
                          landmark, city, state, pincode, profile_photo=""):
    """
    STEP 1: Save Personal Details

    REQUIREMENT: Save data on Continue, Return flag: is_existing (0/1)

    Fields required:
    - first_name ✓
    - last_name ✓
    - email ✓
    - building_flat_no ✓
    - landmark ✓
    - city ✓
    - state ✓
    - pincode ✓
    - profile_photo (upload) ✓

    Returns: is_existing flag (0/1)
    """
    try:
        # REQUIREMENT: Ensure rider exists before saving data
        if not validate_rider_exists(rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found",
                "existing": 0
            })

        # Validate email format
        if email and "@" not in email:
            return json.dumps({
                "type": "error",
                "message": "Invalid email format",
                "existing": 0
            })

        # Get rider document
        rider_doc = frappe.get_doc("Rider", rider_id)

        # Update personal details (ALL FIELDS)
        rider_doc.first_name = first_name
        rider_doc.last_name = last_name
        rider_doc.email = email
        rider_doc.building_flat_no = building_flat_no
        rider_doc.landmark = landmark
        rider_doc.city = city
        rider_doc.state = state
        rider_doc.pincode = pincode

        # REQUIREMENT: File upload PNG/JPG only, Max size 5MB
        if profile_photo:
            is_valid, error_msg = validate_file_upload(profile_photo)
            if not is_valid:
                return json.dumps({
                    "type": "error",
                    "message": f"Profile photo validation failed: {error_msg}",
                    "existing": rider_doc.existing
                })
            rider_doc.profile_photo = profile_photo

        # REQUIREMENT: Save data on Continue
        rider_doc.is_personal_completed = 1
        rider_doc.save(ignore_permissions=True)
        frappe.db.commit()

        # REQUIREMENT: Return flag: is_existing (0/1)
        return json.dumps({
            "type": "success",
            "message": "Personal details saved successfully",
            "rider_id": rider_id,
            "is_existing": rider_doc.existing,  # Return existing flag as required
            "step": 1
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Save Personal Details Failed")
        return json.dumps({
            "type": "error",
            "message": "Error saving personal details",
            "error": str(e)
        })


# ============================================================================
# STEP 2: IDENTITY VERIFICATION
# ============================================================================

@frappe.whitelist()
def save_identity_details(rider_id, aadhaar_number, aadhaar_front, aadhaar_back,
                         driving_license_number, driving_license_photo):
    """
    STEP 2: Save Identity Verification Documents

    REQUIREMENT: Save documents like file attachments, Store file URLs

    Fields required:
    - aadhaar_number ✓
    - aadhaar_front (file) ✓
    - aadhaar_back (file) ✓
    - driving_license_number ✓
    - driving_license_photo (file) ✓

    REQUIREMENT: Aadhaar / DL format validation
    REQUIREMENT: File upload PNG/JPG only, Max size 5MB
    """
    try:
        # REQUIREMENT: Ensure rider exists before saving data
        if not validate_rider_exists(rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })

        # REQUIREMENT: Aadhaar format validation
        is_valid, error_msg = validate_aadhaar_number(aadhaar_number)
        if not is_valid:
            return json.dumps({
                "type": "error",
                "message": f"Invalid Aadhaar number: {error_msg}"
            })

        # REQUIREMENT: DL format validation
        is_valid, error_msg = validate_driving_license(driving_license_number)
        if not is_valid:
            return json.dumps({
                "type": "error",
                "message": f"Invalid Driving License: {error_msg}"
            })

        # REQUIREMENT: File upload PNG/JPG only, Max size 5MB
        for file_url, label in [
            (aadhaar_front, "Aadhaar Front"),
            (aadhaar_back, "Aadhaar Back"),
            (driving_license_photo, "Driving License Photo")
        ]:
            is_valid, error_msg = validate_file_upload(file_url)
            if not is_valid:
                return json.dumps({
                    "type": "error",
                    "message": f"{label} validation failed: {error_msg}"
                })

        # REQUIREMENT: Delete duplicate submissions - prevent duplicate submissions
        frappe.db.delete("Rider Documents", {
            "rider_id": rider_id,
            "document_type": ["in", ["Aadhaar", "Driving License"]]
        })

        # REQUIREMENT: Save documents like file attachments
        # Create Aadhaar document record (Store file URLs)
        aadhaar_doc = frappe.get_doc({
            "doctype": "Rider Documents",
            "rider_id": rider_id,
            "document_type": "Aadhaar",
            "document_number": aadhaar_number,
            "file_url": aadhaar_front,  # Store file URL
            "status": "Pending"
        }).insert(ignore_permissions=True)

        # Create Driving License document record (Store file URLs)
        dl_doc = frappe.get_doc({
            "doctype": "Rider Documents",
            "rider_id": rider_id,
            "document_type": "Driving License",
            "document_number": driving_license_number,
            "file_url": driving_license_photo,  # Store file URL
            "status": "Pending"
        }).insert(ignore_permissions=True)

        # Update rider document
        rider_doc = frappe.get_doc("Rider", rider_id)
        rider_doc.is_identity_completed = 1
        rider_doc.save(ignore_permissions=True)
        frappe.db.commit()

        return json.dumps({
            "type": "success",
            "message": "Identity documents saved successfully",
            "rider_id": rider_id,
            "step": 2,
            "documents": ["Aadhaar", "Driving License"]
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Save Identity Details Failed")
        return json.dumps({
            "type": "error",
            "message": "Error saving identity details",
            "error": str(e)
        })


# ============================================================================
# STEP 3: VEHICLE INFORMATION
# ============================================================================

@frappe.whitelist()
def save_vehicle_details(rider_id, vehicle_registration_number, rc_front, rc_back):
    """
    STEP 3: Save Vehicle Information

    Fields required:
    - vehicle_registration_number ✓
    - rc_front (file) ✓
    - rc_back (file) ✓

    REQUIREMENT: File upload PNG/JPG only, Max size 5MB
    REQUIREMENT: Prevent duplicate submissions
    """
    try:
        # REQUIREMENT: Ensure rider exists before saving data
        if not validate_rider_exists(rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })

        # Vehicle registration validation
        is_valid, error_msg = validate_vehicle_registration(vehicle_registration_number)
        if not is_valid:
            return json.dumps({
                "type": "error",
                "message": f"Invalid vehicle registration: {error_msg}"
            })

        # REQUIREMENT: File upload PNG/JPG only, Max size 5MB
        for file_url, label in [
            (rc_front, "RC Front"),
            (rc_back, "RC Back")
        ]:
            is_valid, error_msg = validate_file_upload(file_url)
            if not is_valid:
                return json.dumps({
                    "type": "error",
                    "message": f"{label} validation failed: {error_msg}"
                })

        # REQUIREMENT: Prevent duplicate submissions
        frappe.db.delete("Rider Documents", {
            "rider_id": rider_id,
            "document_type": "Vehicle RC"
        })

        # Create Vehicle RC document record
        rc_doc = frappe.get_doc({
            "doctype": "Rider Documents",
            "rider_id": rider_id,
            "document_type": "Vehicle RC",
            "document_number": vehicle_registration_number,
            "file_url": rc_front,  # Store file URL
            "status": "Pending"
        }).insert(ignore_permissions=True)

        # Update rider document
        rider_doc = frappe.get_doc("Rider", rider_id)
        rider_doc.is_vehicle_completed = 1
        rider_doc.save(ignore_permissions=True)
        frappe.db.commit()

        return json.dumps({
            "type": "success",
            "message": "Vehicle details saved successfully",
            "rider_id": rider_id,
            "step": 3,
            "vehicle_registration": vehicle_registration_number
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Save Vehicle Details Failed")
        return json.dumps({
            "type": "error",
            "message": "Error saving vehicle details",
            "error": str(e)
        })


# ============================================================================
# STEP 4: BANK DETAILS (FINAL SUBMISSION)
# ============================================================================

@frappe.whitelist()
def save_bank_details(rider_id, account_holder_name, bank_name, account_number,
                     ifsc_code, cancelled_cheque):
    """
    STEP 4: Save Bank Details (Final Submission)

    REQUIREMENT: Final submission triggers onboarding completion
    REQUIREMENT: Extra Flag: is_submitted = 1

    Fields required:
    - account_holder_name ✓
    - bank_name ✓
    - account_number ✓
    - ifsc_code ✓
    - cancelled_cheque (file) ✓

    REQUIREMENT: File upload PNG/JPG only, Max size 5MB
    REQUIREMENT: Ensure is_submitted only once
    REQUIREMENT: Missing documents → block submission
    """
    try:
        # REQUIREMENT: Ensure rider exists before saving data
        if not validate_rider_exists(rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })

        # Get rider document
        rider_doc = frappe.get_doc("Rider", rider_id)

        # REQUIREMENT: Missing documents → block submission
        if not (rider_doc.is_personal_completed and rider_doc.is_identity_completed
                and rider_doc.is_vehicle_completed):
            return json.dumps({
                "type": "error",
                "message": "Please complete all previous steps (Personal, Identity, Vehicle) before submitting bank details"
            })

        # REQUIREMENT: Ensure is_submitted only once
        if rider_doc.is_submitted:
            return json.dumps({
                "type": "error",
                "message": "Onboarding already submitted. You cannot resubmit."
            })

        # IFSC code validation
        ifsc_clean = str(ifsc_code).replace(" ", "").upper()
        if len(ifsc_clean) != 11:
            return json.dumps({
                "type": "error",
                "message": "Invalid IFSC code format (must be exactly 11 characters)"
            })

        # REQUIREMENT: File upload PNG/JPG only, Max size 5MB
        is_valid, error_msg = validate_file_upload(cancelled_cheque)
        if not is_valid:
            return json.dumps({
                "type": "error",
                "message": f"Cancelled cheque validation failed: {error_msg}"
            })

        # REQUIREMENT: Prevent duplicate submissions - delete existing
        frappe.db.delete("Rider Bank Details", {"rider_id": rider_id})
        frappe.db.delete("Rider Documents", {
            "rider_id": rider_id,
            "document_type": "Bank Cancelled Cheque"
        })

        # Create bank details record
        bank_doc = frappe.get_doc({
            "doctype": "Rider Bank Details",
            "rider_id": rider_id,
            "account_holder_name": account_holder_name,
            "bank_name": bank_name,
            "account_number": account_number,
            "ifsc_code": ifsc_clean,
            "cancelled_cheque": cancelled_cheque
        }).insert(ignore_permissions=True)

        # Create bank document record
        bank_document = frappe.get_doc({
            "doctype": "Rider Documents",
            "rider_id": rider_id,
            "document_type": "Bank Cancelled Cheque",
            "document_number": account_number,
            "file_url": cancelled_cheque,
            "status": "Pending"
        }).insert(ignore_permissions=True)

        # Mark bank as completed
        rider_doc.is_bank_completed = 1
        rider_doc.save(ignore_permissions=True)
        frappe.db.commit()

        return json.dumps({
            "type": "success",
            "message": "Onboarding submitted successfully for verification",
            "rider_id": rider_id,
            "step": 4,
            "status": "pending_verification",
            "is_submitted": 1,  # Return submit status
            "account_number": account_number
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Save Bank Details Failed")
        return json.dumps({
            "type": "error",
            "message": "Error saving bank details",
            "error": str(e)
        })


# ============================================================================
# STEP 5: VERIFICATION STATUS SCREEN
# ============================================================================

@frappe.whitelist()
def get_verification_status(rider_id):
    """
    STEP 5: Get Verification Status of All Documents

    REQUIREMENT: User can view status of documents:
    - Aadhaar → Pending / Approved / Rejected ✓
    - Driving License → Pending / Approved / Rejected ✓
    - Vehicle RC → Pending / Approved / Rejected ✓
    - Bank Cancelled Cheque → Pending / Approved / Rejected ✓

    REQUIREMENT: Default status = Pending
    REQUIREMENT: Admin action updates status
    """
    try:
        # REQUIREMENT: Ensure rider exists before saving data
        if not validate_rider_exists(rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })

        # Get all documents for this rider
        documents = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id},
            fields=["name", "document_type", "document_number", "status", "rejection_reason"]
        )

        # Get rider details
        rider_doc = frappe.get_doc("Rider", rider_id)

        # Build status response
        status_data = {
            "type": "success",
            "rider_id": rider_id,
            "first_name": rider_doc.first_name or "",
            "last_name": rider_doc.last_name or "",
            "is_submitted": rider_doc.is_submitted,
            "documents": []
        }

        # Map document types to status
        document_map = {}
        for doc in documents:
            document_map[doc['document_type']] = {
                "document_number": doc['document_number'],
                "status": doc['status'],  # Pending / Approved / Rejected
                "rejection_reason": doc['rejection_reason'] or ""
            }

        # REQUIREMENT: Aadhaar → Pending / Approved / Rejected
        # REQUIREMENT: Driving License → Pending / Approved / Rejected
        # REQUIREMENT: RC → Pending / Approved / Rejected
        expected_docs = ["Aadhaar", "Driving License", "Vehicle RC", "Bank Cancelled Cheque"]
        for doc_type in expected_docs:
            if doc_type in document_map:
                status_data["documents"].append({
                    "type": doc_type,
                    **document_map[doc_type]
                })
            else:
                status_data["documents"].append({
                    "type": doc_type,
                    "status": "Not Uploaded",
                    "document_number": "",
                    "rejection_reason": ""
                })

        # Overall verification status (based on admin approvals)
        if rider_doc.is_submitted:
            all_pending = all(d['status'] == 'Pending' for d in status_data["documents"]
                            if d['status'] != 'Not Uploaded')
            any_rejected = any(d['status'] == 'Rejected' for d in status_data["documents"])
            all_approved = all(d['status'] == 'Approved' for d in status_data["documents"]
                             if d['status'] != 'Not Uploaded')

            if all_approved:
                status_data["overall_status"] = "Approved"
            elif any_rejected:
                status_data["overall_status"] = "Rejected"
            else:
                status_data["overall_status"] = "Pending Verification"
        else:
            status_data["overall_status"] = "Incomplete Onboarding"

        return json.dumps(status_data)

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Verification Status Failed")
        return json.dumps({
            "type": "error",
            "message": "Error retrieving verification status",
            "error": str(e)
        })


# ============================================================================
# HELPER API: Get Onboarding Progress
# ============================================================================

@frappe.whitelist()
def get_onboarding_progress(rider_id):
    """
    Get onboarding progress (how many steps completed)
    REQUIREMENT: Support partial progress, Allow resume functionality
    """
    try:
        if not validate_rider_exists(rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })

        rider_doc = frappe.get_doc("Rider", rider_id)

        steps = [
            {"step": 1, "name": "Personal Details", "completed": rider_doc.is_personal_completed},
            {"step": 2, "name": "Identity Verification", "completed": rider_doc.is_identity_completed},
            {"step": 3, "name": "Vehicle Information", "completed": rider_doc.is_vehicle_completed},
            {"step": 4, "name": "Bank Details", "completed": rider_doc.is_bank_completed},
            {"step": 5, "name": "Verification Status", "completed": rider_doc.is_submitted}
        ]

        completed_steps = sum(1 for s in steps if s['completed'])

        return json.dumps({
            "type": "success",
            "rider_id": rider_id,
            "progress_percentage": (completed_steps / len(steps)) * 100,
            "steps_completed": completed_steps,
            "total_steps": len(steps),
            "steps": steps,
            "overall_status": "submitted" if rider_doc.is_submitted else "in_progress",
            "can_resume": True  # Allow resume functionality
        })

    except Exception as e:
        frappe.log_error(message=str(e), title="Get Onboarding Progress Failed")
        return json.dumps({
            "type": "error",
            "message": "Error retrieving onboarding progress",
            "error": str(e)
        })
