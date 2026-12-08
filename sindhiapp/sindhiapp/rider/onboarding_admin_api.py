"""
Rider Onboarding - ADMIN APPROVAL APIs
Admin-only endpoints for approving/rejecting rider documents

These are restricted to System Manager role for security
"""

import frappe
import json

REQUIRED_DOCUMENT_TYPES = ["Aadhaar", "Driving License", "Vehicle RC", "Bank Cancelled Cheque"]


def _maybe_activate_rider(rider_id):
    """
    Auto-transition rider status: 'Onboarding Pending' → 'Active'

    Conditions (ALL must be true):
      1. Current status is 'Onboarding Pending'
      2. Rider has submitted onboarding (is_submitted == 1)
      3. All required documents are Approved
    """
    rider = frappe.get_doc("Rider", rider_id)

    if rider.status != "Onboarding Pending":
        return  # already Active / Inactive / Suspended — leave unchanged

    if not rider.is_submitted:
        return  # onboarding not submitted yet

    # Verify every required document is Approved
    documents = frappe.get_list(
        "Rider Documents",
        filters={"rider_id": rider_id},
        fields=["document_type", "status"],
    )
    doc_status = {d["document_type"]: d["status"] for d in documents}
    for doc_type in REQUIRED_DOCUMENT_TYPES:
        if doc_status.get(doc_type) != "Approved":
            return  # at least one document is not yet Approved

    # All conditions met — activate
    rider.status = "Active"
    rider.save(ignore_permissions=True)
    frappe.db.commit()
    frappe.logger().info(
        f"Rider {rider_id} auto-activated: all documents approved and onboarding submitted."
    )


@frappe.whitelist()
def approve_document(rider_id, document_type):
    """
    ADMIN: Approve a rider document

    API Path: POST /api/method/sindhiapp.Rider.onboarding_admin_api.approve_document

    Parameters (JSON body):
    {
        "rider_id": "RIDER-260407-0001",
        "document_type": "Aadhaar"
    }

    document_type options:
    - "Aadhaar"
    - "Driving License"
    - "Vehicle RC"
    - "Bank Cancelled Cheque"

    Response (Success):
    {
        "type": "success",
        "message": "Document approved successfully",
        "rider_id": "RIDER-260407-0001",
        "document_type": "Aadhaar",
        "status": "Approved"
    }

    Response (Error):
    {
        "type": "error",
        "message": "Error message here"
    }
    """
    try:
        # Security: Check if user is System Manager (admin only)
        if not frappe.has_role("System Manager"):
            return json.dumps({
                "type": "error",
                "message": "Access denied. Only admin can approve documents."
            })

        # Validate rider exists
        if not frappe.db.exists("Rider", rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })

        # Validate document exists
        doc_list = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id, "document_type": document_type},
            fields=["name", "status"]
        )

        if not doc_list:
            return json.dumps({
                "type": "error",
                "message": f"{document_type} document not found for this rider"
            })

        doc_name = doc_list[0]['name']

        # Update document status to Approved
        doc = frappe.get_doc("Rider Documents", doc_name)
        doc.status = "Approved"
        doc.rejection_reason = ""  # Clear any previous rejection reason
        doc.save(ignore_permissions=True)
        frappe.db.commit()

        # Auto-activate rider if all conditions are now met
        _maybe_activate_rider(rider_id)

        # Notify rider of document approval via FCM
        try:
            _doc_messages = {
                "Aadhaar": "Your Aadhaar card has been approved.",
                "Driving License": "Your Driving License has been approved.",
                "Vehicle RC": "Your Vehicle RC has been approved.",
                "Bank Cancelled Cheque": "Your Bank Cancelled Cheque has been approved.",
            }
            _msg = _doc_messages.get(document_type, f"Your {document_type} has been approved.")
            _fcm = frappe.db.get_value("Rider", rider_id, "fcm_token")
            if _fcm:
                frappe.enqueue(
                    method="sindhiapp.rider.rider_order_assignment.send_fcm_notification",
                    queue="default",
                    timeout=300,
                    rider_id=rider_id,
                    fcm_token=_fcm,
                    title="Document Approved",
                    message=_msg,
                    order_payload=json.dumps({
                        "type": "document_approved",
                        "document_type": document_type,
                        "sent_at": str(frappe.utils.now_datetime())
                    })
                )
        except Exception:
            pass

        rider_status = frappe.db.get_value("Rider", rider_id, "status")
        return json.dumps({
            "type": "success",
            "message": "Document approved successfully",
            "rider_id": rider_id,
            "document_type": document_type,
            "status": "Approved",
            "rider_status": rider_status
        })

    except Exception as e:
        frappe.log_error(
            title="Admin Approve Document Failed",
            message=f"Error approving {document_type} for rider {rider_id}: {str(e)}"
        )
        return json.dumps({
            "type": "error",
            "message": "Failed to approve document",
            "error_details": str(e) if frappe.conf.developer_mode else "Contact support"
        })


