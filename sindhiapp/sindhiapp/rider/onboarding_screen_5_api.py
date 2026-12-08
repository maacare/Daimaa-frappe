"""
Rider Onboarding - SCREEN 5: Verification Status
API Endpoint: GET /api/rider/screen-5/verification-status

This API retrieves the verification status of all submitted documents.
User can view if documents are Pending/Approved/Rejected by admin.
"""

import frappe
import json


@frappe.whitelist()
def get_verification_status(rider_id):
    """
    SCREEN 5: Get Verification Status of All Documents

    API Path: GET /api/rider/screen-5/verification-status?rider_id=RIDER-26-04-08-0001

    Response (Success):
    {
        "type": "success",
        "rider_id": "RIDER-26-04-08-0001",
        "first_name": "John",
        "last_name": "Doe",
        "is_submitted": 1,
        "overall_status": "Pending Verification",
        "documents": [
            {
                "type": "Aadhaar",
                "document_number": "123456789012",
                "status": "Pending",
                "rejection_reason": ""
            },
            {
                "type": "Driving License",
                "document_number": "DL1234567890",
                "status": "Approved",
                "rejection_reason": ""
            },
            {
                "type": "Vehicle RC",
                "document_number": "MH-01-AB-1234",
                "status": "Pending",
                "rejection_reason": ""
            },
            {
                "type": "Bank Cancelled Cheque",
                "document_number": "123456789012345",
                "status": "Pending",
                "rejection_reason": ""
            }
        ]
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
            return {
                "type": "error",
                "message": "Rider not found"
            }

        # Step 2: Get rider details
        rider_doc = frappe.get_doc("Rider", rider_id)

        # Step 3: Validate rider has submitted onboarding
        if not rider_doc.is_submitted:
            return {
                "type": "error",
                "message": "Onboarding not yet submitted. Please complete all steps and submit."
            }

        # Step 4: Get all documents for this rider
        documents = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id},
            fields=["document_type", "document_number", "status", "rejection_reason"],
            order_by="document_type asc"
        )

        # Step 5: Build response data
        status_data = {
            "type": "success",
            "rider_id": rider_id,
            "first_name": rider_doc.first_name or "",
            "last_name": rider_doc.last_name or "",
            "is_submitted": rider_doc.is_submitted or 0,
            "submission_date": str(rider_doc.joining_date) if rider_doc.joining_date else "",
            "documents": []
        }

        # Step 6: Map documents to response
        document_map = {}
        for doc in documents:
            document_map[doc['document_type']] = {
                "document_number": doc['document_number'] or "",
                "status": doc['status'] or "Pending",
                "rejection_reason": doc['rejection_reason'] or ""
            }

        # Step 7: Add expected document types in order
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

        # Step 8: Calculate overall verification status
        status_data["overall_status"] = calculate_overall_status(status_data["documents"])

        return status_data

    except Exception as e:
        frappe.log_error(
            title="Get Verification Status Failed",
            message=f"Error retrieving verification status for rider {rider_id}: {str(e)}"
        )
        return {
            "type": "error",
            "message": "Failed to retrieve verification status"
        }


def calculate_overall_status(documents):
    """
    Calculate overall verification status based on individual document statuses

    Logic:
    - If any document is Rejected → "Rejected"
    - If all documents are Approved → "Approved"
    - If any document is Pending → "Pending Verification"
    - If all are Not Uploaded → "Incomplete"
    """
    statuses = [doc['status'] for doc in documents]

    if 'Rejected' in statuses:
        return "Rejected"
    elif all(status == 'Approved' for status in statuses):
        return "Approved"
    elif all(status == 'Not Uploaded' for status in statuses):
        return "Incomplete"
    else:
        return "Pending Verification"


@frappe.whitelist()
def get_document_details(rider_id, document_type):
    """
    Get detailed view of a specific document

    API Path: GET /api/rider/screen-5/document-details?rider_id=RIDER-26-04-08-0001&document_type=Aadhaar

    Parameters:
    - rider_id: Rider ID
    - document_type: "Aadhaar" | "Driving License" | "Vehicle RC" | "Bank Cancelled Cheque"

    Response (Success):
    {
        "type": "success",
        "rider_id": "RIDER-26-04-08-0001",
        "document_type": "Aadhaar",
        "document_number": "123456789012",
        "file_url": "/files/aadhaar_front.jpg",
        "file_url_secondary": "/files/aadhaar_back.jpg",
        "status": "Pending",
        "rejection_reason": "",
        "submitted_on": "2026-04-08"
    }
    """
    try:
        if not frappe.db.exists("Rider", rider_id):
            return {
                "type": "error",
                "message": "Rider not found"
            }

        # Get specific document
        doc_list = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id, "document_type": document_type},
            fields=["document_type", "document_number", "file_url", "file_url_secondary",
                   "status", "rejection_reason", "creation"]
        )

        if not doc_list:
            return {
                "type": "error",
                "message": f"{document_type} document not found"
            }

        doc = doc_list[0]

        return {
            "type": "success",
            "rider_id": rider_id,
            "document_type": doc['document_type'],
            "document_number": doc['document_number'] or "",
            "file_url": doc['file_url'] or "",
            "file_url_secondary": doc['file_url_secondary'] or "",
            "status": doc['status'] or "Pending",
            "rejection_reason": doc['rejection_reason'] or "",
            "submitted_on": str(doc['creation']).split(' ')[0] if doc['creation'] else ""
        }

    except Exception as e:
        frappe.log_error(
            title="Get Document Details Failed",
            message=f"Error retrieving document details for rider {rider_id}: {str(e)}"
        )
        return {
            "type": "error",
            "message": "Failed to retrieve document details"
        }


@frappe.whitelist()
def get_rejected_document_details(rider_id, document_type):
    """
    Get details of rejected document so rider can see rejection reason and re-upload

    API Path: GET /api/method/sindhiapp.Rider.onboarding_screen_5_api.get_rejected_document_details?rider_id=RIDER-260407-0001&document_type=Driving License

    Parameters:
    - rider_id: Rider ID
    - document_type: "Aadhaar" | "Driving License" | "Vehicle RC" | "Bank Cancelled Cheque"

    Response (Success - Document Rejected):
    {
        "type": "success",
        "rider_id": "RIDER-260407-0001",
        "document_type": "Driving License",
        "status": "Rejected",
        "document_number": "DL1234567890",
        "file_url": "/files/dl_photo.jpg",
        "file_url_secondary": "",
        "rejection_reason": "Your Driving License was rejected due to unclear image. Please submit a clear photo.",
        "rejected_on": "2026-04-08 10:30:00",
        "can_resubmit": true
    }

    Response (Error - Document Not Rejected):
    {
        "type": "error",
        "message": "This document is not rejected or does not exist"
    }
    """
    try:
        # Validate rider exists
        if not frappe.db.exists("Rider", rider_id):
            return {
                "type": "error",
                "message": "Rider not found"
            }

        # Get the document
        doc_list = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id, "document_type": document_type},
            fields=["name", "document_type", "document_number", "file_url", "file_url_secondary", "status", "rejection_reason", "modified"],
            limit=1
        )

        if not doc_list:
            return {
                "type": "error",
                "message": f"{document_type} document not found"
            }

        doc = doc_list[0]

        # Check if document is rejected
        if doc['status'] != "Rejected":
            return {
                "type": "error",
                "message": f"This document is {doc['status']}, not rejected"
            }

        return {
            "type": "success",
            "rider_id": rider_id,
            "document_type": doc['document_type'],
            "status": doc['status'],
            "document_number": doc['document_number'] or "",
            "file_url": doc['file_url'] or "",
            "file_url_secondary": doc['file_url_secondary'] or "",
            "rejection_reason": doc['rejection_reason'] or "",
            "rejected_on": str(doc['modified']).split('.')[0] if doc['modified'] else "",
            "can_resubmit": True
        }

    except Exception as e:
        frappe.log_error(
            title="Get Rejected Document Details Failed",
            message=f"Error retrieving rejected document for rider {rider_id}: {str(e)}"
        )
        return {
            "type": "error",
            "message": "Failed to retrieve document details"
        }


@frappe.whitelist()
def resubmit_rejected_document(rider_id, document_type, document_number, file_url, file_url_secondary=""):
    """
    Re-submit a rejected document with new document number and/or new files

    Rider can update ONLY the rejected document without re-doing entire flow
    Status will be reset to "Pending" for admin review

    API Path: POST /api/method/sindhiapp.Rider.onboarding_screen_5_api.resubmit_rejected_document

    Parameters (JSON body):
    {
        "rider_id": "RIDER-260407-0001",
        "document_type": "Driving License",
        "document_number": "DL9876543210",  ← Updated number
        "file_url": "/files/dl_photo_new.jpg",  ← New file
        "file_url_secondary": ""  ← Optional (for two-sided docs)
    }

    Response (Success):
    {
        "type": "success",
        "message": "Document re-submitted successfully",
        "rider_id": "RIDER-260407-0001",
        "document_type": "Driving License",
        "document_number": "DL9876543210",
        "status": "Pending",
        "resubmitted_on": "2026-04-08 11:00:00"
    }

    Response (Error):
    {
        "type": "error",
        "message": "Error message here"
    }
    """
    try:
        # Validate rider exists
        if not frappe.db.exists("Rider", rider_id):
            return {
                "type": "error",
                "message": "Rider not found"
            }

        # Validate document_type
        valid_types = ["Aadhaar", "Driving License", "Vehicle RC", "Bank Cancelled Cheque"]
        if document_type not in valid_types:
            return {
                "type": "error",
                "message": f"Invalid document type. Must be one of: {', '.join(valid_types)}"
            }

        # Get the rejected document
        doc_list = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id, "document_type": document_type, "status": "Rejected"},
            fields=["name", "status"],
            limit=1
        )

        if not doc_list:
            return {
                "type": "error",
                "message": f"No rejected {document_type} document found for this rider"
            }

        doc_name = doc_list[0]['name']

        # Validate new file upload
        is_valid, error_msg = validate_file_upload(file_url, f"{document_type} File")
        if not is_valid:
            return {
                "type": "error",
                "message": error_msg
            }

        # Validate secondary file if provided (for two-sided documents)
        if file_url_secondary:
            is_valid, error_msg = validate_file_upload(file_url_secondary, f"{document_type} Back File")
            if not is_valid:
                return {
                    "type": "error",
                    "message": error_msg
                }

        # Update the rejected document record
        doc = frappe.get_doc("Rider Documents", doc_name)
        doc.document_number = document_number  # Update document number
        doc.file_url = file_url  # New file
        if file_url_secondary:
            doc.file_url_secondary = file_url_secondary  # New back file

        # Reset status to Pending for re-review
        doc.status = "Pending"
        doc.rejection_reason = ""  # Clear rejection reason
        doc.save(ignore_permissions=True)
        frappe.db.commit()

        return {
            "type": "success",
            "message": "Document re-submitted successfully for verification",
            "rider_id": rider_id,
            "document_type": doc.document_type,
            "document_number": document_number,
            "status": "Pending",
            "resubmitted_on": str(frappe.utils.now()).split('.')[0]
        }

    except Exception as e:
        frappe.log_error(
            title="Re-submit Rejected Document Failed",
            message=f"Error resubmitting {document_type} for rider {rider_id}: {str(e)}"
        )
        return {
            "type": "error",
            "message": "Failed to re-submit document",
            "error_details": str(e) if frappe.conf.developer_mode else "Contact support"
        }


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
def get_onboarding_summary(rider_id):
    """
    Get complete onboarding summary (progress + status)

    API Path: GET /api/rider/screen-5/onboarding-summary?rider_id=RIDER-26-04-08-0001

    Response (Success):
    {
        "type": "success",
        "rider_id": "RIDER-26-04-08-0001",
        "name": "John Doe",
        "status": "Pending Verification",
        "progress": {
            "step_1": 1,
            "step_2": 1,
            "step_3": 1,
            "step_4": 1,
            "total_completed": 4,
            "total_steps": 4,
            "progress_percentage": 100
        },
        "document_summary": {
            "aadhaar": "Pending",
            "driving_license": "Approved",
            "vehicle_rc": "Pending",
            "bank_cheque": "Pending"
        },
        "joining_date": "2026-04-08"
    }
    """
    try:
        if not frappe.db.exists("Rider", rider_id):
            return {
                "type": "error",
                "message": "Rider not found"
            }

        rider_doc = frappe.get_doc("Rider", rider_id)

        # Calculate progress
        steps_completed = sum([
            rider_doc.is_personal_completed or 0,
            rider_doc.is_identity_completed or 0,
            rider_doc.is_vehicle_completed or 0,
            rider_doc.is_bank_completed or 0
        ])

        # Get document statuses
        documents = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id},
            fields=["document_type", "status"]
        )

        doc_status_map = {doc['document_type']: doc['status'] for doc in documents}

        response_data = {
            "type": "success",
            "rider_id": rider_id,
            "name": f"{rider_doc.first_name or ''} {rider_doc.last_name or ''}".strip(),
            "status": determine_overall_status(rider_doc, doc_status_map),
            "progress": {
                "step_1": rider_doc.is_personal_completed or 0,
                "step_2": rider_doc.is_identity_completed or 0,
                "step_3": rider_doc.is_vehicle_completed or 0,
                "step_4": rider_doc.is_bank_completed or 0,
                "total_completed": steps_completed,
                "total_steps": 4,
                "progress_percentage": (steps_completed / 4) * 100
            },
            "document_summary": {
                "aadhaar": doc_status_map.get("Aadhaar", "Not Uploaded"),
                "driving_license": doc_status_map.get("Driving License", "Not Uploaded"),
                "vehicle_rc": doc_status_map.get("Vehicle RC", "Not Uploaded"),
                "bank_cheque": doc_status_map.get("Bank Cancelled Cheque", "Not Uploaded")
            },
            "joining_date": str(rider_doc.joining_date) if rider_doc.joining_date else "",
            "is_submitted": rider_doc.is_submitted or 0
        }

        return response_data

    except Exception as e:
        frappe.log_error(
            title="Get Onboarding Summary Failed",
            message=f"Error retrieving summary for rider {rider_id}: {str(e)}"
        )
        return {
            "type": "error",
            "message": "Failed to retrieve onboarding summary"
        }


def determine_overall_status(rider_doc, doc_status_map):
    """Determine overall onboarding status based on rider and document states"""
    if not rider_doc.is_submitted:
        return "Incomplete"

    statuses = list(doc_status_map.values())
    if 'Rejected' in statuses:
        return "Rejected"
    elif all(status == 'Approved' for status in statuses if status != 'Not Uploaded'):
        return "Approved"
    else:
        return "Pending Verification"