@frappe.whitelist()
def reject_document(rider_id, document_type, rejection_reason=""):
    """
    ADMIN: Reject a rider document with optional reason

    API Path: POST /api/method/sindhiapp.Rider.onboarding_admin_api.reject_document

    Parameters (JSON body):
    {
        "rider_id": "RIDER-260407-0001",
        "document_type": "Aadhaar",
        "rejection_reason": "Document image is blurry, please resubmit clear photo"
    }

    Response (Success):
    {
        "type": "success",
        "message": "Document rejected successfully",
        "rider_id": "RIDER-260407-0001",
        "document_type": "Aadhaar",
        "status": "Rejected",
        "rejection_reason": "Document image is blurry, please resubmit clear photo"
    }

    Response (Error):
    {
        "type": "error",
        "message": "Error message here"
    }
    """
    try:
        # Security: Check if user is System Manager (admin only)
        if not frappe.has_role("System Manager"):
            return json.dumps({
                "type": "error",
                "message": "Access denied. Only admin can reject documents."
            })

        # Validate rider exists
        if not frappe.db.exists("Rider", rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })

        # Validate document exists
        doc_list = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id, "document_type": document_type},
            fields=["name", "status"]
        )

        if not doc_list:
            return json.dumps({
                "type": "error",
                "message": f"{document_type} document not found for this rider"
            })

        # Validate rejection reason is provided
        if not rejection_reason or rejection_reason.strip() == "":
            return json.dumps({
                "type": "error",
                "message": "Rejection reason is required"
            })

        doc_name = doc_list[0]['name']

        # Update document status to Rejected with reason
        doc = frappe.get_doc("Rider Documents", doc_name)
        doc.status = "Rejected"
        doc.rejection_reason = rejection_reason
        doc.save(ignore_permissions=True)
        frappe.db.commit()

        return json.dumps({
            "type": "success",
            "message": "Document rejected successfully",
            "rider_id": rider_id,
            "document_type": document_type,
            "status": "Rejected",
            "rejection_reason": rejection_reason
        })

    except Exception as e:
        frappe.log_error(
            title="Admin Reject Document Failed",
            message=f"Error rejecting {document_type} for rider {rider_id}: {str(e)}"
        )
        return json.dumps({
            "type": "error",
            "message": "Failed to reject document",
            "error_details": str(e) if frappe.conf.developer_mode else "Contact support"
        })


@frappe.whitelist()
def approve_all_documents(rider_id):
    """
    ADMIN: Approve ALL documents for a rider at once

    API Path: POST /api/method/sindhiapp.Rider.onboarding_admin_api.approve_all_documents

    Parameters (JSON body):
    {
        "rider_id": "RIDER-260407-0001"
    }

    Response (Success):
    {
        "type": "success",
        "message": "All documents approved successfully",
        "rider_id": "RIDER-260407-0001",
        "documents_approved": 4,
        "documents": {
            "Aadhaar": "Approved",
            "Driving License": "Approved",
            "Vehicle RC": "Approved",
            "Bank Cancelled Cheque": "Approved"
        }
    }

    Response (Error):
    {
        "type": "error",
        "message": "Error message here"
    }
    """
    try:
        # Security: Check if user is System Manager (admin only)
        if not frappe.has_role("System Manager"):
            return json.dumps({
                "type": "error",
                "message": "Access denied. Only admin can approve documents."
            })

        # Validate rider exists
        if not frappe.db.exists("Rider", rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })

        # Get all documents for this rider
        documents = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id},
            fields=["name", "document_type", "status"]
        )

        if not documents:
            return json.dumps({
                "type": "error",
                "message": "No documents found for this rider"
            })

        # Approve all documents
        approved_docs = {}
        for doc_record in documents:
            doc = frappe.get_doc("Rider Documents", doc_record['name'])
            doc.status = "Approved"
            doc.rejection_reason = ""
            doc.save(ignore_permissions=True)
            approved_docs[doc_record['document_type']] = "Approved"

        frappe.db.commit()

        # Auto-activate rider if all conditions are now met
        _maybe_activate_rider(rider_id)

        # Notify rider for each approved document via FCM
        try:
            _doc_messages = {
                "Aadhaar": "Your Aadhaar card has been approved.",
                "Driving License": "Your Driving License has been approved.",
                "Vehicle RC": "Your Vehicle RC has been approved.",
                "Bank Cancelled Cheque": "Your Bank Cancelled Cheque has been approved.",
            }
            _fcm = frappe.db.get_value("Rider", rider_id, "fcm_token")
            if _fcm:
                for _doc_type in approved_docs.keys():
                    _msg = _doc_messages.get(_doc_type, f"Your {_doc_type} has been approved.")
                    frappe.enqueue(
                        method="sindhiapp.rider.rider_order_assignment.send_fcm_notification",
                        queue="default",
                        timeout=300,
                        rider_id=rider_id,
                        fcm_token=_fcm,
                        title="Document Approved",
                        message=_msg,
                        order_payload=json.dumps({
                            "type": "document_approved",
                            "document_type": _doc_type,
                            "sent_at": str(frappe.utils.now_datetime())
                        })
                    )
        except Exception:
            pass

        rider_status = frappe.db.get_value("Rider", rider_id, "status")
        return json.dumps({
            "type": "success",
            "message": "All documents approved successfully",
            "rider_id": rider_id,
            "documents_approved": len(approved_docs),
            "documents": approved_docs,
            "rider_status": rider_status
        })

    except Exception as e:
        frappe.log_error(
            title="Admin Approve All Documents Failed",
            message=f"Error approving all documents for rider {rider_id}: {str(e)}"
        )
        return json.dumps({
            "type": "error",
            "message": "Failed to approve documents",
            "error_details": str(e) if frappe.conf.developer_mode else "Contact support"
        })


@frappe.whitelist()
def get_pending_riders():
    """
    ADMIN: Get all riders with pending onboarding

    API Path: GET /api/method/sindhiapp.Rider.onboarding_admin_api.get_pending_riders

    Response (Success):
    {
        "type": "success",
        "total": 5,
        "riders": [
            {
                "rider_id": "RIDER-260407-0001",
                "name": "John Doe",
                "mobile": "9876543210",
                "submission_date": "2026-04-08",
                "is_submitted": 1,
                "status": "Onboarding Pending",
                "documents_pending": 3,
                "documents_approved": 1,
                "documents_rejected": 0
            },
            ...
        ]
    }
    """
    try:
        # Security: Check if user is System Manager (admin only)
        if not frappe.has_role("System Manager"):
            return json.dumps({
                "type": "error",
                "message": "Access denied. Only admin can view rider list."
            })

        # Get all submitted riders
        riders = frappe.get_list("Rider",
            filters={"is_submitted": 1},
            fields=["name", "first_name", "last_name", "mobile_number", "joining_date", "status"]
        )

        riders_data = []
        for rider in riders:
            # Get document statuses for this rider
            documents = frappe.get_list("Rider Documents",
                filters={"rider_id": rider['name']},
                fields=["status"]
            )

            # Count by status
            pending_count = sum(1 for d in documents if d['status'] == 'Pending')
            approved_count = sum(1 for d in documents if d['status'] == 'Approved')
            rejected_count = sum(1 for d in documents if d['status'] == 'Rejected')

            riders_data.append({
                "rider_id": rider['name'],
                "name": f"{rider.get('first_name', '')} {rider.get('last_name', '')}".strip(),
                "mobile": rider['mobile_number'],
                "submission_date": str(rider['joining_date']) if rider['joining_date'] else "",
                "is_submitted": 1,
                "status": rider['status'],
                "documents_pending": pending_count,
                "documents_approved": approved_count,
                "documents_rejected": rejected_count
            })

        return json.dumps({
            "type": "success",
            "total": len(riders_data),
            "riders": riders_data
        })

    except Exception as e:
        frappe.log_error(
            title="Get Pending Riders Failed",
            message=f"Error retrieving pending riders: {str(e)}"
        )
        return json.dumps({
            "type": "error",
            "message": "Failed to retrieve rider list"
        })


@frappe.whitelist()
def get_rider_documents_for_approval(rider_id):
    """
    ADMIN: Get all documents for a specific rider for approval review

    API Path: GET /api/method/sindhiapp.Rider.onboarding_admin_api.get_rider_documents_for_approval?rider_id=RIDER-260407-0001

    Response (Success):
    {
        "type": "success",
        "rider_id": "RIDER-260407-0001",
        "name": "John Doe",
        "mobile": "9876543210",
        "submission_date": "2026-04-08",
        "documents": [
            {
                "document_id": "UUID-1234",
                "document_type": "Aadhaar",
                "document_number": "123456789012",
                "file_url": "/files/aadhaar_front.jpg",
                "file_url_secondary": "/files/aadhaar_back.jpg",
                "status": "Pending",
                "rejection_reason": ""
            },
            ...
        ]
    }
    """
    try:
        # Security: Check if user is System Manager (admin only)
        if not frappe.has_role("System Manager"):
            return json.dumps({
                "type": "error",
                "message": "Access denied. Only admin can view documents."
            })

        # Validate rider exists
        if not frappe.db.exists("Rider", rider_id):
            return json.dumps({
                "type": "error",
                "message": "Rider not found"
            })

        # Get rider details
        rider = frappe.get_doc("Rider", rider_id)

        # Get all documents for this rider
        documents = frappe.get_list("Rider Documents",
            filters={"rider_id": rider_id},
            fields=["name", "document_type", "document_number", "file_url", "file_url_secondary", "status", "rejection_reason"],
            order_by="document_type asc"
        )

        docs_data = [
            {
                "document_id": doc['name'],
                "document_type": doc['document_type'],
                "document_number": doc['document_number'] or "",
                "file_url": doc['file_url'] or "",
                "file_url_secondary": doc['file_url_secondary'] or "",
                "status": doc['status'] or "Pending",
                "rejection_reason": doc['rejection_reason'] or ""
            }
            for doc in documents
        ]

        return json.dumps({
            "type": "success",
            "rider_id": rider_id,
            "name": f"{rider.first_name or ''} {rider.last_name or ''}".strip(),
            "mobile": rider.mobile_number,
            "submission_date": str(rider.joining_date) if rider.joining_date else "",
            "documents": docs_data
        })

    except Exception as e:
        frappe.log_error(
            title="Get Rider Documents For Approval Failed",
            message=f"Error retrieving documents for rider {rider_id}: {str(e)}"
        )
        return json.dumps({
            "type": "error",
            "message": "Failed to retrieve documents"
        })
